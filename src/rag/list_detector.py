import re

from typing import Optional

LIST_TRIGGERS = [
    "liste",
    "toutes les",
    "tous les",
    "quelles sont",
    "quels sont",
    "énumère",
    "énumère-moi",
    "est-ce qu'il y a",
    "y a-t-il",
    "il y a t-il",
    "j'aimerais avoir tous",
    "j'aimerais avoir toutes",
    "j'aimerais voir tous",
    "j'aimerais voir toutes",
    "où",
]

FORMATION_WORDS = ["formation", "formations", "diplôme", "diplomes", "master", "licence"]
PARCOURS_WORDS = ["parcours", "spécialité", "specialite", "option"]
MAQUETTE_WORDS = ["cours", "matière", "matières", "programme", "semestre", "ue", "maquette"]

STOP_WORDS = {
    "toutes",
    "tous",
    "les",
    "la",
    "le",
    "des",
    "du",
    "de",
    "formation",
    "formations",
    "parcours",
    "options",
    "proposées",
    "proposees",
    "disponibles",
    "disponible",
    "à",
    "a",
    "au",
    "aux",
    "urca",
    "université",
    "universite",
    "rapport",
    "avec",
}

LEADING_PHRASES = [
    "en rapport avec",
    "liées à",
    "liée à",
    "lié à",
    "sur",
    "dans",
    "avec",
]

KEYWORD_PATTERNS = [
    r"(?:en|dans|sur|avec|liée?s?\s+à|au|proposées?\s+au|de\s+type)\s+(.+)",
    r"(?:où|ou)\s+il\s+y\s+a\s+(.+)",
    r"(?:est-ce qu'il y a|y a-t-il|il y a t-il)\s+(.+)",
]

# Mots-types de formation à détecter en fallback quand aucun pattern ne correspond
_FORMATION_TYPE_RE = re.compile(
    r"\b(but|bachelor|masters?|licences?|doctorats?|bts)\b",
    re.IGNORECASE,
)

DOMAIN_SYNONYMS = {
    "ia": "intelligence artificielle",
    "ai": "intelligence artificielle",
    "info": "informatique",
    "informatique": "informatique",
    "physique chimie": "physique chimie",
    "cyber": "cybersécurité",
    "cybersecurite": "cybersécurité",
    "data": "science des données",
    "datas": "science des données",
    # Types de formation → terme présent dans le contenu DB
    "but": "bachelor",        # stocké "Bachelor Universitaire de Technologie - ..."
    "bachelor": "bachelor",
    "masters": "master",
    "licences": "licence",
    "doctorats": "doctorat",
}


def normalize(text: str) -> str:
    """
    Normalise le texte pour le traitement.

    :param text: texte à normaliser
    :type text: str
    :return: texte normalisé
    :rtype: str
    """
    text = text.lower()
    text = re.sub(r"[?!.]", "", text)
    return text.strip()


def detect_doc_type(query: str) -> str:
    """
    Détecte le type de document demandé (formation, parcours ou maquette).

    :param query: requête utilisateur normalisée
    :type query: str
    :return: type de document détecté
    :rtype: str
    """
    if any(re.search(rf"\b{re.escape(w)}\b", query) for w in MAQUETTE_WORDS):
        return "maquette"
    if any(re.search(rf"\b{re.escape(w)}\b", query) for w in PARCOURS_WORDS):
        return "parcours"
    return "formation"


def normalize_domain(keyword: str) -> str:
    """
    Applique les synonymes connus sur le mot-clé extrait.
    """
    keyword = keyword.strip()
    return DOMAIN_SYNONYMS.get(keyword, keyword)


def extract_keyword(query: str) -> Optional[str]:
    """
    Extrait un mot-clé lié au domaine/métier de la demande de liste.

    Retourne None si aucun mot-clé n'a pu être extrait.

    :param query: requête utilisateur normalisée
    :type query: str
    :return: mot-clé extrait ou None
    :rtype: Optional[str]
    """
    for pattern in KEYWORD_PATTERNS:
        match = re.search(pattern, query)
        if not match:
            continue

        candidate = match.group(1).strip()

        for phrase in LEADING_PHRASES:
            if candidate.startswith(phrase):
                candidate = candidate[len(phrase) :].strip()

        # Strip composante filter clauses already handled by extract_composante_filters
        candidate = re.sub(r"\s+hors\s+.*$", "", candidate, flags=re.IGNORECASE)
        candidate = re.sub(r"\s*\([^)]*\)\s*", " ", candidate).strip()

        candidate = re.sub(
            r"(à l[‘’]urca|à l[‘’]université.*|à reims.*)$",
            "",
            candidate,
        )

        words = [w for w in candidate.split() if w not in STOP_WORDS]

        keyword = " ".join(words).strip()
        if not keyword:
            return None

        # Phrases of 3+ words are descriptive sentences, not domain keywords.
        # Composante filters already narrow the scope — return None to avoid
        # a regex that will never match.
        if len(words) > 2:
            return None

        return normalize_domain(keyword)

    # Fallback : aucun pattern structurel trouvé, chercher un mot-type de formation
    # Ex: "la liste des BUT", "toutes les licences", "formations au master"
    m = _FORMATION_TYPE_RE.search(query)
    if m:
        return normalize_domain(m.group(1).lower())

    return None


def detect_list_request(query: str) -> Optional[dict]:
    """
    Détecte une demande de liste de formations ou parcours.

    :param query: requête utilisateur
    :type query: str
    :return: dictionnaire avec type et mot-clé, ou None si pas une demande de liste
    :rtype: Optional[dict]
    """
    query = normalize(query)

    if not any(trigger in query for trigger in LIST_TRIGGERS):
        return None

    doc_type = detect_doc_type(query)
    keyword = extract_keyword(query)

    return {
        "type": doc_type,
        "keyword": keyword,
    }
