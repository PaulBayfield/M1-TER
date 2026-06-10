"""
Module de gestion de la base de données PostgreSQL et pgvector.
"""

from .client import db_client
from .schema import init_db

__all__ = ["db_client", "init_db"]
