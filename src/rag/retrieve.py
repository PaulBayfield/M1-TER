import asyncio
import logging

from sentence_transformers import SentenceTransformer

from src.core.config import settings
from src.france_travail.sectors import SECTOR_TO_ROME_DOMAINS

from ..database import db_client

logger = logging.getLogger(__name__)


class Retriever:
    """
    Classe responsable de la récupération de documents pertinents (Retrieval).

    Cette classe utilise un modèle d'embedding (SentenceTransformer) pour vectoriser les requêtes
    et effectue une recherche de similarité cosine dans la base de données via `pgvector`.
    """

    def __init__(self):
        """
        Initialise le modèle d'embedding.
        """
        self.model = SentenceTransformer(settings.EMBEDDING_MODEL)

    async def initialize(self):
        """
        Initialise la connexion à la base de données.

        Cette méthode doit être appelée avant toute opération de récupération.
        """
        await db_client.connect()

    async def retrieve(self, query: str, limit: int = settings.RETRIEVAL_LIMIT) -> list:
        """
        Récupère les documents les plus pertinents pour une requête donnée.

        Encode la requête en vecteur et interroge la base de données pour trouver
        les voisins les plus proches (recherche sémantique).

        :param query: La requête utilisateur (texte brut).
        :type query: str
        :param limit: Nombre maximum de documents à récupérer. Par défaut config.RETRIEVAL_LIMIT.
        :type limit: int
        :return: Une liste de dictionnaires représentant les documents trouvés (avec score de similarité).
        :rtype: list
        """
        embedding = self.model.encode(f"query: {query}").tolist()
        results = await db_client.search(embedding, limit=limit)
        return results

    async def retrieve_with_filters(
        self,
        query: str,
        include_composantes: list[str] = None,
        exclude_composantes: list[str] = None,
        limit: int = settings.RETRIEVAL_LIMIT,
    ) -> list:
        """
        Semantic search with composante inclusion/exclusion metadata filters.

        :param include_composantes: ILIKE patterns for composantes to include.
        :param exclude_composantes: ILIKE patterns for composantes to exclude.
        """
        embedding = self.model.encode(f"query: {query}").tolist()
        return await db_client.search_with_filters(
            embedding,
            limit=limit,
            include_composantes=include_composantes,
            exclude_composantes=exclude_composantes,
        )

    async def retrieve_for_sector(
        self, query: str, sector: str, limit: int = settings.RETRIEVAL_LIMIT
    ) -> list:
        """Recherche vectorielle pré-filtrée sur les formations d'un secteur donné.

        Ordre de priorité :
        1. source_ids depuis ``formation_rome_mapping`` filtrés par secteur exact
        2. source_ids filtrés par grand domaine ROME (ex: H, I pour Mécanique)
        3. Recherche globale sans filtre (dernier recours)

        :param query: Requête utilisateur.
        :param sector: Secteur France Travail sélectionné.
        :param limit: Nombre max de résultats.
        :return: Liste de documents avec score de similarité.
        """
        embedding = self.model.encode(f"query: {query}").tolist()

        # 1. Mapping exact par secteur
        source_ids = await db_client.get_source_ids_for_sector(sector)
        if source_ids:
            logger.info("Sector '%s': %d source_ids via sector mapping", sector, len(source_ids))
            return await db_client.search_with_source_ids(embedding, source_ids, limit=limit)

        logger.info("Sector '%s': 0 source_ids via sector mapping — trying domain fallback", sector)

        # 2. Fallback par domaine ROME
        domains = SECTOR_TO_ROME_DOMAINS.get(sector, [])
        if domains:
            domain_ids = await db_client.get_source_ids_for_domains(domains)
            if domain_ids:
                logger.info(
                    "Sector '%s': no sector mapping, %d source_ids via ROME domains %s",
                    sector, len(domain_ids), domains,
                )
                return await db_client.search_with_source_ids(embedding, domain_ids, limit=limit)
            logger.info("Sector '%s': ROME domains %s also returned 0 source_ids", sector, domains)
        else:
            logger.info("Sector '%s': no ROME domains configured", sector)

        # 3. Fallback global
        total = await db_client.count_rome_mappings()
        logger.warning(
            "Sector '%s': no ROME mapping found (table has %d rows total) — global fallback",
            sector, total,
        )
        return await db_client.search(embedding, limit=limit)

    async def get_by_source_ids(self, source_ids: list[str], doc_types: list[str] = None) -> list:
        """
        Retrieves document chunks by exact source_id match, for targeted ID-based retrieval.

        :param source_ids: List of source IDs to fetch.
        :param doc_types: Optional list of doc types to restrict the search.
        :return: List of matching documents (without similarity scores).
        """
        return await db_client.get_by_source_ids(source_ids, doc_types=doc_types)

    async def close(self):
        """
        Ferme la connexion à la base de données.
        """
        await db_client.close()


async def test_search():
    """
    Fonction de test rapide pour la recherche.
    """
    retriever = Retriever()
    await retriever.initialize()

    query = "intelligence artificielle"
    print(f"Searching for: {query}")
    results = await retriever.retrieve(query)

    for row in results:
        print(f"--- Score: {row['similarity']:.4f} ---")
        print(f"Source: {row['source']}")
        print(f"Content: {row['content'][:200]}...")
        print()

    await retriever.close()


if __name__ == "__main__":
    asyncio.run(test_search())
