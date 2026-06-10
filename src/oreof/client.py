import asyncio

from aiohttp import ClientSession
from async_timeout import timeout

from src.core.config import settings

from .objects.formations import Formations
from .requests import OreofRequests


class OreofClient(object):
    """
    La classe OreofClient est le point d'entrée principal pour interagir avec l'API Oreof.
    """

    def __init__(self, session: ClientSession, base_url: str) -> None:
        """
        Initialise une instance de OreofClient.

        :param session: La session HTTP aiohttp à utiliser pour les requêtes.
        :type session: ClientSession
        :param base_url: L'URL de base de l'API Oreof.
        :type base_url: str
        """
        self.requests_client: OreofRequests = OreofRequests(session=session, base_url=base_url)

    async def get_formations(self) -> Formations:
        """
        Récupère toutes les formations depuis l'API Oreof.

        :return: Une liste de dictionnaires représentant les formations.
        :rtype: Formations
        """
        try:
            async with timeout(settings.OREOF_TIMEOUT):
                return await self.requests_client.get_formations()
        except asyncio.TimeoutError:
            raise Exception("La requête a mis trop de temps à répondre.")

    async def get_parcours(self, formation_id: str) -> Formations:
        """
        Récupère les parcours d'une formation spécifique depuis l'API Oreof.

        :param formation_id: L'ID de la formation.
        :type formation_id: str
        :return: Une liste de dictionnaires représentant les parcours de la formation.
        :rtype: Formations
        """
        try:
            async with timeout(settings.OREOF_TIMEOUT):
                return await self.requests_client.get_parcours(formation_id)
        except asyncio.TimeoutError:
            raise Exception("La requête a mis trop de temps à répondre.")

    async def get_maquette(self, formation_id: str) -> Formations:
        """
        Récupère la maquette pédagogique d'une formation spécifique depuis l'API Oreof.

        :param formation_id: L'ID de la formation.
        :type formation_id: str
        :return: Une liste de dictionnaires représentant la maquette pédagogique de la formation.
        :rtype: Formations
        """
        try:
            async with timeout(settings.OREOF_TIMEOUT):
                return await self.requests_client.get_maquette(formation_id)
        except asyncio.TimeoutError:
            raise Exception("La requête a mis trop de temps à répondre.")

    async def get_offres(self, formation_id: str) -> Formations:
        """
        Récupère les offres d'emploi associées à une formation spécifique depuis l'API Oreof.

        :param formation_id: L'ID de la formation.
        :type formation_id: str
        :return: Une liste de dictionnaires représentant les offres d'emploi de la formation.
        :rtype: Formations
        """
        try:
            async with timeout(settings.OREOF_TIMEOUT):
                return await self.requests_client.get_xml_lheo(formation_id)
        except asyncio.TimeoutError:
            raise Exception("La requête a mis trop de temps à répondre.")
