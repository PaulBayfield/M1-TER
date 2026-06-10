import asyncio
import concurrent.futures
import functools
import re

from aiohttp import ClientSession
from sentence_transformers import SentenceTransformer

from src.core.config import settings
from src.database import db_client, init_db
from src.france_travail.client import FranceTravailClient
from src.france_travail.sectors import ROME_DOMAIN_TO_SECTORS
from src.oreof.client import OreofClient

# --- Concurrency knobs ---
# Formations processed concurrently: while one is encoding, others fetch API data.
FORMATION_CONCURRENCY = 4
# Parcours fetched concurrently within a single formation (3 API calls each).
PARCOURS_CONCURRENCY = 5
# Encoding is serialised to 1 thread so PyTorch can use all CPU cores internally.
ENCODE_WORKERS = 1
EMBEDDING_BATCH_SIZE = 64


def _split_line(line: str, max_len: int) -> list[str]:
    """Splits a single line that exceeds max_len at word boundaries."""
    parts = []
    start = 0
    while start < len(line):
        end = start + max_len
        if end >= len(line):
            parts.append(line[start:])
            break
        # Prefer cutting at the last space within the window
        boundary = line.rfind(" ", start, end)
        if boundary <= start:
            boundary = end  # No space found; hard cut as last resort
        parts.append(line[start:boundary].rstrip())
        start = boundary
        while start < len(line) and line[start] == " ":
            start += 1  # Skip the space so the next chunk has no leading whitespace
    return parts


_MIN_TRAILING_CHUNK = 120  # chars — trailing chunk smaller than this is merged into the previous one


def split_long_text(text: str, max_len: int = settings.MAX_CHUNK_LENGTH) -> list[str]:
    """Découpe un texte en chunks en respectant les coupures de lignes.

    Tente de regrouper les lignes jusqu'à max_len caractères avant de créer
    un nouveau chunk. Si une ligne seule dépasse max_len, elle est découpée
    à la dernière limite de mot (espace).

    Un chunk final trop court (< _MIN_TRAILING_CHUNK) est fusionné au précédent
    plutôt qu'émis seul, pour éviter les fragments isolés.
    """
    if len(text) <= max_len:
        return [text]

    chunks = []
    current = ""

    for line in text.split("\n"):
        candidate = (current + "\n" + line).lstrip("\n") if current else line
        if len(candidate) <= max_len:
            current = candidate
        else:
            if current:
                chunks.append(current)
            if len(line) > max_len:
                chunks.extend(_split_line(line, max_len))
                current = ""
            else:
                current = line

    if current:
        # Merge tiny trailing chunk into the last chunk instead of emitting it alone
        if chunks and len(current) < _MIN_TRAILING_CHUNK:
            merged = chunks[-1] + "\n" + current
            if len(merged) <= max_len:
                chunks[-1] = merged
            else:
                chunks.append(current)
        else:
            chunks.append(current)

    return chunks if chunks else [text]


_MIN_CHUNK_ALPHA = 40  # Minimum alphanumeric characters for a chunk to be stored


def _is_french_ec(ec) -> bool:
    """Retourne True si l'EC est dispensé en français (ou sans langue précisée).

    Un EC sans langue renseignée est considéré français par défaut (formation URCA).
    """
    langs = ec.langues_supports or []
    if not langs:
        return True
    return any("français" in lang.lower() for lang in langs)


def _add_chunks(chunks: list[dict], texts: list[str], doc_type: str, source_id: str, metadata: dict) -> None:
    """Splits each text and appends raw chunk dicts (no embedding yet) to the accumulator.

    Chunks with insufficient alphanumeric content (artefacts HTML, headers seuls,
    mots isolés) sont ignorés pour ne pas polluer l'index.
    """
    for text in texts:
        if not text:
            continue
        for chunk in split_long_text(text):
            alpha_len = len(re.sub(r"[^a-zA-ZÀ-ÿ0-9]", "", chunk))
            if alpha_len < _MIN_CHUNK_ALPHA:
                continue
            chunks.append({"content": chunk, "doc_type": doc_type, "source_id": source_id, "metadata": metadata})


def _rome_codes_to_sectors(rome_codes: list[str]) -> list[str]:
    """Retourne les secteurs France Travail couverts par une liste de codes ROME."""
    sectors: list[str] = []
    seen: set[str] = set()
    for code in rome_codes:
        domain = code[0].upper() if code else ""
        for sector in ROME_DOMAIN_TO_SECTORS.get(domain, []):
            if sector not in seen:
                seen.add(sector)
                sectors.append(sector)
    return sectors


