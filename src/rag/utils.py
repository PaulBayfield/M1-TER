import re

from typing import Dict, List

_DOC_TYPE_LABELS = {
    "formation": "Formation",
    "parcours": "Parcours",
    "offres_detail": "Détail offre",
    "maquette": "Programme (semestre)",
    "maquette_ue": "Programme (UE)",
}


def format_documents_for_context(documents: List[Dict]) -> str:
    """
    Formate une liste de documents pour l'injection dans le contexte du prompt.

    Chaque document est affiché avec son type lisible, le libellé du parcours/formation
    extrait des métadonnées, son identifiant source et un indicateur de pertinence.
    Les chunks voisins (score plus faible) sont signalés comme contexte adjacent.

    :param documents: La liste des documents récupérés.
    :type documents: List[Dict]
    :return: Une chaîne de caractères formatée.
    :rtype: str
    """
    parts = []
    for doc in documents:
        meta = doc.get("metadata") or {}
        doc_type = doc.get("doc_type", "doc")
        source_id = doc.get("source_id", "N/A")
        label = _DOC_TYPE_LABELS.get(doc_type, doc_type)
        similarity = doc.get("similarity")

        name = meta.get("libelle") or ""
        comp = meta.get("composante")
        if isinstance(comp, list):
            comp = comp[0] if comp else ""
        elif not isinstance(comp, str):
            comp = ""

        if similarity is not None:
            if similarity >= 0.80:
                relevance = "pertinence: haute"
            elif similarity >= 0.70:
                relevance = "pertinence: moyenne"
            else:
                relevance = "contexte adjacent"
            header_parts = [label, name, f"ID:{source_id}", relevance]
        else:
            header_parts = [label, name, f"ID:{source_id}"]

        if comp:
            header_parts.insert(2, f"Composante:{comp}")

        content = re.sub(r"\*\*\s*\*\*", "", doc.get("content", ""))
        header = f"[{' | '.join(header_parts)}]"
        parts.append(f"{header}\n{content}")

    return "\n\n".join(parts)
