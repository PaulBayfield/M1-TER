from aiohttp import ClientSession, ContentTypeError
from xmltodict import parse

from . import __headers__
from .objects.formations import Formations
from .objects.maquette import Maquette
from .objects.offres import Offres
from .objects.parcours import Parcours


class OreofRequests:
    """
    La classe OreofRequests gère les requêtes HTTP vers l'API Oreof.
    """

    def __init__(self, session: ClientSession, base_url: str) -> None:
        """
        Initialise une instance de OreofRequests.

        :param session: La session HTTP aiohttp à utiliser pour les requêtes.
        :type session: ClientSession
        :param base_url: L'URL de base de l'API Oreof.
        :type base_url: str
        """
        self.session = session
        self.base_url = base_url

    async def get_formations(self) -> Formations:
        """
        Récupère toutes les formations depuis l'API Oreof.

        :return: Une liste de dictionnaires représentant les formations.
        :rtype: Formations
        """
        try:
            async with self.session.get(f"{self.base_url}/api/site/web", headers=__headers__, ssl=False) as response:
                json: list[dict] = await response.json()
                if response.status != 200:
                    raise Exception(f"Error {response.status}: {json.get('message', 'Unknown error')}")
                else:
                    return Formations(json)
        except ContentTypeError:
            raise Exception("Invalid content type received from the API")

    async def get_parcours(self, formation_id: str) -> Formations:
        """
        Récupère les parcours d'une formation spécifique depuis l'API Oreof.

        :param formation_id: L'ID de la formation.
        :type formation_id: str
        :return: Une liste de dictionnaires représentant les parcours de la formation.
        :rtype: Formations
        """
        try:
            async with self.session.get(
                f"{self.base_url}/parcours/{formation_id}/export-json-urca", headers=__headers__, ssl=False
            ) as response:
                json: list[dict] = await response.json()
                if response.status != 200:
                    raise Exception(f"Error {response.status}: {json.get('message', 'Unknown error')}")
                else:
                    return Parcours(json)
        except ContentTypeError:
            raise Exception("Invalid content type received from the API")

    async def get_maquette(self, parcours_id: str) -> Maquette:
        """
        Récupère la maquette pédagogique d'un parcours spécifique depuis l'API Oreof.

        :param parcours_id: L'ID du parcours.
        :type parcours_id: str
        :return: Un dictionnaire représentant la maquette pédagogique du parcours.
        :rtype: Maquette
        """
        try:
            async with self.session.get(
                f"{self.base_url}/parcours/{parcours_id}/maquette/export-json", headers=__headers__, ssl=False
            ) as response:
                json: dict = await response.json()
                if response.status != 200:
                    raise Exception(f"Error {response.status}: {json.get('message', 'Unknown error')}")
                else:
                    return Maquette(json)
        except ContentTypeError:
            raise Exception("Invalid content type received from the API")

    async def get_xml_lheo(self, parcours_id: str) -> str:
        """
        Récupère le XML LHEO d'un parcours spécifique depuis l'API Oreof.

        :param parcours_id: L'ID du parcours.
        :type parcours_id: str
        :return: Le contenu XML LHEO du parcours.
        :rtype: str
        """
        try:
            async with self.session.get(
                f"{self.base_url}/parcours/{parcours_id}/export-xml-lheo", headers=__headers__, ssl=False
            ) as response:
                xml_content: str = await response.text()
                if response.status != 200:
                    raise Exception(f"Error {response.status}: {xml_content}")
                else:
                    parsed_xml: dict = parse(xml_content)
                    return Offres(parsed_xml.get("lheo", {}).get("offres", {}))
        except ContentTypeError:
            raise Exception("Invalid content type received from the API")