async def _collect_parcours_chunks(
    p_summary,
    formation_summary,
    oreof_client: OreofClient,
    ft_client: FranceTravailClient,
    parcours_sem: asyncio.Semaphore,
) -> list[dict]:
    """
    Fetches the three API endpoints for a parcours concurrently and returns all
    raw chunks (without embeddings).
    """
    async with parcours_sem:
        p_details, offres, maquette = await asyncio.gather(
            oreof_client.get_parcours(str(p_summary.id)),
            oreof_client.get_offres(str(p_summary.id)),
            oreof_client.get_maquette(str(p_summary.id)),
        )

    # Codes ROME et compétences France Travail
    rome_codes: list[str] = offres.formation.domaine_formation.code_rome or []
    ft_competences = ""
    if rome_codes:
        ft_competences = await ft_client.get_competences_text(rome_codes)
    secteurs = _rome_codes_to_sectors(rome_codes)

    chunks: list[dict] = []
    meta = p_details.metadata
    f_name = formation_summary.libelle
    p_name = p_summary.libelle
    p_id = str(p_summary.id)
    f_id = formation_summary.id

    parcours_meta: dict = {
        "libelle": p_name,
        "formation_id": f_id,
        "parcours_id": p_summary.id,
        "universite": "URCA",
    }
    if meta:
        parcours_meta["type_formation"] = meta.type_formation
        parcours_meta["localisation"] = meta.localisation
        parcours_meta["public_concerne"] = meta.public_concerne
        if meta.faculte_ecole_institut:
            parcours_meta["composante"] = meta.faculte_ecole_institut

    offres_meta: dict = {
        "libelle": p_name,
        "formation_id": f_id,
        "parcours_id": p_summary.id,
        "universite": "URCA",
    }
    if meta and meta.faculte_ecole_institut:
        offres_meta["composante"] = meta.faculte_ecole_institut
    if rome_codes:
        offres_meta["code_rome"] = rome_codes
    if secteurs:
        offres_meta["secteurs"] = secteurs

    maquette_meta: dict = {
        "libelle": p_name,
        "formation_id": f_id,
        "parcours_id": p_summary.id,
        "universite": "URCA",
    }

    # --- Parcours ---
    p_lines = [
        f"Parcours : {p_name} (Formation : {f_name})",
        f"ECTS : {p_details.ects}",
    ]
    if meta:
        if meta.type_formation:
            p_lines.append(f"Type : {', '.join(meta.type_formation)}")
        if meta.localisation:
            p_lines.append(f"Localisation : {', '.join(meta.localisation)}")
        if meta.faculte_ecole_institut:
            p_lines.append(f"Composante : {', '.join(meta.faculte_ecole_institut)}")
        if meta.public_concerne:
            p_lines.append(f"Public concerné : {', '.join(meta.public_concerne)}")
        if meta.niveau_francais:
            p_lines.append(f"Niveau langue française : {meta.niveau_francais}")
    if p_details.description:
        p_lines.append(f"\nDescription : {p_details.description}")

    _add_chunks(chunks, ["\n".join(p_lines)], "parcours", p_id, parcours_meta)

    # --- Offres ---
    fd = offres.formation
    sections: list[str] = []

    def _section(title: str, content: str) -> None:
        if content:
            sections.append(f"{title} - {f_name} (Parcours : {p_name}):\n{content}")

    _section("Objectif de la formation", fd.objectif_formation)
    _section("Contenu de la formation", fd.contenu_formation)
    _section("Résultats attendus", fd.resultats_attendus)
    _section("Condition d'admission", fd.admission)
    _section("Poursuite d'études", fd.poursuite_etudes)
    _section("Organisation pédagogique", fd.organisation_pedagogique)
    _section("Informations pratiques", fd.informations_pratiques)
    _section("Description de la mention", fd.description_mention)
    _section("Formation continue et apprentissage", fd.formation_continue_et_apprentissage)

    if fd.extras and fd.extras.extra:
        extra = fd.extras.extra
        _section("Compétences acquises", extra.competences_acquises)
        _section("Présentation de la formation", extra.description_haut)
        _section("Informations complémentaires", extra.description_bas)

    if fd.action:
        action = fd.action
        action_lines = [f"Modalités pratiques - {p_name} (Formation : {f_name})"]
        if action.rythme_formation:
            action_lines.append(f"Rythme : {action.rythme_formation}")
        if action.modalites_enseignement:
            action_lines.append(f"Modalités d'enseignement : {action.modalites_enseignement}")
        if action.modalites_alternance:
            action_lines.append(f"Alternance : {action.modalites_alternance}")
        if action.conditions_specifiques:
            action_lines.append(f"Conditions spécifiques : {action.conditions_specifiques}")
        if len(action_lines) > 1:
            sections.append("\n".join(action_lines))

    if ft_competences:
        sections.append(
            f"Compétences métier visées - {p_name} (codes ROME : {', '.join(rome_codes)}):\n{ft_competences}"
        )

    _add_chunks(chunks, sections, "offres_detail", p_id, offres_meta)

    # --- Maquette ---
    for semestre in maquette.semestres:
        sem_lines = [
            f"Programme du Semestre {semestre.ordre} — {p_name} (Formation : {f_name})",
            f"ECTS du semestre : {semestre.ects}",
        ]
        for ue in semestre.ues:
            sem_lines.append(f"\n{ue.libelle_ordre} - {ue.libelle} ({ue.ects} ECTS)")
            for ec in ue.ec:
                if ec.libelle and ec.libelle != "-" and _is_french_ec(ec):
                    ec_line = f"  - {ec.numero} : {ec.libelle}"
                    if ec.ects:
                        ec_line += f" ({ec.ects} ECTS)"
                    sem_lines.append(ec_line)

        _add_chunks(
            chunks,
            ["\n".join(sem_lines)],
            "maquette",
            p_id,
            {**maquette_meta, "semestre": semestre.ordre},
        )

        for ue in semestre.ues:
            ue_lines = [
                f"{ue.libelle_ordre} - {ue.libelle} — Semestre {semestre.ordre} — {p_name} (Formation : {f_name})",
                f"ECTS : {ue.ects}",
            ]
            has_content = False
            for ec in ue.ec:
                if not ec.libelle or ec.libelle == "-" or not _is_french_ec(ec):
                    continue
                ec_header = f"\n{ec.numero} : {ec.libelle}"
                if ec.ects:
                    ec_header += f" ({ec.ects} ECTS)"
                if ec.nature_ec:
                    ec_header += f" — {ec.nature_ec}"
                ue_lines.append(ec_header)
                if ec.description:
                    ue_lines.append(f"Description : {ec.description}")
                    has_content = True
                if ec.objectifs:
                    ue_lines.append(f"Objectifs : {ec.objectifs}")
                    has_content = True

            if not has_content:
                continue

            _add_chunks(
                chunks,
                ["\n".join(ue_lines)],
                "maquette_ue",
                p_id,
                {**maquette_meta, "semestre": semestre.ordre, "ue": ue.libelle_ordre},
            )

    return chunks


