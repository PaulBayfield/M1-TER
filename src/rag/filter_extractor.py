import re

from typing import Optional

# Known URCA composantes: canonical key → list of user-facing aliases.
# aliases[0] MUST be a substring present in the actual stored DB value (used as the ILIKE pattern).
# Actual DB values (from metadata->'composante'):
#   "Campus des Comtes de Champagne"
#   "École d'Ingénieurs en Sciences Industrielles et Numérique - site de Charleville"
#   "École d'Ingénieurs en Sciences Industrielles et Numérique - site de Reims"
#   "École Supérieure d'Ingénieurs de Reims"
#   "Institut Georges Chappaz de la vigne et du vin en Champagne"
#   "Institut National Supérieur du Professorat et de l'Education - Site de Châlons"
#   "Institut National Supérieur du Professorat et de l'Education - Site de Charleville"
#   "Institut National Supérieur du Professorat et de l'Education - Site de Chaumont"
#   "IUT de Troyes" / "IUT Reims - Châlons - Charleville"
#   "UFR Droit et Science Politique"
#   "UFR Lettres et Sciences Humaines"
#   "UFR Médecine et Maïeutique"
#   "UFR Odontologie"
#   "UFR Pharmacie"
#   "UFR Sciences Economiques, Sociales et de Gestion"
#   "UFR Sciences et Techniques des Activités Physiques et Sportives"
#   "UFR Sciences Exactes et Naturelles"
_COMPOSANTE_ALIASES: dict[str, list[str]] = {
    # Institut National Supérieur du Professorat et de l'Education (3 sites)
    "INSPE": ["professorat", "inspe", "institut national supérieur du professorat", "institut national superieur du professorat"],
    # UFR Lettres et Sciences Humaines
    "LSH": [
        "lettres et sciences humaines", "lsh", "lettres sciences humaines", "sciences humaines",
        "langues, cultures et communication", "langues cultures et communication",
        "sciences de l'homme et de la société",
    ],
    # UFR Sciences Exactes et Naturelles
    "SEN": ["sciences exactes et naturelles", "sen", "sciences exactes naturelles", "sciences et technologie"],
    # IUT de Troyes + IUT Reims-Châlons-Charleville
    "IUT": ["iut", "institut universitaire de technologie"],
    # UFR Sciences et Techniques des Activités Physiques et Sportives
    "STAPS": ["physiques et sportives", "staps", "sciences et techniques des activités physiques", "sciences et techniques des activites physiques"],
    # UFR Droit et Science Politique
    "DROIT": ["droit et science politique", "droit", "sciences politiques", "droit science politique"],
    # UFR Médecine et Maïeutique
    "MEDECINE": ["médecine", "medecine", "médecine et maïeutique", "medecine et maieutique"],
    # UFR Odontologie
    "ODONTOLOGIE": ["odontologie"],
    # UFR Pharmacie
    "PHARMACIE": ["pharmacie"],
    # UFR Sciences Economiques, Sociales et de Gestion (pas d'accent sur le E dans la DB)
    "SES": ["sciences economiques", "ses", "sesg", "sciences économiques", "iae", "économiques, sociales", "sciences, techniques et gestion", "stgr"],
    # École d'Ingénieurs en Sciences Industrielles et Numérique (Reims + Charleville)
    "ESIIN": ["sciences industrielles", "esiin", "ingénieurs en sciences industrielles", "ingenieurs en sciences industrielles"],
    # École Supérieure d'Ingénieurs de Reims
    "ESIR": ["ingénieurs de reims", "esir", "école supérieure d'ingénieurs", "ecole superieure d'ingenieurs"],
    # Institut Georges Chappaz de la vigne et du vin en Champagne
    "CHAPPAZ": ["chappaz", "vigne et du vin", "vigne", "georges chappaz"],
    # Campus des Comtes de Champagne
    "CAMPUS": ["comtes de champagne", "campus"],
}

