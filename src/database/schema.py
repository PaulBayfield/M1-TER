import asyncpg

from src.core.config import settings


async def init_db():
    """
    Initialise la base de données : active l'extension vector, crée la table documents et l'index.
    """
    conn = await asyncpg.connect(settings.DATABASE_URL)
    try:
        await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")

        await conn.execute("DROP TABLE IF EXISTS documents")

        await conn.execute(f"""
            CREATE TABLE IF NOT EXISTS documents (
                id SERIAL PRIMARY KEY,
                content TEXT NOT NULL,
                embedding VECTOR({settings.EMBEDDING_DIMENSION}) NOT NULL,
                doc_type TEXT NOT NULL,
                source_id TEXT,
                metadata JSONB
            )
        """)

        await conn.execute("""
            CREATE INDEX IF NOT EXISTS documents_embedding_idx
            ON documents USING hnsw (embedding vector_cosine_ops)
        """)

        await conn.execute("""
            CREATE INDEX IF NOT EXISTS documents_doc_type_idx
            ON documents (doc_type)
        """)

        await conn.execute("""
            CREATE INDEX IF NOT EXISTS documents_source_id_idx
            ON documents (source_id)
        """)

        # Table de cache France Travail — NOT dropped on re-ingest (persists across runs)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS france_travail_cache (
                rome_code TEXT PRIMARY KEY,
                skills    JSONB NOT NULL DEFAULT '[]',
                fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)

        # Table de mapping formation ↔ ROME ↔ secteurs
        # Reconstruite à chaque ingest (TRUNCATE dans ingest_data), contrairement au cache FT
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS formation_rome_mapping (
                source_id   TEXT NOT NULL,
                rome_code   TEXT NOT NULL,
                rome_domain TEXT NOT NULL,
                sectors     TEXT[] NOT NULL DEFAULT '{}',
                PRIMARY KEY (source_id, rome_code)
            )
        """)
        await conn.execute("""
            CREATE INDEX IF NOT EXISTS frm_rome_idx
            ON formation_rome_mapping (rome_code)
        """)
        await conn.execute("""
            CREATE INDEX IF NOT EXISTS frm_source_idx
            ON formation_rome_mapping (source_id)
        """)
        await conn.execute("""
            CREATE INDEX IF NOT EXISTS frm_sectors_idx
            ON formation_rome_mapping USING GIN (sectors)
        """)

    finally:
        await conn.close()