async def _process_formation(
    formation_summary,
    oreof_client: OreofClient,
    ft_client: FranceTravailClient,
    model: SentenceTransformer,
    formation_sem: asyncio.Semaphore,
    parcours_sem: asyncio.Semaphore,
    loop: asyncio.AbstractEventLoop,
    thread_pool: concurrent.futures.ThreadPoolExecutor,
) -> int:
    """
    Processes one formation end-to-end under the formation semaphore.

    Steps: collect chunks → encode in thread → batch insert.
    Returns the number of chunks inserted.
    """
    async with formation_sem:
        print(f"Processing formation: {formation_summary.libelle}")

        # Fetch all parcours concurrently; each parcours parallelises its 3 API calls
        p_results = await asyncio.gather(
            *[
                _collect_parcours_chunks(p, formation_summary, oreof_client, ft_client, parcours_sem)
                for p in formation_summary.parcours
            ],
            return_exceptions=True,
        )
        all_chunks: list[dict] = []
        for p_summary, result in zip(formation_summary.parcours, p_results):
            if isinstance(result, Exception):
                print(f"  [WARN] Failed to collect chunks for {p_summary.libelle}: {result}")
            else:
                all_chunks.extend(result)

        # Aggregate unique composantes from all parcours chunks
        composantes: list[str] = []
        seen_comp: set[str] = set()
        for chunk in all_chunks:
            comp = (chunk.get("metadata") or {}).get("composante")
            if isinstance(comp, list):
                for c in comp:
                    if c and c not in seen_comp:
                        seen_comp.add(c)
                        composantes.append(c)
            elif isinstance(comp, str) and comp and comp not in seen_comp:
                seen_comp.add(comp)
                composantes.append(comp)

        # Formation summary chunk — includes composantes so filters work on it too
        parcours_labels = ", ".join(p.libelle for p in formation_summary.parcours)
        summary_text = (
            f"Formation universitaire intitulée {formation_summary.libelle}. "
            f"Parcours disponibles : {parcours_labels}."
        )
        formation_meta: dict = {
            "libelle": formation_summary.libelle,
            "formation_id": formation_summary.id,
            "universite": "URCA",
        }
        if composantes:
            formation_meta["composante"] = composantes
        all_chunks.insert(
            0,
            {
                "content": summary_text,
                "doc_type": "formation",
                "source_id": str(formation_summary.id),
                "metadata": formation_meta,
            },
        )

        # Encode in a thread so the event loop stays free for other formations' I/O.
        # PyTorch will internally use all available CPU cores for matrix operations.
        texts = [f"passage: {c['content']}" for c in all_chunks]
        print(f"  [{formation_summary.libelle}] Encoding {len(texts)} chunks...")
        encode_fn = functools.partial(
            model.encode, texts, batch_size=EMBEDDING_BATCH_SIZE, show_progress_bar=False
        )
        embeddings = await loop.run_in_executor(thread_pool, encode_fn)

        for chunk, emb in zip(all_chunks, embeddings):
            chunk["embedding"] = emb.tolist()

        # Batch insert (single pipelined executemany)
        await db_client.insert_documents_batch(all_chunks)
        n = len(all_chunks)
        print(f"  [{formation_summary.libelle}] Inserted {n} chunks")

        # Build ROME mapping from offres_detail chunks (already have code_rome + secteurs in metadata)
        mapping_rows: list[dict] = []
        seen_mapping: set[tuple] = set()
        for chunk in all_chunks:
            if chunk.get("doc_type") != "offres_detail":
                continue
            meta = chunk.get("metadata") or {}
            rome_codes = meta.get("code_rome") or []
            sectors = meta.get("secteurs") or []
            source_id = chunk.get("source_id")
            if not rome_codes or not source_id:
                continue
            for code in rome_codes:
                key = (source_id, code)
                if key not in seen_mapping:
                    seen_mapping.add(key)
                    mapping_rows.append({
                        "source_id": source_id,
                        "rome_code": code,
                        "rome_domain": code[0].upper() if code else "",
                        "sectors": sectors,
                    })
        if mapping_rows:
            await db_client.insert_rome_mappings_batch(mapping_rows)
            print(f"  [{formation_summary.libelle}] Mapped {len(mapping_rows)} ROME entries")

        return n


