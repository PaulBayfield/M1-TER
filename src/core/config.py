import os

from pathlib import Path

from dotenv import load_dotenv

env_path = Path(__file__).parent.parent.parent / ".env"
load_dotenv(dotenv_path=env_path)


class Settings:
    """
    Configuration centralisée de l'application.

    Cette classe charge et valide les paramètres de configuration depuis les variables d'environnement.
    Elle regroupe les paramètres du serveur, de la base de données, du LLM et du RAG.
    """

    # Server
    SERVER_HOST = os.getenv("SERVER_HOST", "0.0.0.0")
    SERVER_PORT = int(os.getenv("SERVER_PORT", "8000"))
    DEBUG = os.getenv("DEBUG", "True").lower() == "true"

    # Database
    POSTGRES_USER = os.getenv("POSTGRES_USER", "postgres")
    POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "postgres")
    POSTGRES_DB = os.getenv("POSTGRES_DB", "oreof_rag")
    POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
    POSTGRES_PORT = os.getenv("POSTGRES_PORT", "5432")

    # Priority to full URL if provided, otherwise build from components
    DATABASE_URL = os.getenv(
        "DATABASE_URL",
        f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}",
    )

    # LLM (Ollama)
    OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "mistral-nemo")

    # RAG Settings
    SIMILARITY_THRESHOLD = float(os.getenv("SIMILARITY_THRESHOLD", "0.70"))
    RETRIEVAL_LIMIT = int(os.getenv("RETRIEVAL_LIMIT", "15"))
    LIST_RESULTS_LIMIT = int(os.getenv("LIST_RESULTS_LIMIT", "300"))

    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-base")
    EMBEDDING_DIMENSION = int(os.getenv("EMBEDDING_DIMENSION", "768"))
    MAX_CHUNK_LENGTH = int(os.getenv("MAX_CHUNK_LENGTH", "1500"))

    # Oreof API
    OREOF_API_URL = os.getenv("OREOF_API_URL", "https://oreof.univ-reims.fr")
    OREOF_TIMEOUT = int(os.getenv("OREOF_TIMEOUT", "10"))

    # Websocket
    # En Docker, passer API_HOST=api:8000 dans le service ui du docker-compose.
    WS_API_PATH = "/api/ws/chat"
    _api_host = os.getenv("API_HOST", f"localhost:{SERVER_PORT}")
    WS_FULL_URL = f"ws://{_api_host}{WS_API_PATH}"


settings = Settings()
