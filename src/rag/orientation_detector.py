_LYCEEN_KEYWORDS = [
    "lycéen",
    "lycéenne",
    "lycée",
    "terminale",
    "en terminale",
    "je suis au lycée",
    "je passe mon bac",
]


def is_lyceen_profile(query: str, conversation_history: list[dict] = None) -> bool:
    """Détecte si l'utilisateur est lycéen (niveau pré-bac ou bac en cours).

    Vérifie la requête courante et l'historique de conversation pour maintenir
    le contexte lycéen sur plusieurs échanges.
    """
    query_lower = query.lower()
    if any(kw in query_lower for kw in _LYCEEN_KEYWORDS):
        return True
    if conversation_history:
        for msg in conversation_history:
            content = msg.get("content", "").lower()
            if any(kw in content for kw in _LYCEEN_KEYWORDS):
                return True
    return False