_COMPOSANTE_URL : dict[str, str] = {
    "INSPE": "https://www.univ-reims.fr/inspe/",
    "LSH": "https://www.univ-reims.fr/ufrlsh",
    "SEN": "https://www.univ-reims.fr/ufrsciences/",
    "IUT": "https://www.iut-rcc.fr/",
    "STAPS": "https://www.univ-reims.fr/ufrstaps",
    "DROIT": "https://www.univ-reims.fr/ufrdroit/",
    "MEDECINE": "https://www.univ-reims.fr/ufrmedecine",
    "ODONTOLOGIE": "https://www.univ-reims.fr/ufrodontologie",
    "PHARMACIE": "https://www.univ-reims.fr/ufrpharmacie",
    "SES": "https://www.univ-reims.fr/ufrsesg",
    "ESIIN": "https://www.univ-reims.fr/eisine/",
    "ESIR": "https://www.univ-reims.fr/esireims",
    "CHAPPAZ": "https://www.univ-reims.fr/igc",
    "CAMPUS": "https://www.univ-reims.fr/ccc",
}


# Regex for explicit exclusions: "hors INSPE", "hors formation(s) INSPE", "sauf INSPE"
_EXCLUSION_RE = re.compile(
    r"\b(?:hors|sauf|sans|hormis)\s+(?:formation[s]?\s+)?([A-Za-zÀ-ÖØ-öø-ÿ]+)",
    re.IGNORECASE,
)

# Regex for parenthetical lists: "(LSH, SEN, STAPS)"
_PARENS_RE = re.compile(r"\(([^)]+)\)")


def extract_composante_filters(query: str) -> dict[str, list[str]]:
    """
    Parses composante inclusion/exclusion filters from a natural-language query.

    Detects:
    - Exclusions: "hors INSPE", "hors formation INSPE", "sauf INSPE"
    - Inclusions: "(LSH, SEN, STAPS)" — parenthetical lists of composante names

    Returns a dict with ILIKE patterns suitable for PostgreSQL:
      {"include": ["%lsh%", "%staps%", ...], "exclude": ["%inspe%", ...]}
    """
    exclude_patterns: list[str] = []
    include_patterns: list[str] = []

    for m in _EXCLUSION_RE.finditer(query):
        pattern = _resolve_ilike(m.group(1))
        if pattern:
            exclude_patterns.append(pattern)

    for m in _PARENS_RE.finditer(query):
        for part in m.group(1).split(","):
            pattern = _resolve_ilike(part.strip())
            if pattern:
                include_patterns.append(pattern)

    return {
        "include": list(dict.fromkeys(include_patterns)),
        "exclude": list(dict.fromkeys(exclude_patterns)),
    }


def _resolve_ilike(keyword: str) -> Optional[str]:
    """
    Maps a composante name or abbreviation to a PostgreSQL ILIKE pattern.
    Returns None if the keyword is not recognised as a composante.
    """
    keyword_lower = keyword.lower().strip()
    for canonical, aliases in _COMPOSANTE_ALIASES.items():
        if keyword_lower == canonical.lower() or keyword_lower in aliases:
            return f"%{aliases[0]}%"
    # Accept short all-caps tokens (e.g. "IUT", "LSH") even if not in the dict
    if len(keyword) >= 2 and keyword.upper() == keyword:
        return f"%{keyword_lower}%"
    return None


def has_composante_filters(query: str) -> bool:
    """Quick check: does the query contain any composante filter language?"""
    filters = extract_composante_filters(query)
    return bool(filters["include"] or filters["exclude"])


