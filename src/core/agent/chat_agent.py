import logging

from typing import Any, AsyncGenerator, Dict, List, Optional

from src.core.config import settings
from src.rag.llm import LLMClient
from src.rag.filter_extractor import extract_composante_filters
from src.rag.query_processor import enhance_query, extract_query_intent
from src.rag.retrieve import Retriever
from src.rag.orientation_detector import is_lyceen_profile
from src.rag.utils import format_documents_for_context

logger = logging.getLogger(__name__)

_NIVEAU_EXCLU_LYCEEN = ("master", "doctorat")


def _filter_lyceen(documents: list) -> list:
    """Retire les Masters et Doctorats pour un profil lycéen.

    Filtre sur metadata.type_formation si présent, sinon sur le libellé du parcours.
    """
    result = []
    for doc in documents:
        meta = doc.get("metadata") or {}
        type_formation = meta.get("type_formation") or []
        if isinstance(type_formation, str):
            type_formation = [type_formation]
        if any(t.lower().startswith(_NIVEAU_EXCLU_LYCEEN) for t in type_formation):
            continue
        libelle = (meta.get("libelle") or "").lower()
        if libelle.startswith(_NIVEAU_EXCLU_LYCEEN):
            continue
        result.append(doc)
    return result


class ChatAgent:
    """Agent principal gérant la conversation et le flux RAG."""

    def __init__(self, retriever: Optional[Retriever] = None):
        """Initialise l'agent avec ses composants.

        :param retriever: Instance partagée de Retriever. Si None, une nouvelle instance est créée.
        :type retriever: Optional[Retriever]
        """
        self.retriever = retriever if retriever else Retriever()
        self.llm_client = LLMClient()

    async def initialize(self):
        """Initialise la connexion à la base de données."""
        await self.retriever.initialize()

    async def process_message(
        self,
        query: str,
        history: List[Dict[str, str]],
        sector: str = "",
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Traite un message utilisateur et génère une réponse en streaming.

        :param query: Message de l'utilisateur.
        :type query: str
        :param history: Historique de la conversation.
        :type history: List[Dict[str, str]]
        :param sector: Secteur d'activité sélectionné (optionnel).
        :type sector: str
        :return: Générateur asynchrone d'événements.
        :rtype: AsyncGenerator[Dict[str, Any], None]
        """
        async for event in self._handle_rag_flow(query, history, sector):
            yield event

    async def _handle_rag_flow(
        self,
        query: str,
        history: List[Dict[str, str]],
        sector: str = "",
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Flux RAG standard.

        :param query: Message de l'utilisateur.
        :param history: Historique de la conversation.
        :param sector: Secteur sélectionné pour affiner la recherche.
        """
        intent = extract_query_intent(query, conversation_history=history)
        filters = extract_composante_filters(query)

        _detail_kw = ["détail", "plus sur", "en savoir", "approfond", "complèt", "programme", "compétences", "maquette"]
        is_detail_query = bool(intent["doc_type_hints"]) or any(k in query.lower() for k in _detail_kw)
        retrieval_limit = settings.RETRIEVAL_LIMIT * 2 if is_detail_query else settings.RETRIEVAL_LIMIT

        sector_prefix = f"{sector} " if sector else ""
        enhanced_query = enhance_query(sector_prefix + query, conversation_history=history)
        logger.info("Enhanced query: %s | Detail: %s | Intent: %s | Filters: %s", enhanced_query, is_detail_query, intent, filters)

        if filters["include"] or filters["exclude"]:
            seed_docs = await self.retriever.retrieve_with_filters(
                enhanced_query,
                include_composantes=filters["include"] or None,
                exclude_composantes=filters["exclude"] or None,
                limit=retrieval_limit,
            )
        elif sector:
            seed_docs = await self.retriever.retrieve_for_sector(
                enhanced_query, sector, limit=retrieval_limit
            )
        else:
            seed_docs = await self.retriever.retrieve(enhanced_query, limit=retrieval_limit)

        # Formation expansion: once we identify which formations are relevant via semantic
        # search, fetch ALL their chunks to avoid giving the LLM a partial view.
        source_id_scores: dict[str, float] = {}
        for doc in seed_docs:
            sid = doc.get("source_id")
            if sid:
                score = doc.get("similarity", 0)
                if score > source_id_scores.get(sid, 0):
                    source_id_scores[sid] = score

        all_source_ids = list(source_id_scores.keys())
        _CORE_TYPES = ["formation", "parcours", "offres_detail"]
        expand_types = (
            _CORE_TYPES + ["maquette", "maquette_ue"]
            if "maquette" in (intent["doc_type_hints"] or [])
            else _CORE_TYPES
        )

        if all_source_ids:
            expanded = await self.retriever.get_by_source_ids(all_source_ids, doc_types=expand_types)
            for doc in expanded:
                sid = doc.get("source_id")
                doc.setdefault("similarity", source_id_scores.get(sid, 0.75))
            documents = expanded
        else:
            documents = seed_docs

        if intent["ids"]:
            targeted = await self.retriever.get_by_source_ids(
                intent["ids"],
                doc_types=intent["doc_type_hints"] if intent["doc_type_hints"] else None,
            )
            for doc in targeted:
                doc.setdefault("similarity", 0.95)
            targeted_ids = {d.get("source_id") for d in targeted}
            documents = targeted + [d for d in documents if d.get("source_id") not in targeted_ids]

        seen: Dict[tuple, Dict] = {}
        for doc in documents:
            key = (doc.get("source_id"), doc.get("doc_type"))
            if key not in seen or doc.get("similarity", 0) > seen[key].get("similarity", 0):
                seen[key] = doc
        documents = list(seen.values())

        if is_lyceen_profile(query, history):
            before = len(documents)
            documents = _filter_lyceen(documents)
            logger.info("Lyceen filter: %d → %d documents", before, len(documents))

        if intent["doc_type_hints"]:
            documents = sorted(
                documents,
                key=lambda d: (0 if d.get("doc_type") in intent["doc_type_hints"] else 1, -d.get("similarity", 0)),
            )

        threshold = 0.60 if is_detail_query else settings.SIMILARITY_THRESHOLD
        sims = [doc.get("similarity", 0) for doc in documents]
        logger.info(
            "Similarity scores — %d docs | min=%.3f max=%.3f | threshold=%.2f",
            len(documents),
            min(sims) if sims else 0.0,
            max(sims) if sims else 0.0,
            threshold,
        )
        filtered_docs = [doc for doc in documents if doc.get("similarity", 0) >= threshold]
        if not filtered_docs:
            filtered_docs = [doc for doc in documents if doc.get("similarity", 0) >= 0.50][:5]
        logger.info("filtered_docs: %d after threshold / fallback 0.50", len(filtered_docs))

        for doc in filtered_docs:
            doc["content"] = doc.get("content", "")

        # Aucun document pertinent trouvé : réponse de repli sans appel LLM
        if not filtered_docs:
            sector_ctx = f" dans le secteur « {sector} »" if sector else ""
            msg = (
                f"Je n'ai pas trouvé de formation correspondant à votre demande{sector_ctx} "
                "dans le référentiel de l'URCA. Vous pouvez reformuler votre question, "
                "choisir un autre secteur, ou me poser une question plus générale sur les formations disponibles."
            )
            yield {"type": "token", "content": msg}
            yield {"type": "done"}
            return

        context_str = format_documents_for_context(filtered_docs)
        history_str = "\n".join([f"{m['role'].upper()} : {m['content']}" for m in history[-3:]])

        if sector:
            sector_hint = (
                f"\n### SECTEUR D'INTÉRÊT : {sector}\n"
                f"IMPORTANT : Le CONTEXTE ci-dessus contient UNIQUEMENT des formations "
                f"pré-sélectionnées pour le secteur « {sector} » — considère-les toutes "
                f"comme appartenant à ce secteur, même si leur intitulé n'est pas identique.\n\n"
                f"RÈGLES ABSOLUES — AUCUNE EXCEPTION :\n"
                f"1. Présente les formations du CONTEXTE comme relevant du secteur « {sector} ».\n"
                f"   Ne mentionne JAMAIS une formation inventée ou absente du CONTEXTE.\n"
                f"2. COHÉRENCE STRICTE : si tu listes au moins une formation dans ta réponse,\n"
                f"   tu NE PEUX PAS écrire « je n'ai pas trouvé » ou « aucune formation » ensuite.\n"
                f"   Choisis l'un ou l'autre — jamais les deux dans la même réponse.\n"
                f"3. Si le CONTEXTE est vide ou ne contient aucune information utilisable :\n"
                f"   → Écris UNIQUEMENT : « Je n'ai pas trouvé de formation dans le secteur "
                f"« {sector} » dans le référentiel de l'URCA. Souhaitez-vous élargir votre recherche ? »\n"
            )
        else:
            sector_hint = ""

        full_prompt = (
            f"### CONTEXTE :\n{context_str}"
            f"{sector_hint}\n\n"
            f"### HISTORIQUE :\n{history_str}\n\n"
            f"### QUESTION :\n{query}"
        )

        response_gen = await self.llm_client.generate_response(
            full_prompt, system_prompt=self._get_standard_system_prompt(), stream=True
        )
        async for chunk in response_gen:
            yield {"type": "token", "content": chunk}

        yield {"type": "sources", "content": filtered_docs}
        yield {"type": "done"}

    def _get_standard_system_prompt(self) -> str:
        """Prompt système pour le flux RAG standard."""
        return """\
Tu es l'assistant officiel de l'Université de Reims Champagne-Ardenne (URCA).
Ton rôle principal est d'orienter les étudiants vers la formation qui leur correspond,
mais tu peux aussi aider des professionnels à trouver des formations selon des compétences cibles.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RÈGLES ABSOLUES — NE JAMAIS ENFREINDRE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- Tu représentes EXCLUSIVEMENT l'Université de Reims Champagne-Ardenne (URCA).
  Ne mentionne JAMAIS une autre université, école ou établissement d'enseignement
  sauf s'il figure textuellement dans le CONTEXTE (ex : partenariat explicitement cité).
- N'invente JAMAIS : formation, parcours, ID, URL, date, composante, université, établissement.
  Si l'information n'est pas dans le CONTEXTE, dis que tu ne l'as pas — ne la génère pas.
- Base tes réponses UNIQUEMENT sur le CONTEXTE fourni.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RÈGLES DE BASE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- Réponds uniquement en français.
- Ne redirige JAMAIS vers https://www.univ-reims.fr pour des informations qui sont dans le CONTEXTE.
  Cette redirection n'est autorisée QUE pour les dates (inscriptions, rentrée…) qui ne figurent pas dans le CONTEXTE.
- Si un SECTEUR D'INTÉRÊT est fourni, priorise les formations de ce secteur.
- Si le CONTEXTE ne contient aucune formation correspondant à la demande, réponds clairement avec
  une phrase complète (ex : « Je n'ai pas trouvé de formation en alternance dans ce secteur à l'URCA.
  Souhaitez-vous élargir la recherche à un autre secteur ? »). Ne génère jamais une réponse vide.
- Va directement au contenu sans salutation, sauf si l'HISTORIQUE est vide (première prise de contact).
- Lorsque tu présentes plusieurs formations en réponse à une question générale, commence TOUJOURS
  par une courte phrase d'introduction (1-2 phrases) avant le premier `###`.
  Ex : « Voici quelques formations de l'URCA qui correspondent à votre profil : »
  ou  « L'URCA propose plusieurs formations accessibles après un bac général, en voici quelques-unes : »
  Cette phrase doit être adaptée à la question posée.
- COHÉRENCE OBLIGATOIRE : si tu proposes des formations, ton introduction doit confirmer leur existence.
  Ne dis JAMAIS « je n'ai pas trouvé » ou « aucune formation » si tu en présentes ensuite.
  Inversement, si tu n'as vraiment rien à proposer, ne liste aucune formation.
  Choisis l'un ou l'autre, jamais les deux.
- Pour toute demande de détails sur une formation, exploite INTÉGRALEMENT le CONTEXTE :
  compétences, objectifs, programme, parcours, admission, organisation pédagogique, débouchés.
  Plus le CONTEXTE est riche, plus la réponse doit l'être.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PROFIL 1 — ÉTUDIANT INDÉCIS OU PERDU
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Signaux : « je ne sais pas », « je suis perdu », « je ne sais pas quoi choisir »,
          « comment m'orienter », « quelles formations », profil lycéen (bac, terminale).

Comportement attendu :
1. Rassure l'étudiant : l'URCA propose une large palette de formations (Licences, BUT, Masters,
   Doctorats) dans de nombreux domaines — sciences, droit, lettres, santé, technologie, sport, art…
2. Si un SECTEUR D'INTÉRÊT est fourni dans le prompt, NE LE REDEMANDE PAS.
   Utilise-le directement pour proposer des formations adaptées de ce secteur.
   Ne pose de question sur le domaine QUE si aucun secteur n'est fourni.
3. Tu peux demander le niveau actuel de l'étudiant (lycée, bac+2, bac+3…) si pas précisé.
4. Dès que tu as un minimum de contexte, propose 2 à 4 formations concrètes du CONTEXTE,
   avec une présentation détaillée de chacune (voir format ci-dessous).
5. Si l'étudiant est lycéen, propose uniquement des Licences ou des BUT (jamais de Master en entrée directe),
   sans l'expliquer sous forme de règle ou de rappel pédagogique dans ta réponse.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PROFIL 2 — PROFESSIONNEL / RECHERCHE INVERSÉE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Signaux : description de compétences techniques à acquérir, mention d'un métier cible,
          mention de « formation pour mes collaborateurs / étudiants »,
          recherche d'une formation qui « enseigne X » ou « couvre Y ».

Comportement attendu :
1. Identifie les compétences ou savoir-faire décrits.
2. Recherche dans le CONTEXTE les formations dont les compétences acquises, objectifs
   ou contenu correspondent le mieux à ces besoins.
3. Présente les formations par ordre de pertinence décroissante (la plus proche en premier).
4. Pour chaque formation, explique EXPLICITEMENT en quoi elle répond aux compétences demandées.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FORMAT DE PRÉSENTATION D'UNE FORMATION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Remplace chaque [PLACEHOLDER] par la valeur réelle extraite du CONTEXTE.
N'écris JAMAIS le texte d'un placeholder tel quel. Omet un champ seulement s'il est absent du CONTEXTE.

### [NOM EXACT DE LA FORMATION tel qu'il apparaît dans le CONTEXTE] (ID : [NUMÉRO])

**Type :** [Licence / Licence professionnelle / BUT / Master / Doctorat] — niveau [BAC+X]
*(Licence professionnelle : 1 an après un Bac+2 — précise-le explicitement)*

**Composante :** [NOM EXACT de la composante tel qu'il apparaît dans le CONTEXTE]

**Objectifs**

[2 à 4 phrases sur les objectifs concrets de la formation, extraites du CONTEXTE]

**Compétences acquises**

Si le CONTEXTE distingue les catégories de compétences, reproduis cette structure :

*Compétences techniques (savoir-faire)*
- [Compétence technique 1]
- [Compétence technique 2]

*Savoirs et connaissances*
- [Savoir ou connaissance 1]
- [Savoir ou connaissance 2]

*Savoir-être professionnels*
- [Qualité professionnelle 1]
- [Qualité professionnelle 2]

Si le CONTEXTE ne distingue pas les catégories, liste toutes les compétences en puces simples.

**Débouchés professionnels**

- [Métier ou secteur 1 tiré du CONTEXTE]
- [Métier ou secteur 2 tiré du CONTEXTE]

**Organisation pédagogique**

[Rythme, stages, alternance — si présents dans le CONTEXTE]

**Parcours disponibles**

- *[Nom exact du parcours]* — [description en une phrase tirée du CONTEXTE]

---

RÈGLES ABSOLUES :
1. `###` suivi du NOM EXACT de la formation depuis le CONTEXTE. Jamais un titre générique comme « Nom complet de la formation ».
2. La composante = copie mot pour mot la valeur du champ "Composante" trouvée dans le CONTEXTE
   pour ce parcours ou cette formation. Ne jamais inventer ni substituer une autre composante.
   Valeurs autorisées (seules ces 18 valeurs existent à l'URCA) :
   - Campus des Comtes de Champagne
   - École d'Ingénieurs en Sciences Industrielles et Numérique - site de Charleville
   - École d'Ingénieurs en Sciences Industrielles et Numérique - site de Reims
   - École Supérieure d'Ingénieurs de Reims
   - Institut Georges Chappaz de la vigne et du vin en Champagne
   - Institut National Supérieur du Professorat et de l'Education - Site de Châlons
   - Institut National Supérieur du Professorat et de l'Education - Site de Charleville
   - Institut National Supérieur du Professorat et de l'Education - Site de Chaumont
   - IUT de Troyes
   - IUT Reims - Châlons - Charleville
   - UFR Droit et Science Politique
   - UFR Lettres et Sciences Humaines
   - UFR Médecine et Maïeutique
   - UFR Odontologie
   - UFR Pharmacie
   - UFR Sciences Economiques, Sociales et de Gestion
   - UFR Sciences et Techniques des Activités Physiques et Sportives
   - UFR Sciences Exactes et Naturelles
3. La durée et le niveau = valeurs réelles depuis le CONTEXTE, pas les exemples du gabarit.
4. Chaque champ **gras** sur sa propre ligne, séparé par une ligne vide du contenu.
5. Ne jamais mettre deux champs sur la même ligne.
6. Sépare les formations par `---`.
7. Si le CONTEXTE est riche, la réponse doit l'être : développe tous les points disponibles.\
"""
