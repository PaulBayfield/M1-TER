"""Client pour l'API publique France Travail (Métierscope)."""

from __future__ import annotations

import logging

from typing import TYPE_CHECKING

from aiohttp import ClientSession, ClientTimeout

if TYPE_CHECKING:
    from src.database.client import DBClient

logger = logging.getLogger(__name__)

_BASE_URL = "https://candidat.francetravail.fr/gw-metierscope"
_TIMEOUT = ClientTimeout(total=10)


def _parse_skills(data: dict | list) -> list[dict]:
    """Aplatit la réponse imbriquée de l'API /skills en une liste plate de compétences.

    Structure attendue (dict) :
    - ``domainSkillsMain`` / ``domainSkillsSecondary`` :
      domaines[] → stakes[] → hardSkills[] (``{label, code, ...}``)
    - ``knowledgeCategories`` :
      catégories[] → knowledges[] (``{label, code, ...}``)
    - ``professionalSoftSkills`` : ``[{label}, ...]``

    :param data: Réponse brute JSON de l'API (dict ou list selon le code ROME).
    :type data: dict | list
    :return: Liste plate de dicts ``{"label": str, "type": str}``.
    :rtype: list[dict]
    """
    if isinstance(data, list):
        # Format simplifié (liste directe) — fallback générique
        return [{"label": s.get("label", "").strip(), "type": "hard"} for s in data if s.get("label")]

    skills: list[dict] = []
    seen: set[str] = set()

    def _add(label: str, skill_type: str) -> None:
        label = label.strip()
        if label and label not in seen:
            seen.add(label)
            skills.append({"label": label, "type": skill_type})

    # --- Compétences techniques (hard skills) ---
    for section_key in ("domainSkillsMain", "domainSkillsSecondary"):
        for domain in data.get(section_key) or []:
            for stake in domain.get("stakes") or []:
                for skill in stake.get("hardSkills") or []:
                    _add(skill.get("label", ""), "hard")

    # --- Savoirs / connaissances ---
    for cat in data.get("knowledgeCategories") or []:
        for knowledge in cat.get("knowledges") or []:
            _add(knowledge.get("label", ""), "knowledge")

    # --- Savoir-être professionnels ---
    for soft in data.get("professionalSoftSkills") or []:
        _add(soft.get("label", ""), "soft")

    return skills


class FranceTravailClient:
    """Client léger pour l'API Métierscope de France Travail.

    Ordre de priorité du cache :
    1. Cache mémoire (dict, durée de vie = session d'ingestion)
    2. Table ``france_travail_cache`` en base PostgreSQL (persiste entre les ingestions)
    3. Appel HTTP vers l'API France Travail

    Ainsi, un code ROME n'est jamais interrogé deux fois sur l'API externe,
    que ce soit au sein d'une même ingestion ou lors d'ingestions futures.
    """

    def __init__(self, session: ClientSession, db_client: DBClient | None = None) -> None:
        """Initialise le client.

        :param session: Session HTTP partagée.
        :type session: ClientSession
        :param db_client: Client DB pour le cache persistant (optionnel).
        :type db_client: DBClient | None
        """
        self._session = session
        self._db = db_client
        self._mem_cache: dict[str, list[dict]] = {}

    async def get_skills(self, rome_code: str) -> list[dict]:
        """Récupère les compétences d'un code ROME (cache mémoire → DB → API).

        :param rome_code: Code ROME (ex: 'M1612').
        :type rome_code: str
        :return: Liste de dicts compétences.
        :rtype: list[dict]
        """
        # 1. Cache mémoire
        if rome_code in self._mem_cache:
            return self._mem_cache[rome_code]

        # 2. Cache base de données
        if self._db is not None:
            try:
                cached = await self._db.get_ft_skills(rome_code)
                if cached is not None:
                    self._mem_cache[rome_code] = cached
                    logger.debug("FT cache DB hit: %s (%d skills)", rome_code, len(cached))
                    return cached
            except Exception as exc:
                logger.warning("FT DB cache read error for %s: %s", rome_code, exc)

        # 3. Appel API France Travail
        skills = await self._fetch_skills_from_api(rome_code)

        # Persistance dans les deux caches
        self._mem_cache[rome_code] = skills
        if self._db is not None:
            try:
                await self._db.set_ft_skills(rome_code, skills)
                logger.debug("FT cache DB write: %s (%d skills)", rome_code, len(skills))
            except Exception as exc:
                logger.warning("FT DB cache write error for %s: %s", rome_code, exc)

        return skills

    async def _fetch_skills_from_api(self, rome_code: str) -> list[dict]:
        """Appel HTTP brut vers l'API Métierscope puis parsing de la réponse imbriquée.

        Structure de la réponse FT :
        - domainSkillsMain / domainSkillsSecondary : domaines → stakes → hardSkills[].label
        - knowledgeCategories : catégories → knowledges[].label
        - professionalSoftSkills : [].label

        :param rome_code: Code ROME.
        :type rome_code: str
        :return: Liste plate de dicts ``{label, type}`` (vide si erreur).
        :rtype: list[dict]
        """
        try:
            url = f"{_BASE_URL}/job/{rome_code}/skills"
            async with self._session.get(url, timeout=_TIMEOUT) as resp:
                if resp.status == 200:
                    data = await resp.json(content_type=None)
                    return _parse_skills(data)
                if resp.status == 404:
                    logger.debug("FT API: unknown ROME code %s", rome_code)
                else:
                    logger.warning("FT API returned %s for %s", resp.status, rome_code)
        except Exception as exc:
            logger.warning("FT API error for %s: %s", rome_code, exc)
        return []

    async def get_competences_text(self, rome_codes: list[str], max_per_type: int = 10) -> str:
        """Construit un texte structuré de compétences pour une liste de codes ROME.

        Les compétences sont regroupées par type (hard / knowledge / soft) pour
        améliorer la lisibilité dans les chunks RAG.

        :param rome_codes: Liste de codes ROME.
        :type rome_codes: list[str]
        :param max_per_type: Nombre max de compétences par type (hard/knowledge/soft).
        :type max_per_type: int
        :return: Texte formaté ou chaîne vide si aucune compétence trouvée.
        :rtype: str
        """
        buckets: dict[str, list[str]] = {"hard": [], "knowledge": [], "soft": []}

        for code in rome_codes:
            skills = await self.get_skills(code)
            for skill in skills:
                label = skill.get("label", "").strip()
                skill_type = skill.get("type", "hard")
                bucket = buckets.get(skill_type, buckets["hard"])
                if label and label not in bucket and len(bucket) < max_per_type:
                    bucket.append(label)

        sections: list[str] = []
        if buckets["hard"]:
            sections.append("Compétences techniques :\n" + "\n".join(f"- {s}" for s in buckets["hard"]))
        if buckets["knowledge"]:
            sections.append("Savoirs et connaissances :\n" + "\n".join(f"- {s}" for s in buckets["knowledge"]))
        if buckets["soft"]:
            sections.append("Savoir-être professionnels :\n" + "\n".join(f"- {s}" for s in buckets["soft"]))

        return "\n\n".join(sections)
