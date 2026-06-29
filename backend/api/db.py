"""
SQLite database manager and schema initialization for RAG local storage.
"""
import sqlite3
import logging
from backend.config import settings

logger = logging.getLogger("manufacturing_chatbot.db")

def get_db_connection() -> sqlite3.Connection:
    """Get a connection to the SQLite database."""
    conn = sqlite3.connect(settings.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db() -> None:
    """Initialize the SQLite database schema if tables do not exist."""
    logger.info("Initializing SQLite database at: %s", settings.DB_PATH)
    with get_db_connection() as conn:
        # Create documents table
        conn.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            session_id TEXT,
            filename TEXT NOT NULL,
            file_path TEXT NOT NULL,
            file_size INTEGER NOT NULL,
            total_pages INTEGER DEFAULT 0,
            status TEXT NOT NULL,
            md5_hash TEXT,
            error_message TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        
        # Create sessions table
        conn.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            title TEXT DEFAULT 'New Chat',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        
        # Create messages table
        conn.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            sources TEXT,
            timestamp TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(session_id) REFERENCES sessions(id) ON DELETE CASCADE
        )""")

        conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id)")
        
        # Create upload_chunks table (for tracking resumable uploads)
        conn.execute("""
        CREATE TABLE IF NOT EXISTS upload_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id TEXT NOT NULL,
            chunk_index INTEGER NOT NULL,
            chunk_size INTEGER NOT NULL,
            chunk_hash TEXT NOT NULL,
            is_uploaded BOOLEAN DEFAULT 0,
            uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE,
            UNIQUE(document_id, chunk_index)
        )""")
        
        # Create page_indices table (for page-by-page SSD caching reference)
        conn.execute("""
        CREATE TABLE IF NOT EXISTS page_indices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id TEXT NOT NULL,
            page_number INTEGER NOT NULL,
            character_count INTEGER NOT NULL,
            text_cache_path TEXT NOT NULL,
            FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE
        )""")
        
        # Create indexing for speed
        conn.execute("CREATE INDEX IF NOT EXISTS idx_upload_chunks_doc ON upload_chunks(document_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_page_indices_doc_page ON page_indices(document_id, page_number)")
        
        conn.commit()
    logger.info("SQLite database tables initialized successfully.")