async def ingest_data():
    """
    Récupère les données depuis l'API Oreof, génère les embeddings et les insère dans la base de données.

    Pipeline de traitement par formation :
      1. Collecte des chunks (I/O : appels API, concurrent via asyncio)
      2. Encodage en batch (CPU : run_in_executor → PyTorch utilise tous les cœurs)
      3. Insertion en base (I/O : executemany asyncpg)

    Plusieurs formations avancent simultanément : pendant qu'une encode,
    les autres récupèrent leurs données via l'API.
    """
    print("Initializing database...")
    await init_db()
    await db_client.connect()
    await db_client.truncate_rome_mapping()
    print("ROME mapping table cleared.")

    print("Loading embedding model...")
    model = SentenceTransformer(settings.EMBEDDING_MODEL)

    loop = asyncio.get_event_loop()
    # 1 worker serialises encoding so PyTorch uses all cores for one job at a time.
    thread_pool = concurrent.futures.ThreadPoolExecutor(max_workers=ENCODE_WORKERS)

    formation_sem = asyncio.Semaphore(FORMATION_CONCURRENCY)
    parcours_sem = asyncio.Semaphore(PARCOURS_CONCURRENCY)

    async with ClientSession() as session:
        oreof_client = OreofClient(session, settings.OREOF_API_URL)
        ft_client = FranceTravailClient(session, db_client=db_client)

        print("Fetching formations...")
        formations = await oreof_client.get_formations()
        n_formations = len(formations.formations)
        print(f"Found {n_formations} formations — processing up to {FORMATION_CONCURRENCY} concurrently\n")

        results = await asyncio.gather(
            *[
                _process_formation(
                    f, oreof_client, ft_client, model, formation_sem, parcours_sem, loop, thread_pool
                )
                for f in formations.formations
            ],
            return_exceptions=True,
        )

    thread_pool.shutdown(wait=False)
    await db_client.close()

    total_chunks = sum(r for r in results if isinstance(r, int))
    errors = sum(1 for r in results if isinstance(r, Exception))
    print(f"\nIngestion complete. Inserted {total_chunks} chunks ({errors} formation(s) failed).")


if __name__ == "__main__":
    asyncio.run(ingest_data())
