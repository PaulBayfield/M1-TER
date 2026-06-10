from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

from .object import Object


@dataclass(init=False, repr=True, eq=True)
class VolumeDetail(Object):
    """
    Représente le volume horaire d’un type d’enseignement (CM, TD ou TP).
    """

    presentiel: int
    distanciel: int

    def __init__(self, volume_type: str, data: dict) -> None:
        """
        Initialise un volume détaillé à partir d’un dictionnaire.

        :param volume_type: Type de volume (CM, TD ou TP).
        :type volume_type: str
        :param data: Données du volume.
        :type data: dict
        """
        super().__init__({**data, "volume_type": volume_type})

        self.volume_type = volume_type
        self.presentiel = data.get("presentiel", 0)
        self.distanciel = data.get("distanciel", 0)

    def to_dict(self) -> dict:
        """
        Convertit le volume détaillé en dictionnaire.

        :return: Dictionnaire représentant le volume.
        :rtype: dict
        """
        return super().to_dict(
            {
                "volume_type": self.volume_type,
                "presentiel": self.presentiel,
                "distanciel": self.distanciel,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Volumes(Object):
    """
    Représente l’ensemble des volumes horaires d’un élément pédagogique.
    """

    CM: VolumeDetail
    TD: VolumeDetail
    TP: VolumeDetail
    autonomie: int

    def __init__(self, data: dict) -> None:
        """
        Initialise les volumes à partir d’un dictionnaire.

        :param data: Données des volumes.
        :type data: dict
        """
        super().__init__(data)

        self.CM = VolumeDetail("CM", data.get("CM", {}))
        self.TD = VolumeDetail("TD", data.get("TD", {}))
        self.TP = VolumeDetail("TP", data.get("TP", {}))
        self.autonomie = data.get("autonomie", 0)

    def to_dict(self) -> dict:
        """
        Convertit les volumes en dictionnaire.

        :return: Dictionnaire représentant les volumes.
        :rtype: dict
        """
        return super().to_dict(
            {
                "CM": self.CM.to_dict(),
                "TD": self.TD.to_dict(),
                "TP": self.TP.to_dict(),
                "autonomie": self.autonomie,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Enseignant(Object):
    """
    Représente un enseignant référent.
    """

    nom: str
    email: str

    def __init__(self, data: dict) -> None:
        """
        Initialise un enseignant à partir d’un dictionnaire.

        :param data: Données de l’enseignant.
        :type data: dict
        """
        super().__init__(data)

        self.nom = data.get("nom")
        self.email = data.get("email").lower()

    def to_dict(self) -> dict:
        """
        Convertit l’enseignant en dictionnaire.

        :return: Dictionnaire représentant l’enseignant.
        :rtype: dict
        """
        return super().to_dict(
            {
                "nom": self.nom,
                "email": self.email,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class EC(Object):
    """
    Représente un Élément Constitutif (EC).
    """

    ordre: int
    numero: str
    libelle: str
    libelle_anglais: str
    sigle: str
    nature_ec: str
    ects: int
    valide: bool
    valide_date: Optional[datetime]
    enseignant_referent: Optional[Enseignant]
    description: str
    objectifs: str
    langues_supports: List[str]
    langues_dispense_cours: List[str]
    volumes: Volumes

    def __init__(self, data: dict) -> None:
        """
        Initialise un EC à partir d’un dictionnaire.

        :param data: Données de l’EC.
        :type data: dict
        """
        super().__init__(data)

        self.ordre = data.get("ordre")
        self.numero = data.get("numero")
        self.libelle = data.get("libelle")
        self.libelle_anglais = data.get("libelle_anglais")
        self.sigle = data.get("sigle")
        self.nature_ec = data.get("nature_ec")
        self.ects = data.get("ects")
        self.valide = data.get("valide", False)

        date_str = data.get("valide_date")
        self.valide_date = datetime.fromisoformat(date_str) if date_str else None

        enseignant = data.get("enseignant_referent")
        self.enseignant_referent = Enseignant(enseignant) if enseignant else None

        self.description = self.clean_html(data.get("description", ""))
        self.objectifs = self.clean_html(data.get("objectifs", ""))
        self.langues_supports = data.get("langues_supports", [])
        self.langues_dispense_cours = data.get("langues_dispense_cours", [])
        self.volumes = Volumes(data.get("volumes", {}))

    def to_dict(self) -> dict:
        """
        Convertit l’EC en dictionnaire.

        :return: Dictionnaire représentant l’EC.
        :rtype: dict
        """
        return super().to_dict(
            {
                "ordre": self.ordre,
                "numero": self.numero,
                "libelle": self.libelle,
                "libelle_anglais": self.libelle_anglais,
                "sigle": self.sigle,
                "nature_ec": self.nature_ec,
                "ects": self.ects,
                "valide": self.valide,
                "valide_date": self.valide_date.isoformat() if self.valide_date else None,
                "enseignant_referent": self.enseignant_referent.to_dict() if self.enseignant_referent else None,
                "description": self.description,
                "objectifs": self.objectifs,
                "langues_supports": self.langues_supports,
                "langues_dispense_cours": self.langues_dispense_cours,
                "volumes": self.volumes.to_dict(),
            }
        )


@dataclass(init=False, repr=True, eq=True)
class UE(Object):
    """
    Représente une Unité d’Enseignement (UE).
    """

    ordre: int
    libelle: str
    libelle_ordre: str
    ects: int
    volumes: Volumes
    ec: List[EC]

    def __init__(self, data: dict) -> None:
        """
        Initialise une UE à partir d’un dictionnaire.

        :param data: Données de l’UE.
        :type data: dict
        """
        super().__init__(data)

        self.ordre = data.get("ordre")
        self.libelle = data.get("libelle")
        self.libelle_ordre = data.get("libelleOrdre")
        self.ects = data.get("ects")
        self.volumes = Volumes(data.get("volumes", {}))
        self.ec = [EC(e) for e in data.get("ec", [])]

    def to_dict(self) -> dict:
        """
        Convertit l’UE en dictionnaire.

        :return: Dictionnaire représentant l’UE.
        :rtype: dict
        """
        return super().to_dict(
            {
                "ordre": self.ordre,
                "libelle": self.libelle,
                "libelleOrdre": self.libelle_ordre,
                "ects": self.ects,
                "volumes": self.volumes.to_dict(),
                "ec": [e.to_dict() for e in self.ec],
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Semestre(Object):
    """
    Représente un semestre de formation.
    """

    ordre: int
    ects: int
    volumes: Volumes
    ues: List[UE]

    def __init__(self, data: dict) -> None:
        """
        Initialise un semestre à partir d’un dictionnaire.

        :param data: Données du semestre.
        :type data: dict
        """
        super().__init__(data)

        self.ordre = data.get("ordre")
        self.ects = data.get("ects")
        self.volumes = Volumes(data.get("volumes", {}))
        self.ues = [UE(ue) for ue in data.get("ues", [])]

    def to_dict(self) -> dict:
        """
        Convertit le semestre en dictionnaire.

        :return: Dictionnaire représentant le semestre.
        :rtype: dict
        """
        return super().to_dict(
            {
                "ordre": self.ordre,
                "ects": self.ects,
                "volumes": self.volumes.to_dict(),
                "ues": [ue.to_dict() for ue in self.ues],
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Maquette(Object):
    """
    Représente la maquette pédagogique complète d’un parcours.
    """

    path: str
    id: int
    formation_id: int
    formation: str
    parcours: str
    type_diplome: str
    composante: str
    ects: int
    volumes: Volumes
    semestres: List[Semestre]

    def __init__(self, data: dict) -> None:
        """
        Initialise une maquette à partir d’un dictionnaire.

        :param data: Données de la maquette.
        :type data: dict
        """
        super().__init__(data)

        self.path = data.get("path")
        self.id = data.get("id")
        self.formation_id = data.get("formationId")
        self.formation = data.get("formation")
        self.parcours = data.get("parcours")
        self.type_diplome = data.get("typeDiplome")
        self.composante = data.get("composante")
        self.ects = data.get("ects")
        self.volumes = Volumes(data.get("volumes", {}))
        self.semestres = [Semestre(s) for s in data.get("semestres", [])]

    def to_dict(self) -> dict:
        """
        Convertit la maquette en dictionnaire.

        :return: Dictionnaire représentant la maquette.
        :rtype: dict
        """
        return super().to_dict(
            {
                "path": self.path,
                "id": self.id,
                "formationId": self.formation_id,
                "formation": self.formation,
                "parcours": self.parcours,
                "typeDiplome": self.type_diplome,
                "composante": self.composante,
                "ects": self.ects,
                "volumes": self.volumes.to_dict(),
                "semestres": [s.to_dict() for s in self.semestres],
            }
        )
