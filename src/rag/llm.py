import json
import logging

from typing import AsyncGenerator, Optional, Union

import aiohttp

from src.core.config import settings

logger = logging.getLogger(__name__)


class LLMClient:
    """
    Client pour interagir avec le modèle de langage local (Ollama).

    Permet de générer des réponses texte ou en streaming via l'API d'Ollama.
    """

    def __init__(self):
        """
        Initialise le client LLM avec la configuration chargée.
        """
        self.host = settings.OLLAMA_HOST
        self.model = settings.OLLAMA_MODEL
        self.base_url = f"{self.host}/api"

    async def generate_response(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        stream: bool = False,
        num_predict: int = -1,
    ) -> Union[str, AsyncGenerator[str, None]]:
        """
        Génère une réponse à partir du LLM.

        :param prompt: La requête utilisateur (avec contexte éventuel).
        :type prompt: str
        :param system_prompt: Instruction système optionnelle pour guider le modèle.
        :type system_prompt: Optional[str]
        :param stream: Si True, retourne un générateur asynchrone pour le streaming.
        :type stream: bool
        :return: Le texte généré (str) si stream=False, ou un générateur (AsyncGenerator) si stream=True.
        :rtype: Union[str, AsyncGenerator[str, None]]
        """
        url = f"{self.base_url}/generate"

        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": stream,
            "options": {
                "num_predict": num_predict,
                "num_ctx": 16384,
            },
        }

        if system_prompt:
            payload["system"] = system_prompt

        if not stream:
            async with aiohttp.ClientSession() as session:
                try:
                    async with session.post(url, json=payload) as response:
                        if response.status == 200:
                            data = await response.json()
                            return data.get("response", "")
                        else:
                            error_text = await response.text()
                            logger.error(f"Error communicating with Ollama: {response.status} - {error_text}")
                            return "Désolé, je rencontre des difficultés techniques pour joindre mon cerveau (Ollama)."
                except Exception as e:
                    logger.error(f"Exception calling Ollama: {e}")
                    return "Erreur de connexion avec le modèle de langage."
        else:
            return self._stream_response(url, payload)

    async def _stream_response(self, url: str, payload: dict) -> AsyncGenerator[str, None]:
        """
        Gère le streaming de la réponse depuis Ollama.

        :param url: URL de l'API generate.
        :param payload: Données JSON à envoyer.
        :return: Un générateur de fragments de texte.
        """
        async with aiohttp.ClientSession() as session:
            try:
                async with session.post(url, json=payload) as response:
                    if response.status == 200:
                        async for line in response.content:
                            if line:
                                try:
                                    data = json.loads(line)
                                    if "response" in data:
                                        yield data["response"]
                                    if data.get("done", False):
                                        break
                                except json.JSONDecodeError:
                                    continue
                    else:
                        yield f"Error: {response.status}"
            except Exception as e:
                yield f"Connection error: {e}"


llm_client = LLMClient()