# Règles pour détecter les noms de composantes dans le texte du LLM (ordre : plus spécifique en premier)
# Chaque tuple : (pattern regex, clé canonique)
_LINK_RULES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"Institut\s+National\s+Sup[eé]rieur\s+du\s+Professorat[^.(\n]*", re.IGNORECASE), "INSPE"),
    (re.compile(r"\bINSPE\b", re.IGNORECASE), "INSPE"),
    (re.compile(r"UFR\s+(?:Lettres\s+et\s+)?Sciences\s+Humaines", re.IGNORECASE), "LSH"),
    (re.compile(r"UFR\s+Arts\b", re.IGNORECASE), "LSH"),
    (re.compile(r"UFR\s+Langues,?\s+Cultures?\s+et\s+Communication", re.IGNORECASE), "LSH"),
    (re.compile(r"UFR\s+Sciences\s+de\s+l['']Homme\s+et\s+de\s+la\s+Soci[eé]t[eé]", re.IGNORECASE), "LSH"),
    (re.compile(r"\bLSH\b"), "LSH"),
    (re.compile(r"UFR\s+Sciences\s+Exactes(?:\s+et\s+Naturelles)?", re.IGNORECASE), "SEN"),
    (re.compile(r"UFR\s+Sciences\s+et\s+Technologie", re.IGNORECASE), "SEN"),
    (re.compile(r"\bSEN\b"), "SEN"),
    (re.compile(r"IUT\s+(?:de\s+Troyes|Reims\s*[-–]\s*Ch[aâ]lons[^.,\n\]]*)", re.IGNORECASE), "IUT"),
    (re.compile(r"\bIUT\b"), "IUT"),
    (re.compile(
        r"UFR\s+Sciences?\s+et\s+Techniques\s+des\s+Activit[eé]s\s+Physiques(?:\s+et\s+Sportives)?",
        re.IGNORECASE,
    ), "STAPS"),
    (re.compile(r"\bSTAPS\b"), "STAPS"),
    (re.compile(r"UFR\s+Droit\s+et\s+Science\s+Politique", re.IGNORECASE), "DROIT"),
    (re.compile(r"UFR\s+M[eé]decine(?:\s+et\s+Ma[iï]eutique)?", re.IGNORECASE), "MEDECINE"),
    (re.compile(r"UFR\s+Odontologie", re.IGNORECASE), "ODONTOLOGIE"),
    (re.compile(r"UFR\s+Pharmacie", re.IGNORECASE), "PHARMACIE"),
    (re.compile(r"UFR\s+Sciences?\s+[ÉE]conomiques[^.(\n]*", re.IGNORECASE), "SES"),
    (re.compile(r"UFR\s+Sciences,?\s+Techniques\s+et\s+Gestion[^.(\n]*", re.IGNORECASE), "SES"),
    (re.compile(r"\b(?:SESG?|IAE|STGR)\b"), "SES"),
    (re.compile(r"[ÉE]cole\s+d['']Ing[eé]nieurs?\s+en\s+Sciences\s+Industrielles[^.(\n]*", re.IGNORECASE), "ESIIN"),
    (re.compile(r"\bESIIN\b"), "ESIIN"),
    (re.compile(r"[ÉE]cole\s+Sup[eé]rieure\s+d['']Ing[eé]nieurs?\s+de\s+Reims", re.IGNORECASE), "ESIR"),
    (re.compile(r"\bESIR\b"), "ESIR"),
    (re.compile(r"(?:Institut\s+)?Georges\s+Chappaz[^.(\n]*", re.IGNORECASE), "CHAPPAZ"),
    (re.compile(r"Campus\s+des\s+Comtes\s+de\s+Champagne", re.IGNORECASE), "CAMPUS"),
]


_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")


def _linked_spans(text: str) -> list[tuple[int, int]]:
    """Retourne les intervalles (start, end) du texte déjà dans un lien markdown."""
    return [(m.start(1), m.end(1)) for m in _MD_LINK_RE.finditer(text)]


def inject_composante_links(text: str) -> str:
    """Ajoute des liens markdown vers les pages des composantes URCA dans un texte LLM.

    Toutes les occurrences (y compris les répétitions) de chaque composante sont liées.
    Les spans déjà à l'intérieur d'un lien ``[...](...)`` sont ignorés.

    Stratégie en deux passes :
    1. Collecte toutes les positions candidates (toutes les occurrences, tous les patterns).
    2. Applique les remplacements de droite à gauche pour préserver les positions.

    :param text: Texte généré par le LLM.
    :type text: str
    :return: Texte avec liens markdown injectés.
    :rtype: str
    """
    # Positions déjà dans un lien markdown
    existing = _linked_spans(text)

    # Collecte : (start, end, texte_remplacement)
    candidates: list[tuple[int, int, str]] = []
    scheduled: set[int] = set()

    for pattern, canonical in _LINK_RULES:
        url = _COMPOSANTE_URL.get(canonical)
        if not url:
            continue

        for match in pattern.finditer(text):
            ms, me = match.start(), match.end()

            # Déjà dans un lien existant
            if any(ms >= ls and me <= le for ls, le in existing):
                continue

            # Déjà planifié par un pattern précédent (même position)
            if ms in scheduled:
                continue

            candidates.append((ms, me, f"[{match.group(0).rstrip()}]({url})"))
            scheduled.add(ms)

    # Application de droite à gauche pour ne pas décaler les positions
    for ms, me, link in sorted(candidates, key=lambda x: x[0], reverse=True):
        text = text[:ms] + link + text[me:]

    return text
