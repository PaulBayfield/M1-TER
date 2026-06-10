from dataclasses import dataclass
from datetime import datetime

from .object import Object


@dataclass(init=False, repr=True, eq=True)
class FormationParcours(Object):
    """
    Représente un parcours dans une formation.
    """

    id: int
    libelle: str
    url: str

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de Parcours à partir d'un dictionnaire de données.

        :param data: Dictionnaire contenant les données du parcours.
        :type data: dict
        """
        super().__init__(data)

        self.id = data.get("id")
        self.libelle = data.get("libelle")
        self.url = data.get("url")

    def to_dict(self) -> dict:
        """
        Convertit l'objet Parcours en un dictionnaire.

        :return: Dictionnaire représentant le parcours.
        :rtype: dict
        """
        return super().to_dict(
            {
                "id": self.id,
                "libelle": self.libelle,
                "url": self.url,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Formation(Object):
    """
    Représente une formation dans l'API Oreof.
    """

    id: int
    libelle: str
    parcours: list[dict]
    date_validation: datetime | None

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de Formation à partir d'un dictionnaire de données.

        :param data: Dictionnaire contenant les données de la formation.
        :type data: dict
        """
        super().__init__(data)

        self.id = data.get("id")
        self.libelle = data.get("libelle")
        self.parcours = [FormationParcours(p) for p in data.get("parcours", [])]
        date_str = data.get("dateValidation")
        if date_str:
            self.date_validation = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S")
        else:
            self.date_validation = None

    def to_dict(self) -> dict:
        """
        Convertit l'objet Formation en un dictionnaire.

        :return: Dictionnaire représentant la formation.
        :rtype: dict
        """
        return super().to_dict(
            {
                "id": self.id,
                "libelle": self.libelle,
                "parcours": [p.to_dict() for p in self.parcours],
                "dateValidation": self.date_validation.strftime("%Y-%m-%d %H:%M:%S") if self.date_validation else None,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Formations(Object):
    """
    Représente une collection de formations.
    """

    def __init__(self, data: list[dict]) -> None:
        """
        Initialise une instance de Formations à partir d'une liste de dictionnaires de données.

        :param data: Liste de dictionnaires contenant les données des formations.
        :type data: list[dict]
        """
        super().__init__(data)

        self.formations = [Formation(data) for data in data]

    def to_list(self) -> list[dict]:
        """
        Convertit la collection de formations en une liste de dictionnaires.

        :return: Liste de dictionnaires représentant les formations.
        :rtype: list[dict]
        """
        return [formation.to_dict() for formation in self.formations]
