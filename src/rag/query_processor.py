import re

# Verbes qui introduisent une recherche par compétence/savoir-faire
_SKILL_VERBS = re.compile(
    r"\b(travailler|développer|acquérir|maîtriser|apprendre|pratiquer|"
    r"renforcer|améliorer|approfondir|étudier|me former|me spécialiser)\b",
    re.IGNORECASE,
)

# Patterns "je cherche une formation (pour|où je peux|qui m'apprendra…)"
_FORMATION_SKILL_PATTERN = re.compile(
    r"(formation|cursus|diplôme).{0,40}(pour|où|qui|afin|permettant).{0,10}"
    r"(travailler|développer|acquérir|maîtriser|apprendre|pratiquer|renforcer|améliorer)",
    re.IGNORECASE,
)


def _is_skill_search(query: str) -> bool:
    """Détecte si la requête est une recherche de formation par compétence/savoir-faire."""
    q = query.lower()
    # Pattern direct : formation … pour/où … [verbe d'acquisition]
    if _FORMATION_SKILL_PATTERN.search(query):
        return True
    # "je veux [verbe] [compétence]" sans mention de formation mais dans contexte d'orientation
    if _SKILL_VERBS.search(query) and any(k in q for k in ["formation", "études", "apprendre", "compétence"]):
        return True
    return False


# Short confirmation tokens: when the user answers "oui/ok/etc." to a bot question,
# the actual search intent is the PREVIOUS user query, not the word "oui".
_CONFIRMATION_TOKENS = {
    "oui", "non", "ok", "d'accord", "dacord", "allez-y", "allez y",
    "bien sûr", "bien sur", "montrez-moi", "montrez moi", "montre moi",
    "oui merci", "oui s'il vous plaît", "oui svp", "s'il vous plaît",
    "go", "allons-y", "allons y", "continuez", "en savoir plus",
    "plus d'infos", "plus d'informations",
}


def _is_confirmation(query: str) -> bool:
    """Returns True if the query is a short confirmation that carries no search intent on its own."""
    return query.strip().lower().rstrip(".!?") in _CONFIRMATION_TOKENS or len(query.split()) <= 2


