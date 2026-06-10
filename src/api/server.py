import asyncio
import json
import logging

import aiohttp
from sanic import Sanic, response
from sanic.request import Request
from sanic.response import JSONResponse

from src.core.agent.chat_agent import ChatAgent
from src.core.config import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Sanic("OreofChatbot")

agent = ChatAgent()


async def _wait_for_ollama(retries: int = 30, delay: float = 3.0) -> None:
    """Waits for Ollama to be ready then warms up the model so it's loaded in memory."""
    logger.info("Checking Ollama availability and warming up model...")
    tags_url = f"{settings.OLLAMA_HOST}/api/tags"
    generate_url = f"{settings.OLLAMA_HOST}/api/generate"
    timeout = aiohttp.ClientTimeout(total=10)

    async with aiohttp.ClientSession() as session:
        # Step 1: wait until Ollama responds
        for attempt in range(1, retries + 1):
            try:
                async with session.get(tags_url, timeout=timeout) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        available = [m["name"] for m in data.get("models", [])]
                        logger.info("Ollama ready. Available models: %s", available)
                        if not any(m.startswith(settings.OLLAMA_MODEL.split(":")[0]) for m in available):
                            logger.warning(
                                "Model '%s' not found in Ollama — ingestion may not have pulled it yet.",
                                settings.OLLAMA_MODEL,
                            )
                        break
            except Exception as exc:
                logger.info("Ollama not ready yet (%d/%d): %s", attempt, retries, exc)
                await asyncio.sleep(delay)
        else:
            logger.error("Ollama unreachable after %d attempts — continuing anyway.", retries)
            return

        # Step 2: send a minimal request to force the model to load into memory
        logger.info("Loading model '%s' into Ollama memory...", settings.OLLAMA_MODEL)
        try:
            payload = {
                "model": settings.OLLAMA_MODEL,
                "prompt": "Bonjour",
                "stream": False,
                "options": {"num_predict": 1},
            }
            warmup_timeout = aiohttp.ClientTimeout(total=300)
            async with session.post(generate_url, json=payload, timeout=warmup_timeout) as resp:
                if resp.status == 200:
                    logger.info("Model '%s' loaded and ready.", settings.OLLAMA_MODEL)
                else:
                    text = await resp.text()
                    logger.warning("Warmup returned status %d: %s", resp.status, text)
        except Exception as exc:
            logger.warning("Model warmup failed (non-fatal): %s", exc)


@app.before_server_start
async def setup(app, loop):
    """Initialise les ressources avant le démarrage du serveur."""
    logger.info("Initializing Chat Agent and Database connection...")
    await agent.initialize()
    logger.info("Initialization complete.")
    # Lancée en tâche de fond : le chargement du modèle dans Ollama peut prendre
    # plusieurs minutes sur CPU, ce qui dépasse le délai d'ACK des workers Sanic (30s)
    # et provoque un arrêt prématuré si on l'attend ici.
    app.add_task(_wait_for_ollama(), name="ollama_warmup")


@app.after_server_stop
async def cleanup(app, loop):
    """Libère les ressources après l'arrêt du serveur."""
    logger.info("Closing Database connection...")
    if agent.retriever:
        await agent.retriever.close()
    logger.info("Cleanup complete.")


@app.get("/health")
async def health_handler(request: Request) -> JSONResponse:
    return response.json({"status": "ok"})


@app.post("/api/chat")
async def chat_handler(request: Request) -> JSONResponse:
    """Endpoint HTTP POST pour le chat (non-streaming).

    :param request: Requête HTTP Sanic.
    :type request: Request
    :return: JSON contenant 'response' (str) et 'sources' (list).
    :rtype: JSONResponse
    """
    try:
        data = request.json
        query = data.get("query")
        history = data.get("history", [])
        sector = data.get("sector", "")

        if not query:
            return response.json({"error": "Query is required"}, status=400)

        logger.info("POST /api/chat — query: %s", query)

        full_response = ""
        sources = []

        async for event in agent.process_message(query, history, sector=sector):
            if event["type"] == "token":
                full_response += event["content"]
            elif event["type"] == "sources":
                sources = event["content"]
            elif event["type"] == "error":
                return response.json({"error": event["content"]}, status=500)

        return response.json({"response": full_response, "sources": sources})

    except Exception as e:
        logger.error("Error handling chat request: %s", e, exc_info=True)
        return response.json({"error": "Internal Server Error"}, status=500)


@app.websocket("/api/ws/chat")
async def chat_ws_handler(request, ws):
    """Handler WebSocket pour les conversations en temps réel (streaming).

    **Client → serveur :** ``{"query": "...", "history": [...], "sector": "..."}``

    **Serveur → client :**
    - ``{"type": "token", "content": "..."}``
    - ``{"type": "sources", "content": [...]}``
    - ``{"type": "done"}``
    - ``{"type": "error", "content": "..."}``
    """
    try:
        msg = await ws.recv()
        data = json.loads(msg)
        query = data.get("query")
        history = data.get("history", [])
        sector = data.get("sector", "")

        if not query:
            await ws.send(json.dumps({"type": "error", "content": "Query is required"}))
            return

        logger.info("WS query (sector=%s): %s", sector, query)

        async for event in agent.process_message(query, history, sector=sector):
            await ws.send(json.dumps(event))

    except Exception as e:
        logger.error("WS Error: %s", e, exc_info=True)
        await ws.send(json.dumps({"type": "error", "content": str(e)}))


if __name__ == "__main__":
    app.run(host=settings.SERVER_HOST, port=settings.SERVER_PORT, dev=settings.DEBUG)
