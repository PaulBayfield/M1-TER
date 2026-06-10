from dataclasses import dataclass

from .object import Object


@dataclass(init=False, repr=True, eq=True)
class Metadata(Object):
    """
    Représente les métadonnées d'un parcours dans l'API Oreof.
    """

    domaine: str
    type_formation: list[str]
    localisation: list[str]
    faculte_ecole_institut: list[str]
    public_concerne: list[str]
    niveau_francais: str

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de Metadata à partir d'un dictionnaire de données.

        :param data: Dictionnaire contenant les données des métadonnées.
        :type data: dict
        """
        super().__init__(data)

        self.domaine = data.get("domaine")
        self.type_formation = data.get("type-formation", [])
        self.localisation = data.get("localisation", [])
        self.faculte_ecole_institut = data.get("faculte-ecole-institut", [])
        self.public_concerne = data.get("public-concerne", [])
        self.niveau_francais = data.get("niveau-francais")

    def to_dict(self) -> dict:
        """
        Convertit l'objet Metadata en un dictionnaire.

        :return: Dictionnaire représentant les métadonnées.
        :rtype: dict
        """
        return super().to_dict(
            {
                "domaine": self.domaine,
                "type-formation": self.type_formation,
                "localisation": self.localisation,
                "faculte-ecole-institut": self.faculte_ecole_institut,
                "public-concerne": self.public_concerne,
                "niveau-francais": self.niveau_francais,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Parcours(Object):
    """
    Représente les parcours d'une formation dans l'API Oreof.
    """

    description: str
    ects: int
    metadata: Metadata
    xml_lheo: str
    fiche_pdf: str
    maquette_pdf: str
    maquette_json: str

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de Parcours à partir d'un dictionnaire de données.

        :param data: Dictionnaire contenant les données des parcours.
        :type data: dict
        """
        super().__init__(data)

        self.description = self.clean_html(data.get("description"))
        self.ects = data.get("ects")
        self.metadata = Metadata(data.get("metadata", {}))
        self.xml_lheo = data.get("xml-lheo")
        self.fiche_pdf = data.get("fiche-pdf")
        self.maquette_pdf = data.get("maquette-pdf")
        self.maquette_json = data.get("maquette-json")

    def to_dict(self) -> dict:
        """
        Convertit l'objet Parcours en un dictionnaire.

        :return: Dictionnaire représentant les parcours.
        :rtype: dict
        """
        return super().to_dict(
            {
                "description": self.description,
                "ects": self.ects,
                "metadata": self.metadata.to_dict(),
                "xml-lheo": self.xml_lheo,
                "fiche-pdf": self.fiche_pdf,
                "maquette-pdf": self.maquette_pdf,
                "maquette-json": self.maquette_json,
            }
        )
