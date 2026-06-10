import json

import asyncpg
import pgvector.asyncpg

from src.core.config import settings


class DBClient:
    """
    Client pour interagir avec la base de données PostgreSQL/pgvector.
    """

    def __init__(self):
        """
        Initialise une instance de DBClient.
        """
        self.pool = None

    async def connect(self):
        """
        Établit la connexion au pool de base de données.
        """

        async def init_connection(conn):
            await pgvector.asyncpg.register_vector(conn)

        self.pool = await asyncpg.create_pool(settings.DATABASE_URL, init=init_connection)

    async def close(self):
        """
        Ferme le pool de connexions à la base de données.
        """
        if self.pool:
            await self.pool.close()

    async def insert_document(
        self, content: str, embedding: list[float], doc_type: str, source_id: str = None, metadata: dict = None
    ):
        """
        Insère un document et son embedding dans la base de données.

        :param content: Le contenu textuel du document.
        :param embedding: Le vecteur d'embedding du document.
        :param doc_type: Type de document (ex: 'formation', 'parcours').
        :param source_id: ID original de la source.
        :param metadata: Métadonnées supplémentaires.
        """
        async with self.pool.acquire() as conn:
            metadata_json = json.dumps(metadata) if metadata is not None else None
            await conn.execute(
                "INSERT INTO documents (content, embedding, doc_type, source_id, metadata) VALUES ($1, $2, $3, $4, $5)",
                content,
                embedding,
                doc_type,
                source_id,
                metadata_json,
            )

    async def search(self, embedding: list[float], limit: int = 5):
        """
        Recherche les documents les plus similaires à l'embedding donné.

        :param embedding: Le vecteur de requête.
        :type embedding: list[float]
        :param limit: Le nombre maximum de résultats à retourner (défaut: 5).
        :type limit: int
        :return: Une liste d'enregistrements contenant le contenu, la source et le score de similarité.
        :rtype: list[asyncpg.Record]
        """
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT content, doc_type, source_id, metadata, 1 - (embedding <=> $1) as similarity
                FROM documents
                ORDER BY embedding <=> $1
                LIMIT $2
                """,
                embedding,
                limit,
            )

            results = []
            for row in rows:
                item = dict(row)
                if item.get("metadata") and isinstance(item["metadata"], str):
                    try:
                        item["metadata"] = json.loads(item["metadata"])
                    except json.JSONDecodeError:
                        pass
                results.append(item)
            return results

    async def insert_documents_batch(self, documents: list[dict]):
        """
        Inserts multiple documents in a single pipelined executemany call.
        Each document must have: content, embedding, doc_type, and optionally source_id, metadata.
        """
        async with self.pool.acquire() as conn:
            await conn.executemany(
                "INSERT INTO documents (content, embedding, doc_type, source_id, metadata)"
                " VALUES ($1, $2, $3, $4, $5)",
                [
                    (
                        doc["content"],
                        doc["embedding"],
                        doc["doc_type"],
                        doc.get("source_id"),
                        json.dumps(doc["metadata"]) if doc.get("metadata") is not None else None,
                    )
                    for doc in documents
                ],
            )

    async def get_by_source_ids(self, source_ids: list[str], doc_types: list[str] = None, limit: int = 500):
        """
        Retrieves document chunks whose source_id exactly matches one of the given IDs. Optionally restricted to specific doc_types.

        :param source_ids: List of source IDs to fetch (e.g. ["42", "738"]).
        :param doc_types: Optional list of doc types to restrict results to.
        :param limit: Maximum number of results.
        :return: List of matching documents.
        """
        async with self.pool.acquire() as conn:
            if doc_types:
                rows = await conn.fetch(
                    """
                    SELECT content, doc_type, source_id, metadata
                    FROM documents
                    WHERE source_id = ANY($1::text[]) AND doc_type = ANY($2::text[])
                    LIMIT $3
                    """,
                    source_ids,
                    doc_types,
                    limit,
                )
            else:
                rows = await conn.fetch(
                    """
                    SELECT content, doc_type, source_id, metadata
                    FROM documents
                    WHERE source_id = ANY($1::text[])
                    LIMIT $2
                    """,
                    source_ids,
                    limit,
                )

            results = []
            for row in rows:
                item = dict(row)
                if item.get("metadata") and isinstance(item["metadata"], str):
                    try:
                        item["metadata"] = json.loads(item["metadata"])
                    except json.JSONDecodeError:
                        pass
                results.append(item)
            return results

    async def search_with_filters(
        self,
        embedding: list[float],
        limit: int = 10,
        include_composantes: list[str] = None,
        exclude_composantes: list[str] = None,
    ):
        """
        Semantic search with optional composante inclusion/exclusion filters.

        Filters operate on the JSONB metadata->composante array using ILIKE patterns
        so partial names (e.g. "%inspe%") match full values like "INSPE de l'académie de Reims".

        :param include_composantes: ILIKE patterns; a document matches if ANY element of its
            composante array matches ANY of these patterns.
        :param exclude_composantes: ILIKE patterns; a document is excluded if ANY element of its
            composante array matches ANY of these patterns.
        """
        async with self.pool.acquire() as conn:
            conditions: list[str] = []
            params: list = [embedding, limit]
            idx = 3

            for pattern in exclude_composantes or []:
                conditions.append(
                    f"NOT EXISTS ("
                    f"SELECT 1 FROM jsonb_array_elements_text(COALESCE(metadata->'composante', '[]'::jsonb)) _e"
                    f" WHERE _e ILIKE ${idx})"
                )
                params.append(pattern)
                idx += 1

            if include_composantes:
                sub = " OR ".join(
                    f"EXISTS ("
                    f"SELECT 1 FROM jsonb_array_elements_text(COALESCE(metadata->'composante', '[]'::jsonb)) _e"
                    f" WHERE _e ILIKE ${i})"
                    for i, _ in enumerate(include_composantes, start=idx)
                )
                conditions.append(f"({sub})")
                params.extend(include_composantes)
                idx += len(include_composantes)

            where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

            rows = await conn.fetch(
                f"""
                SELECT content, doc_type, source_id, metadata, 1 - (embedding <=> $1) as similarity
                FROM documents
                {where}
                ORDER BY embedding <=> $1
                LIMIT $2
                """,
                *params,
            )

            results = []
            for row in rows:
                item = dict(row)
                if item.get("metadata") and isinstance(item["metadata"], str):
                    try:
                        item["metadata"] = json.loads(item["metadata"])
                    except json.JSONDecodeError:
                        pass
                results.append(item)
            return results

    async def count_documents(self):
        """
        Compte le nombre total de documents dans la base.

        :return: Le nombre de documents.
        :rtype: int
        """
        async with self.pool.acquire() as conn:
            return await conn.fetchval("SELECT COUNT(*) FROM documents")

    async def list_by_type(
        self,
        doc_type: str,
        keyword: str = None,
        limit: int = 100,
        include_composantes: list[str] = None,
        exclude_composantes: list[str] = None,
    ):
        """
        Liste tous les documents d'un type donné (formation, parcours, etc.).

        :param doc_type: Type de document à lister
        :param keyword: Mot-clé optionnel pour filtrer les résultats (regex dans le contenu)
        :param include_composantes: ILIKE patterns; ne retenir que ces composantes
        :param exclude_composantes: ILIKE patterns; exclure ces composantes
        :param limit: Nombre maximum de résultats
        :return: Liste des documents
        """
        async with self.pool.acquire() as conn:
            conditions = ["doc_type = $1"]
            params: list = [doc_type]
            idx = 2

            if keyword:
                flexible_keyword = keyword.replace(" ", r"[\s\-\_,]*(?:et)?[\s\-\_,]*")
                keyword_pattern = rf"\y{flexible_keyword}[a-zéèêàâôûïü]*\y"
                conditions.append(f"content ~* ${idx}")
                params.append(keyword_pattern)
                idx += 1

            for pattern in exclude_composantes or []:
                conditions.append(
                    f"NOT EXISTS ("
                    f"SELECT 1 FROM jsonb_array_elements_text(COALESCE(metadata->'composante', '[]'::jsonb)) _e"
                    f" WHERE _e ILIKE ${idx})"
                )
                params.append(pattern)
                idx += 1

            if include_composantes:
                sub = " OR ".join(
                    f"EXISTS ("
                    f"SELECT 1 FROM jsonb_array_elements_text(COALESCE(metadata->'composante', '[]'::jsonb)) _e"
                    f" WHERE _e ILIKE ${i})"
                    for i, _ in enumerate(include_composantes, start=idx)
                )
                conditions.append(f"({sub})")
                params.extend(include_composantes)
                idx += len(include_composantes)

            where = " AND ".join(conditions)
            rows = await conn.fetch(
                f"""
                SELECT id, content, doc_type, source_id, metadata
                FROM documents
                WHERE {where}
                ORDER BY source_id
                LIMIT ${idx}
                """,
                *params,
                limit,
            )

            results = []
            for row in rows:
                item = dict(row)
                if item.get("metadata") and isinstance(item["metadata"], str):
                    try:
                        item["metadata"] = json.loads(item["metadata"])
                    except json.JSONDecodeError:
                        pass
                results.append(item)
            return results


    async def truncate_rome_mapping(self) -> None:
        """Vide la table de mapping ROME avant un re-ingest.

        Contrairement à france_travail_cache, ce mapping est lié à l'état courant
        d'Oreof et doit être reconstruit à chaque ingestion.
        """
        async with self.pool.acquire() as conn:
            await conn.execute("TRUNCATE TABLE formation_rome_mapping")

    async def insert_rome_mappings_batch(self, entries: list[dict]) -> None:
        """Insère en batch les entrées source_id ↔ rome_code ↔ secteurs.

        Chaque entry : ``{"source_id": str, "rome_code": str, "rome_domain": str, "sectors": list[str]}``.
        Utilise un UPSERT pour être idempotent.

        :param entries: Liste de dicts de mapping.
        :type entries: list[dict]
        """
        if not entries:
            return
        async with self.pool.acquire() as conn:
            await conn.executemany(
                """
                INSERT INTO formation_rome_mapping (source_id, rome_code, rome_domain, sectors)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT (source_id, rome_code) DO UPDATE
                    SET sectors = EXCLUDED.sectors
                """,
                [(e["source_id"], e["rome_code"], e["rome_domain"], e["sectors"]) for e in entries],
            )

    async def get_source_ids_for_sector(self, sector: str) -> list[str]:
        """Retourne les source_ids des parcours couvrant un secteur donné.

        :param sector: Nom du secteur France Travail (ex: 'Informatique et télécoms').
        :type sector: str
        :return: Liste de source_ids (parcours_ids).
        :rtype: list[str]
        """
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT DISTINCT source_id FROM formation_rome_mapping WHERE $1 = ANY(sectors)",
                sector,
            )
        return [row["source_id"] for row in rows]

    async def get_source_ids_for_domains(self, domains: list[str]) -> list[str]:
        """Retourne les source_ids dont le code ROME appartient aux grands domaines donnés.

        Utilisé comme fallback quand le mapping secteur est vide : on cherche par
        domaine ROME (ex: ['H', 'I'] pour Mécanique) plutôt que par secteur exact.

        :param domains: Liste de lettres de domaine ROME (ex: ['H', 'I']).
        :type domains: list[str]
        :return: Liste de source_ids.
        :rtype: list[str]
        """
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT DISTINCT source_id FROM formation_rome_mapping WHERE rome_domain = ANY($1::text[])",
                domains,
            )
        return [row["source_id"] for row in rows]

    async def count_rome_mappings(self) -> int:
        """Nombre total d'entrées dans formation_rome_mapping (diagnostic)."""
        async with self.pool.acquire() as conn:
            return await conn.fetchval("SELECT COUNT(*) FROM formation_rome_mapping")

    async def search_with_source_ids(
        self, embedding: list[float], source_ids: list[str], limit: int = 15
    ) -> list:
        """Recherche vectorielle restreinte à un sous-ensemble de source_ids.

        Permet de pré-filtrer sur les formations d'un secteur avant la recherche cosine.

        :param embedding: Vecteur de la requête.
        :type embedding: list[float]
        :param source_ids: Liste de source_ids à considérer.
        :type source_ids: list[str]
        :param limit: Nombre max de résultats.
        :type limit: int
        :return: Liste de documents avec score de similarité.
        :rtype: list
        """
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT content, doc_type, source_id, metadata,
                       1 - (embedding <=> $1) AS similarity
                FROM documents
                WHERE source_id = ANY($2::text[])
                ORDER BY embedding <=> $1
                LIMIT $3
                """,
                embedding,
                source_ids,
                limit,
            )
        results = []
        for row in rows:
            item = dict(row)
            if item.get("metadata") and isinstance(item["metadata"], str):
                try:
                    item["metadata"] = json.loads(item["metadata"])
                except json.JSONDecodeError:
                    pass
            results.append(item)
        return results

    async def get_ft_skills(self, rome_code: str) -> list[dict] | None:
        """Retourne les compétences mises en cache pour un code ROME, ou None si absent.

        :param rome_code: Code ROME (ex: 'M1612').
        :type rome_code: str
        :return: Liste de compétences ou None si pas encore en cache.
        :rtype: list[dict] | None
        """
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT skills FROM france_travail_cache WHERE rome_code = $1",
                rome_code,
            )
        if row is None:
            return None
        skills = row["skills"]
        if isinstance(skills, str):
            try:
                skills = json.loads(skills)
            except json.JSONDecodeError:
                skills = []
        return skills

    async def set_ft_skills(self, rome_code: str, skills: list[dict]) -> None:
        """Persiste les compétences d'un code ROME dans le cache DB.

        Utilise un UPSERT pour écraser une éventuelle entrée existante.

        :param rome_code: Code ROME.
        :type rome_code: str
        :param skills: Liste de compétences à stocker.
        :type skills: list[dict]
        """
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO france_travail_cache (rome_code, skills, fetched_at)
                VALUES ($1, $2::jsonb, NOW())
                ON CONFLICT (rome_code) DO UPDATE
                    SET skills = EXCLUDED.skills, fetched_at = NOW()
                """,
                rome_code,
                json.dumps(skills),
            )


db_client = DBClient()
