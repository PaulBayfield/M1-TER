import asyncio
import logging
import subprocess
import sys

from pathlib import Path

import fire

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class MasterTER:
    """
    Interface CLI principale pour le projet Master 1 TER.

    Utilise 'python-fire' pour exposer les commandes.
    """

    def api(self):
        """
        Lance le serveur API (Sanic) via python -m src.api.server.

        Cela garantit que le reloader de Sanic fonctionne correctement.
        """
        logger.info("Démarrage du serveur API...")
        try:
            # On lance le module server via subprocess pour éviter les conflits de registre Sanic
            subprocess.run([sys.executable, "-m", "src.api.server"], check=True)
        except subprocess.CalledProcessError as e:
            logger.error(f"Le serveur API s'est arrêté avec le code {e.returncode}")
        except KeyboardInterrupt:
            logger.info("Arrêt du serveur API.")
        except Exception as e:
            logger.error(f"Erreur lors du lancement de l'API: {e}")

    def ui(self):
        """
        Lance l'interface utilisateur Streamlit.
        """
        logger.info("Démarrage de l'interface Streamlit...")
        try:
            # Pour Streamlit, le subprocess est souvent nécessaire car il a son propre cycle de vie CLI
            # On construit le chemin vers app.py
            app_path = Path("src/ui/app.py").absolute()

            # On utilise sys.executable pour s'assurer d'utiliser le même python (venv)
            subprocess.run([sys.executable, "-m", "streamlit", "run", str(app_path)], check=True)
        except Exception as e:
            logger.error(f"Erreur lors du lancement de Streamlit: {e}")

    def ingest(self):
        """
        Lance l'ingestion de données (Deprécié/Legacy ou à adapter).
        """
        logger.info("Lancement de l'ingestion...")
        from src.rag.ingest import ingest_data

        asyncio.run(ingest_data())


if __name__ == "__main__":
    fire.Fire(MasterTER)
