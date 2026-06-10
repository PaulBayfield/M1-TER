from ..utils import clean_html as _clean_html


class Object:
    """
    Classe de base pour tous les objets.
    """

    __data: dict

    def __init__(self, data: dict) -> None:
        """
        Initialise l’objet à partir d’un dictionnaire.

        :param data: Données de l’objet.
        :type data: dict
        """
        self.__data = data

    @staticmethod
    def clean_html(text: str | None) -> str | None:
        """
        Nettoie le contenu HTML d’un champ texte.

        Supprime les balises, convertit les éléments structurels
        (titres, listes, gras…) en Markdown simplifié et retire les
        espaces superflus.

        :param text: Texte brut ou HTML à nettoyer.
        :type text: str | None
        :return: Texte nettoyé, ou None si l’entrée est None.
        :rtype: str | None
        """
        return _clean_html(text)

    def to_dict(self, data: dict) -> dict:
        """
        Convertit l’objet en dictionnaire.

        :param data: Données de l’objet.
        :type data: dict
        :return: Dictionnaire représentant l’objet.
        :rtype: dict
        """
        return data