def enhance_query(query: str, conversation_history: list[dict] = None) -> str:
    """
    Améliore la requête utilisateur pour la recherche sémantique.

    - Extrait les IDs mentionnés dans la requête actuelle et l'historique
    - Détecte les mentions de formations et ajoute des termes pour trouver les parcours associés
    - Reformule pour améliorer la correspondance sémantique
    - Pour les réponses courtes de confirmation (« oui », « ok »…), hérite du contexte
      de la dernière question utilisateur

    :param query: La requête originale de l'utilisateur
    :param conversation_history: Historique des messages précédents [{"role": "user/assistant", "content": "..."}]
    :return: La requête améliorée
    """
    # For very short confirmations, re-use the last substantive user query as context
    if _is_confirmation(query) and conversation_history:
        last_user_queries = [
            m["content"] for m in reversed(conversation_history)
            if m.get("role") == "user" and not _is_confirmation(m.get("content", ""))
        ]
        if last_user_queries:
            query = f"{query} {last_user_queries[0]}"

    replacements = {
        r"\bbut\b": "bachelor universitaire de technologie",
        r"\bdut\b": "bachelor universitaire de technologie",
        r"\blp\b": "licence professionnelle",
        r"\blicence pro\b": "licence professionnelle",
        r"\bmaster mn\b": "master métiers de l'enseignement",
        r"\bmeef\b": "métiers de l'enseignement de l'éducation et de la formation",
    }

    expanded_query = query
    for pattern, replacement in replacements.items():
        expanded_query = re.sub(pattern, replacement, expanded_query, flags=re.IGNORECASE)

    # Utiliser la version étendue pour la suite
    query = expanded_query

    # Chercher des patterns d'ID (ex: "ID: 738", "ID 738", "(ID: 738)")
    id_pattern = r"\b(?:ID\s*:?\s*|id\s*:?\s*)(\d+)\b"

    # Extraire l'ID de la requête actuelle
    match = re.search(id_pattern, query, re.IGNORECASE)
    extracted_ids = []

    if match:
        extracted_ids.append(match.group(1))

    # Extraire les IDs de l'historique récent (derniers 3 messages)
    if conversation_history:
        recent_messages = conversation_history[-3:] if len(conversation_history) > 3 else conversation_history
        for msg in recent_messages:
            content = msg.get("content", "")
            matches = re.findall(id_pattern, content, re.IGNORECASE)
            extracted_ids.extend(matches)

    # Dédupliquer les IDs
    extracted_ids = list(set(extracted_ids))

    # Détecter si on parle de formations (pour trouver les parcours associés)
    formation_keywords = ["formation", "master", "licence", "diplôme"]
    mentions_formation = any(keyword in query.lower() for keyword in formation_keywords)

    # Détecter si on demande des détails/présentation
    detail_keywords = ["présente", "détails", "détail", "décrit", "description", "objectif", "contenu", "compétences"]
    asks_for_details = any(keyword in query.lower() for keyword in detail_keywords)

    # Détecter si on demande le programme pédagogique (cours, semestres, UE…)
    _prog_kw = ["programme", "cours", "matière", "matières", "semestre", "enseignement", "maquette"]
    _prog_token_kw = ["ue"]  # word-boundary only to avoid matching "Quelles", "suite"…
    q_lower_eq = query.lower()
    asks_for_programme = any(k in q_lower_eq for k in _prog_kw) or any(
        re.search(rf"\b{re.escape(k)}\b", q_lower_eq) for k in _prog_token_kw
    )

    if extracted_ids:
        # Ajouter des termes de recherche pour améliorer la correspondance
        ids_str = " ".join(extracted_ids)

        # Si on demande le programme pédagogique
        if asks_for_programme:
            enhanced = f"{query} programme cours semestre ue matières maquette {ids_str}"
        # Si on demande des détails, ajouter des mots-clés pour trouver les offres_detail
        elif asks_for_details:
            enhanced = f"{query} objectif contenu compétences résultats formation parcours {ids_str}"
        # Si on parle de formation, ajouter aussi des termes pour trouver les parcours
        elif mentions_formation:
            enhanced = f"{query} formation parcours {ids_str}"
        else:
            enhanced = f"{query} formation parcours {ids_str}"

        return enhanced

    # Même sans ID, enrichir selon le type de question
    if asks_for_programme:
        return f"{query} programme cours semestre ue matières maquette"
    if asks_for_details or _is_skill_search(query):
        return f"{query} objectif contenu compétences acquises résultats attendus débouchés admission organisation pédagogique parcours"

    if any(k in query.lower() for k in ["alternance", "apprentissage", "stage"]):
        return f"{query} alternance apprentissage modalités enseignement rythme formation continue"

    return query


def extract_query_intent(query: str, conversation_history: list[dict] = None) -> dict:
    """
    Extracts structured intent from the query: IDs referenced and document type hints.

    :return: {"ids": list[str], "doc_type_hints": list[str]}
    """
    id_pattern = r"\b(?:ID\s*:?\s*|id\s*:?\s*)(\d+)\b"

    ids = []
    match = re.search(id_pattern, query, re.IGNORECASE)
    if match:
        ids.append(match.group(1))

    if conversation_history:
        for msg in (conversation_history[-3:] if len(conversation_history) > 3 else conversation_history):
            ids.extend(re.findall(id_pattern, msg.get("content", ""), re.IGNORECASE))

    ids = list(set(ids))

    doc_type_hints = []
    programme_keywords = ["programme", "cours", "matière", "matières", "semestre", "enseignement", "maquette"]
    programme_token_keywords = ["ue"]  # must match as standalone word only
    q_lower = query.lower()
    if any(k in q_lower for k in programme_keywords) or any(
        re.search(rf"\b{re.escape(k)}\b", q_lower) for k in programme_token_keywords
    ):
        doc_type_hints.extend(["maquette", "maquette_ue"])

    detail_keywords = [
        "présente", "détails", "détail", "décrit", "description",
        "objectif", "contenu", "compétences", "débouchés",
        "plus de détails", "plus d'informations", "en savoir plus",
        "approfond", "programme", "maquette", "cours", "ue ",
        "alternance", "apprentissage", "stage", "modalités",
    ]
    if any(k in query.lower() for k in detail_keywords) or _is_skill_search(query):
        doc_type_hints.extend(["offres_detail", "parcours", "maquette", "maquette_ue"])

    return {"ids": ids, "doc_type_hints": list(set(doc_type_hints))}
