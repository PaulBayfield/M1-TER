from dataclasses import dataclass
from typing import Any, List, Optional

from .object import Object


@dataclass(init=False, repr=True, eq=True)
class DomaineFormation(Object):
    """
    Représente le domaine de formation.
    """

    code_rome: List[str]

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de DomaineFormation à partir d'un dictionnaire de données.

        :param data: Dictionnaire contenant les données du domaine de formation.
        :type data: dict
        """
        super().__init__(data)

        raw = data.get("code-ROME") or []
        self.code_rome = [raw] if isinstance(raw, str) else raw

    def to_dict(self) -> dict:
        """
        Convertit l'objet DomaineFormation en un dictionnaire.

        :return: Dictionnaire représentant le domaine de formation.
        :rtype: dict
        """
        return super().to_dict(
            {
                "code-ROME": self.code_rome,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Coordonnees(Object):
    """
    Représente des coordonnées personnelles (nom, prénom, courriel).
    """

    nom: Optional[str]
    prenom: Optional[str]
    courriel: Optional[str]

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de Coordonnees à partir d'un dictionnaire de données.

        :param data: Dictionnaire contenant les coordonnées.
        :type data: dict
        """
        super().__init__(data)

        self.nom = self.clean_html(data.get("nom"))
        self.prenom = self.clean_html(data.get("prenom"))
        self.courriel = self.clean_html(data.get("courriel"))

    def to_dict(self) -> dict:
        """
        Convertit l'objet Coordonnees en un dictionnaire.

        :return: Dictionnaire représentant les coordonnées.
        :rtype: dict
        """
        return super().to_dict(
            {
                "nom": self.nom,
                "prenom": self.prenom,
                "courriel": self.courriel,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class ContactFormation(Object):
    """
    Représente le contact pour une formation.
    """

    type_contact: str
    coordonnees: Coordonnees

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de ContactFormation à partir d'un dictionnaire de données.

        :param data: Dictionnaire contenant les données de contact.
        :type data: dict
        """
        super().__init__(data)

        self.type_contact = data.get("type-contact")
        self.coordonnees = Coordonnees(data.get("coordonnees", {}))

    def to_dict(self) -> dict:
        """
        Convertit l'objet ContactFormation en un dictionnaire.

        :return: Dictionnaire représentant le contact de la formation.
        :rtype: dict
        """
        return super().to_dict(
            {
                "type-contact": self.type_contact,
                "coordonnees": self.coordonnees.to_dict(),
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Certification(Object):
    """
    Représente la certification d'une formation (code RNCP).
    """

    code_rncp: str

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de Certification à partir d'un dictionnaire de données.

        :param data: Dictionnaire contenant les données de certification.
        :type data: dict
        """
        super().__init__(data)

        self.code_rncp = data.get("code-RNCP")

    def to_dict(self) -> dict:
        """
        Convertit l'objet Certification en un dictionnaire.

        :return: Dictionnaire représentant la certification.
        :rtype: dict
        """
        return super().to_dict(
            {
                "code-RNCP": self.code_rncp,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Periode(Object):
    """
    Représente une période avec une date de début et de fin.
    """

    debut: str
    fin: str

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de Periode à partir d'un dictionnaire de données.

        :param data: Dictionnaire contenant les données de la période.
        :type data: dict
        """
        super().__init__(data)

        self.debut = data.get("debut")
        self.fin = data.get("fin")

    def to_dict(self) -> dict:
        """
        Convertit l'objet Periode en un dictionnaire.

        :return: Dictionnaire représentant la période.
        :rtype: dict
        """
        return super().to_dict(
            {
                "debut": self.debut,
                "fin": self.fin,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Adresse(Object):
    """
    Représente une adresse physique.
    """

    denomination: str
    ligne: str
    codepostal: str
    ville: str

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de Adresse à partir d'un dictionnaire de données.

        :param data: Dictionnaire contenant les données de l'adresse.
        :type data: dict
        """
        super().__init__(data)

        self.denomination = self.clean_html(data.get("denomination"))
        self.ligne = self.clean_html(data.get("ligne"))
        self.codepostal = self.clean_html(data.get("codepostal"))
        self.ville = self.clean_html(data.get("ville"))

    def to_dict(self) -> dict:
        """
        Convertit l'objet Adresse en un dictionnaire.

        :return: Dictionnaire représentant l'adresse.
        :rtype: dict
        """
        return super().to_dict(
            {
                "denomination": self.denomination,
                "ligne": self.ligne,
                "codepostal": self.codepostal,
                "ville": self.ville,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class AdresseWrapper(Object):
    """
    Wrapper pour une adresse.
    """

    adresse: Adresse

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de AdresseWrapper à partir d'un dictionnaire de données.

        :param data: Dictionnaire contenant les données.
        :type data: dict
        """
        super().__init__(data)

        self.adresse = Adresse(data.get("adresse", {}))

    def to_dict(self) -> dict:
        """
        Convertit l'objet AdresseWrapper en un dictionnaire.

        :return: Dictionnaire représentant le wrapper d'adresse.
        :rtype: dict
        """
        return super().to_dict(
            {
                "adresse": self.adresse.to_dict(),
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Session(Object):
    """
    Représente une session de formation incluant la période et l'adresse d'inscription.
    """

    periode: Periode
    adresse_inscription: AdresseWrapper

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de Session à partir d'un dictionnaire de données.

        :param data: Dictionnaire contenant les données de la session.
        :type data: dict
        """
        super().__init__(data)

        self.periode = Periode(data.get("periode", {}))
        self.adresse_inscription = AdresseWrapper(data.get("adresse-inscription", {}))

    def to_dict(self) -> dict:
        """
        Convertit l'objet Session en un dictionnaire.

        :return: Dictionnaire représentant la session.
        :rtype: dict
        """
        return super().to_dict(
            {
                "periode": self.periode.to_dict(),
                "adresse-inscription": self.adresse_inscription.to_dict(),
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Action(Object):
    """
    Représente une action de formation avec ses modalités et détails pratiques.
    """

    rythme_formation: str
    code_public_vise: str
    niveau_entree_obligatoire: str
    modalites_alternance: str
    modalites_enseignement: str
    conditions_specifiques: str
    prise_en_charge_frais_possible: str
    modalites_entrees_sorties: str
    duree_cycle: str
    session: Session
    adresse_information: AdresseWrapper
    restauration: str
    hebergement: str
    transport: str

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de Action à partir d'un dictionnaire de données.

        :param data: Dictionnaire contenant les données de l'action de formation.
        :type data: dict
        """
        super().__init__(data)

        self.rythme_formation = self.clean_html(data.get("rythme-formation"))
        self.code_public_vise = data.get("code-public-vise")
        self.niveau_entree_obligatoire = data.get("niveau-entree-obligatoire")
        self.modalites_alternance = self.clean_html(data.get("modalites-alternance"))
        self.modalites_enseignement = data.get("modalites-enseignement")
        self.conditions_specifiques = self.clean_html(data.get("conditions-specifiques"))
        self.prise_en_charge_frais_possible = data.get("prise-en-charge-frais-possible")
        self.modalites_entrees_sorties = data.get("modalites-entrees-sorties")
        self.duree_cycle = data.get("duree-cycle")
        self.session = Session(data.get("session", {}))
        self.adresse_information = AdresseWrapper(data.get("adresse-information", {}))
        self.restauration = self.clean_html(data.get("restauration"))
        self.hebergement = self.clean_html(data.get("hebergement"))
        self.transport = self.clean_html(data.get("transport"))

    def to_dict(self) -> dict:
        """
        Convertit l'objet Action en un dictionnaire.

        :return: Dictionnaire représentant l'action de formation.
        :rtype: dict
        """
        return super().to_dict(
            {
                "rythme-formation": self.rythme_formation,
                "code-public-vise": self.code_public_vise,
                "niveau-entree-obligatoire": self.niveau_entree_obligatoire,
                "modalites-alternance": self.modalites_alternance,
                "modalites-enseignement": self.modalites_enseignement,
                "conditions-specifiques": self.conditions_specifiques,
                "prise-en-charge-frais-possible": self.prise_en_charge_frais_possible,
                "modalites-entrees-sorties": self.modalites_entrees_sorties,
                "duree-cycle": self.duree_cycle,
                "session": self.session.to_dict(),
                "adresse-information": self.adresse_information.to_dict(),
                "restauration": self.restauration,
                "hebergement": self.hebergement,
                "transport": self.transport,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Siret(Object):
    """
    Représente un numéro SIRET.
    """

    siret: str

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de Siret à partir d'un dictionnaire de données.

        :param data: Dictionnaire contenant le SIRET.
        :type data: dict
        """
        super().__init__(data)

        self.siret = data.get("SIRET")

    def to_dict(self) -> dict:
        """
        Convertit l'objet Siret en un dictionnaire.

        :return: Dictionnaire représentant le SIRET.
        :rtype: dict
        """
        return super().to_dict(
            {
                "SIRET": self.siret,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class CoordonneesOrganismeDetail(Object):
    """
    Détails des coordonnées d'un organisme (adresse, téléphone, courriel, web).
    """

    adresse: Adresse
    telfixe: dict
    courriel: str
    web: dict

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de CoordonneesOrganismeDetail.

        :param data: Dictionnaire contenant les détails des coordonnées.
        :type data: dict
        """
        super().__init__(data)

        self.adresse = Adresse(data.get("adresse", {}))
        self.telfixe = data.get("telfixe", {})
        self.courriel = self.clean_html(data.get("courriel"))
        self.web = data.get("web", {})

    def to_dict(self) -> dict:
        """
        Convertit l'objet CoordonneesOrganismeDetail en un dictionnaire.

        :return: Dictionnaire représentant les détails des coordonnées.
        :rtype: dict
        """
        return super().to_dict(
            {
                "adresse": self.adresse.to_dict(),
                "telfixe": self.telfixe,
                "courriel": self.courriel,
                "web": self.web,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class CoordonneesOrganisme(Object):
    """
    Wrapper pour les coordonnées d'un organisme.
    """

    coordonnees: CoordonneesOrganismeDetail

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de CoordonneesOrganisme.

        :param data: Dictionnaire contenant les données.
        :type data: dict
        """
        super().__init__(data)

        self.coordonnees = CoordonneesOrganismeDetail(data.get("coordonnees", {}))

    def to_dict(self) -> dict:
        """
        Convertit l'objet CoordonneesOrganisme en un dictionnaire.

        :return: Dictionnaire représentant les coordonnées de l'organisme.
        :rtype: dict
        """
        return super().to_dict(
            {
                "coordonnees": self.coordonnees.to_dict(),
            }
        )


@dataclass(init=False, repr=True, eq=True)
class ContactOrganismeDetail(Object):
    """
    Détails du contact d'un organisme.
    """

    adresse: Adresse
    telfixe: dict
    courriel: str

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de ContactOrganismeDetail.

        :param data: Dictionnaire contenant les données de contact.
        :type data: dict
        """
        super().__init__(data)

        self.adresse = Adresse(data.get("adresse", {}))
        self.telfixe = data.get("telfixe", {})
        self.courriel = self.clean_html(data.get("courriel"))

    def to_dict(self) -> dict:
        """
        Convertit l'objet ContactOrganismeDetail en un dictionnaire.

        :return: Dictionnaire représentant les détails du contact.
        :rtype: dict
        """
        return super().to_dict(
            {
                "adresse": self.adresse.to_dict(),
                "telfixe": self.telfixe,
                "courriel": self.courriel,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class ContactOrganisme(Object):
    """
    Représente le contact d'un organisme.
    """

    type_contact: str
    coordonnees: ContactOrganismeDetail

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de ContactOrganisme.

        :param data: Dictionnaire contenant les données du contact.
        :type data: dict
        """
        super().__init__(data)

        self.type_contact = data.get("type-contact")
        self.coordonnees = ContactOrganismeDetail(data.get("coordonnees", {}))

    def to_dict(self) -> dict:
        """
        Convertit l'objet ContactOrganisme en un dictionnaire.

        :return: Dictionnaire représentant le contact de l'organisme.
        :rtype: dict
        """
        return super().to_dict(
            {
                "type-contact": self.type_contact,
                "coordonnees": self.coordonnees.to_dict(),
            }
        )


@dataclass(init=False, repr=True, eq=True)
class OrganismeFormationResponsable(Object):
    """
    Représente l'organisme responsable de la formation.
    """

    numero_activite: str
    siret: Siret
    nom_organisme: str
    raison_sociale: str
    coordonnees_organisme: CoordonneesOrganisme
    contact_organisme: ContactOrganisme

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de OrganismeFormationResponsable.

        :param data: Dictionnaire contenant les données de l'organisme.
        :type data: dict
        """
        super().__init__(data)

        self.numero_activite = data.get("numero-activite")
        self.siret = Siret(data.get("SIRET-organisme-formation", {}))
        self.nom_organisme = self.clean_html(data.get("nom-organisme"))
        self.raison_sociale = self.clean_html(data.get("raison-sociale"))
        self.coordonnees_organisme = CoordonneesOrganisme(data.get("coordonnees-organisme", {}))

        if isinstance(data.get("contact-organisme"), list):
            self.contact_organisme = [ContactOrganisme(item) for item in data.get("contact-organisme", [])]
        elif isinstance(data.get("contact-organisme"), dict):
            self.contact_organisme = [ContactOrganisme(data.get("contact-organisme", {}))]
        else:
            self.contact_organisme = []

    def to_dict(self) -> dict:
        """
        Convertit l'objet OrganismeFormationResponsable en un dictionnaire.

        :return: Dictionnaire représentant l'organisme responsable.
        :rtype: dict
        """
        return super().to_dict(
            {
                "numero-activite": self.numero_activite,
                "SIRET-organisme-formation": self.siret.to_dict(),
                "nom-organisme": self.nom_organisme,
                "raison-sociale": self.raison_sociale,
                "coordonnees-organisme": self.coordonnees_organisme.to_dict(),
                "contact-organisme": [contact.to_dict() for contact in self.contact_organisme],
            }
        )


@dataclass(init=False, repr=True, eq=True)
class SousModule(Object):
    """
    Représente un sous-module de la formation.
    """

    reference_module: str
    type_module: str

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de SousModule.

        :param data: Dictionnaire contenant les données du sous-module.
        :type data: dict
        """
        super().__init__(data)

        self.reference_module = self.clean_html(data.get("reference-module"))
        self.type_module = data.get("type-module")

    def to_dict(self) -> dict:
        """
        Convertit l'objet SousModule en un dictionnaire.

        :return: Dictionnaire représentant le sous-module.
        :rtype: dict
        """
        return super().to_dict(
            {
                "reference-module": self.reference_module,
                "type-module": self.type_module,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class SousModules(Object):
    """
    Wrapper pour un sous-module.
    """

    sous_module: SousModule

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de SousModules.

        :param data: Dictionnaire contenant les données.
        :type data: dict
        """
        super().__init__(data)

        self.sous_module = SousModule(data.get("sous-module", {}))

    def to_dict(self) -> dict:
        """
        Convertit l'objet SousModules en un dictionnaire.

        :return: Dictionnaire représentant les sous-modules.
        :rtype: dict
        """
        return super().to_dict(
            {
                "sous-module": self.sous_module.to_dict(),
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Extra(Object):
    """
    Informations supplémentaires sur la formation.
    """

    description_haut: str
    description_bas: str
    competences_acquises: str

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de Extra.

        :param data: Dictionnaire contenant les informations supplémentaires.
        :type data: dict
        """
        super().__init__(data)

        self.description_haut = self.clean_html(data.get("description-haut"))
        self.description_bas = self.clean_html(data.get("description-bas"))
        self.competences_acquises = self.clean_html(data.get("competences-acquises"))

    def to_dict(self) -> dict:
        """
        Convertit l'objet Extra en un dictionnaire.

        :return: Dictionnaire représentant les informations supplémentaires.
        :rtype: dict
        """
        return super().to_dict(
            {
                "description-haut": self.description_haut,
                "description-bas": self.description_bas,
                "competences-acquises": self.competences_acquises,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Extras(Object):
    """
    Wrapper pour les informations supplémentaires.
    """

    extra: Extra

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de Extras.

        :param data: Dictionnaire contenant les données.
        :type data: dict
        """
        super().__init__(data)

        self.extra = Extra(data.get("extra", {}))

    def to_dict(self) -> dict:
        """
        Convertit l'objet Extras en un dictionnaire.

        :return: Dictionnaire représentant les extras.
        :rtype: dict
        """
        return super().to_dict(
            {
                "extra": self.extra.to_dict(),
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Formation(Object):
    """
    Représente la formation complète avec tous ses détails.
    """

    domaine_formation: DomaineFormation
    intitule_formation: str
    objectif_formation: str
    resultats_attendus: str
    contenu_formation: str
    certifiante: str
    contact_formation: list[ContactFormation]
    parcours_de_formation: str
    code_niveau_entree: str
    objectif_general_formation: str
    certification: Certification
    code_niveau_sortie: str
    action: Action
    organisme_formation_responsable: OrganismeFormationResponsable
    sous_modules: SousModules
    extras: Extras
    organisation_pedagogique: str
    poursuite_etudes: str
    informations_pratiques: str
    admission: str
    formation_continue_et_apprentissage: Any
    description_mention: str

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de Formation à partir d'un dictionnaire de données.

        :param data: Dictionnaire contenant les données de la formation.
        :type data: dict
        """
        super().__init__(data)

        self.domaine_formation = DomaineFormation(data.get("domaine-formation", {}))
        self.intitule_formation = self.clean_html(data.get("intitule-formation"))
        self.objectif_formation = self.clean_html(data.get("objectif-formation"))
        self.resultats_attendus = self.clean_html(data.get("resultats-attendus"))
        self.contenu_formation = self.clean_html(data.get("contenu-formation"))
        self.certifiante = data.get("certifiante")

        if isinstance(data.get("contact-formation"), list):
            self.contact_formation = [ContactFormation(item) for item in data.get("contact-formation", [])]
        elif isinstance(data.get("contact-formation"), dict):
            self.contact_formation = [ContactFormation(data.get("contact-formation", {}))]
        else:
            self.contact_formation = []

        self.parcours_de_formation = data.get("parcours-de-formation")
        self.code_niveau_entree = data.get("code-niveau-entree")
        self.objectif_general_formation = data.get("objectif-general-formation")
        self.certification = Certification(data.get("certification", {}))
        self.code_niveau_sortie = data.get("code-niveau-sortie")
        self.action = Action(data.get("action", {}))
        self.organisme_formation_responsable = OrganismeFormationResponsable(
            data.get("organisme-formation-responsable", {})
        )
        self.sous_modules = SousModules(data.get("sous-modules", {}))
        self.extras = Extras(data.get("extras", {}))
        self.organisation_pedagogique = self.clean_html(data.get("organisation-pedagogique"))
        self.poursuite_etudes = self.clean_html(data.get("poursuite-etudes"))
        self.informations_pratiques = self.clean_html(data.get("informations-pratiques"))
        self.admission = self.clean_html(data.get("admission"))
        self.formation_continue_et_apprentissage = self.clean_html(data.get("formation-continue-et-apprentissage"))
        self.description_mention = self.clean_html(data.get("description-mention"))

    def to_dict(self) -> dict:
        """
        Convertit l'objet Formation en un dictionnaire.

        :return: Dictionnaire représentant la formation.
        :rtype: dict
        """
        return super().to_dict(
            {
                "domaine-formation": self.domaine_formation.to_dict(),
                "intitule-formation": self.intitule_formation,
                "objectif-formation": self.objectif_formation,
                "resultats-attendus": self.resultats_attendus,
                "contenu-formation": self.contenu_formation,
                "certifiante": self.certifiante,
                "contact-formation": self.contact_formation.to_dict(),
                "parcours-de-formation": self.parcours_de_formation,
                "code-niveau-entree": self.code_niveau_entree,
                "objectif-general-formation": self.objectif_general_formation,
                "certification": self.certification.to_dict(),
                "code-niveau-sortie": self.code_niveau_sortie,
                "action": self.action.to_dict(),
                "organisme-formation-responsable": self.organisme_formation_responsable.to_dict(),
                "sous-modules": self.sous_modules.to_dict(),
                "extras": self.extras.to_dict(),
                "organisation-pedagogique": self.organisation_pedagogique,
                "poursuite-etudes": self.poursuite_etudes,
                "informations-pratiques": self.informations_pratiques,
                "admission": self.admission,
                "formation-continue-et-apprentissage": self.formation_continue_et_apprentissage,
                "description-mention": self.description_mention,
            }
        )


@dataclass(init=False, repr=True, eq=True)
class Offres(Object):
    """
    Représente la structure racine 'offres' contenant la formation.
    """

    formation: Formation

    def __init__(self, data: dict) -> None:
        """
        Initialise une instance de Offres à partir d'un dictionnaire de données.

        :param data: Dictionnaire contenant les données des offres.
        :type data: dict
        """
        super().__init__(data)

        self.formation = Formation(data.get("formation", {}))

    def to_dict(self) -> dict:
        """
        Convertit l'objet Offres en un dictionnaire.

        :return: Dictionnaire représentant les offres.
        :rtype: dict
        """
        return super().to_dict(
            {
                "formation": self.formation.to_dict(),
            }
        )
