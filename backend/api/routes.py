"""FastAPI routes for the local Manufacturing RAG chatbot."""

from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import datetime
import hashlib
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, BackgroundTasks
import httpx
from fastapi.responses import FileResponse, StreamingResponse

from backend.api.models import (
    ChatHistoryResponse,
    ChatMessage,
    ChatSession,
    HealthResponse,
    QueryRequest,
    QueryResponse,
    SourceCitation,
    SystemInfoResponse,
    UploadResponse,
    VoiceQueryForm,
    VoiceQueryResponse,
    UploadInitRequest,
    UploadInitResponse,
    ChunkUploadResponse,
    AssembleRequest,
    AssembleResponse,
)

from backend.config import settings
from backend.rag.manufacturing_engine import get_engine


router = APIRouter()
logger = logging.getLogger("manufacturing_chatbot.api")


def _now() -> str:
    return datetime.utcnow().isoformat()


def _safe_filename(filename: str) -> str:
    return Path(filename).name.replace(" ", "_")


def _decompress_gzip_if_gzipped(data: bytes) -> bytes:
    """Helper to transparently decompress GZIP binary payloads."""
    import gzip
    if data.startswith(b'\x1f\x8b'):
        try:
            return gzip.decompress(data)
        except Exception as e:
            logger.warning("Failed to decompress apparent GZIP payload: %s", e)
    return data


def _document_file_url(document_id: str) -> str:
    return f"/documents/{document_id}/file"


def _get_page_images(doc_id: Optional[str], page_num: Optional[int]) -> list[str]:
    """Retrieve extracted images for a document page, falling back to duplicate uploads if needed."""
    if not page_num:
        return []
    extracted_images_dir = settings.DATA_DIR / "extracted_images"
    if not extracted_images_dir.exists():
        return []
    
    matches = []
    if doc_id:
        matches = list(extracted_images_dir.glob(f"{doc_id}_{page_num}_*"))
    if not matches:
        matches = list(extracted_images_dir.glob(f"*_{page_num}_*"))
        
    matches.sort(key=lambda p: p.name)
    return [f"/extracted-image/{f.name}" for f in matches]


class SessionStore:
    """Persist sessions and messages in SQLite."""

    def __init__(self) -> None:
        pass

    def create_session(self) -> str:
        session_id = str(uuid.uuid4())
        now = _now()
        from backend.api.db import get_db_connection
        with get_db_connection() as conn:
            conn.execute(
                "INSERT INTO sessions (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (session_id, "New Chat", now, now)
            )
            conn.commit()
        return session_id

    def list_sessions(self) -> list[dict[str, Any]]:
        from backend.api.db import get_db_connection
        with get_db_connection() as conn:
            rows = conn.execute("SELECT id, title, created_at, updated_at FROM sessions ORDER BY updated_at DESC").fetchall()
            sessions = []
            for row in rows:
                session_id = row["id"]
                last_msg_row = conn.execute(
                    "SELECT content FROM messages WHERE session_id = ? ORDER BY created_at DESC LIMIT 1",
                    (session_id,)
                ).fetchone()
                last_msg = last_msg_row["content"] if last_msg_row else ""
                
                doc_rows = conn.execute(
                    "SELECT filename FROM documents WHERE session_id = ? ORDER BY created_at DESC",
                    (session_id,)
                ).fetchall()
                doc_count = len(doc_rows)
                last_doc = doc_rows[0]["filename"] if doc_rows else ""
                
                sessions.append({
                    "session_id": session_id,
                    "title": row["title"] or "New Chat",
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                    "last_message": last_msg,
                    "last_document_name": last_doc,
                    "documents_count": doc_count,
                })
            return sessions

    def get_session(self, session_id: str) -> ChatSession:
        from backend.api.db import get_db_connection
        with get_db_connection() as conn:
            session_row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if not session_row:
                raise FileNotFoundError(session_id)
            
            # Fetch messages
            msg_rows = conn.execute("SELECT * FROM messages WHERE session_id = ? ORDER BY created_at ASC", (session_id,)).fetchall()
            messages = []
            for r in msg_rows:
                sources_list = []
                if r["sources"]:
                    try:
                        sources_list = json.loads(r["sources"])
                    except Exception:
                        pass
                messages.append(ChatMessage(
                    role=r["role"],
                    content=r["content"],
                    timestamp=r["timestamp"],
                    sources=sources_list,
                ))
                
            # Fetch documents
            doc_rows = conn.execute("SELECT * FROM documents WHERE session_id = ?", (session_id,)).fetchall()
            documents = []
            for r in doc_rows:
                documents.append({
                    "filename": r["filename"],
                    "pages": r["total_pages"],
                    "upload_date": r["created_at"],
                    "document_id": r["id"],
                    "file_url": _document_file_url(r["id"]),
                    "chunks_created": 0,
                    "stored_filename": Path(r["file_path"]).name if r["file_path"] else f"{r['id']}.pdf"
                })
            
            return ChatSession(
                session_id=session_id,
                title=session_row["title"],
                created_at=session_row["created_at"],
                updated_at=session_row["updated_at"],
                messages=messages,
                documents=documents,
            )

    def add_message(self, session_id: str, role: str, content: str, sources: Optional[list[dict[str, Any]]] = None) -> None:
        now = _now()
        sources_str = json.dumps(sources) if sources else None
        msg_id = str(uuid.uuid4())
        from backend.api.db import get_db_connection
        with get_db_connection() as conn:
            conn.execute(
                "INSERT INTO messages (id, session_id, role, content, sources, timestamp, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (msg_id, session_id, role, content, sources_str, now, now)
            )
            conn.execute(
                "UPDATE sessions SET updated_at = ? WHERE id = ?",
                (now, session_id)
            )
            conn.commit()

    def add_document(self, session_id: str, document_id: str, filename: str, pages: int) -> None:
        # Document table update is already handled on upload; this is a legacy no-op.
        pass

    def replace_document(self, session_id: str, document_id: str, metadata: dict[str, Any]) -> None:
        # Document updates are handled via DocumentRegistry.upsert; this is a legacy no-op.
        pass

    def remove_document(self, session_id: str, document_id: str) -> None:
        # Deletion is handled directly by DELETE /documents/{id}; this is a legacy no-op.
        pass

    def delete_session(self, session_id: str) -> None:
        from backend.api.db import get_db_connection
        with get_db_connection() as conn:
            # Verify exists
            row = conn.execute("SELECT id FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if not row:
                raise FileNotFoundError(session_id)
            # Delete dependent messages and document references
            conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
            conn.execute("UPDATE documents SET session_id = NULL WHERE session_id = ?", (session_id,))
            conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            conn.commit()

    def _write_session(self, session: ChatSession) -> None:
        from backend.api.db import get_db_connection
        with get_db_connection() as conn:
            conn.execute(
                "UPDATE sessions SET title = ?, updated_at = ? WHERE id = ?",
                (session.title, session.updated_at, session.session_id)
            )
            conn.commit()


class DocumentRegistry:
    """Track uploaded documents in SQLite."""

    def __init__(self) -> None:
        pass

    def add(self, item: dict[str, Any]) -> None:
        # Entry is already written to SQLite during upload/indexing; this is a legacy no-op.
        pass

    def get(self, document_id: str) -> Optional[dict[str, Any]]:
        from backend.api.db import get_db_connection
        with get_db_connection() as conn:
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
            if not row:
                return None
            return {
                "document_id": row["id"],
                "filename": row["filename"],
                "stored_filename": Path(row["file_path"]).name if row["file_path"] else f"{row['id']}.pdf",
                "filepath": row["file_path"],
                "pages": row["total_pages"],
                "chunks_created": 0,
                "uploaded_at": row["created_at"],
                "session_id": row["session_id"],
                "file_url": _document_file_url(row["id"]),
            }

    def find_by_filename(self, filename: str) -> Optional[dict[str, Any]]:
        from backend.api.db import get_db_connection
        with get_db_connection() as conn:
            row = conn.execute("SELECT * FROM documents WHERE filename = ? LIMIT 1", (filename,)).fetchone()
            if not row:
                return None
            return self.get(row["id"])

    def remove(self, document_id: str) -> None:
        from backend.api.db import get_db_connection
        with get_db_connection() as conn:
            conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
            conn.commit()

    def upsert(self, document_id: str, updates: dict[str, Any]) -> Optional[dict[str, Any]]:
        from backend.api.db import get_db_connection
        with get_db_connection() as conn:
            if "pages" in updates:
                conn.execute("UPDATE documents SET total_pages = ? WHERE id = ?", (updates["pages"], document_id))
            if "filename" in updates:
                conn.execute("UPDATE documents SET filename = ? WHERE id = ?", (updates["filename"], document_id))
            if "filepath" in updates:
                conn.execute("UPDATE documents SET file_path = ? WHERE id = ?", (updates["filepath"], document_id))
            conn.commit()
        return self.get(document_id)

    def list(self) -> list[dict[str, Any]]:
        from backend.api.db import get_db_connection
        with get_db_connection() as conn:
            rows = conn.execute("SELECT id FROM documents ORDER BY created_at DESC").fetchall()
            items = []
            for r in rows:
                item = self.get(r["id"])
                if item:
                    items.append(item)
            return items


def _resolve_document_path(item: dict[str, Any], document_id: str) -> Optional[Path]:
    candidate_values: list[Path] = []

    filepath = item.get("filepath")
    if filepath:
        candidate_values.append(Path(str(filepath)))

    stored_filename = item.get("stored_filename")
    if stored_filename:
        candidate_values.append(settings.UPLOAD_DIR / str(stored_filename))

    filename = item.get("filename")
    if filename:
        safe_name = _safe_filename(str(filename))
        candidate_values.append(settings.UPLOAD_DIR / f"{document_id}_{safe_name}")

    candidate_values.extend(settings.UPLOAD_DIR.glob(f"{document_id}_*"))

    for candidate in candidate_values:
        try:
            if candidate.exists():
                return candidate
        except Exception:
            continue

    return None

_engine = None
_session_store = SessionStore()
_document_registry = DocumentRegistry()
_voice_service = None


def _delete_document_vectors(document_id: str) -> None:
    state = _state_or_init()
    try:
        state.collection.delete(where={"document_id": document_id})
        state._refresh_cache()
    except Exception as exc:
        logger.exception("Failed to delete vectors for document %s: %s", document_id, exc)


def _delete_session_vectors(session_id: str) -> None:
    state = _state_or_init()
    try:
        state.collection.delete(where={"session_id": session_id})
        state._refresh_cache()
    except Exception as exc:
        logger.exception("Failed to delete ChromaDB vectors for session %s: %s", session_id, exc)


def initialize_app_state() -> None:
    global _engine
    if _engine is None:
        from backend.api.db import init_db, get_db_connection
        import fitz
        from pathlib import Path
        init_db()
        _engine = get_engine()
        logger.info("Local app state initialized")

        # Retroactive Image Extraction Migration:
        # Automatically extracts page images for any document uploaded before the image pipeline was created.
        try:
            extracted_images_dir = settings.DATA_DIR / "extracted_images"
            extracted_images_dir.mkdir(parents=True, exist_ok=True)
            with get_db_connection() as conn:
                docs = conn.execute("SELECT id, file_path, filename FROM documents WHERE status = 'COMPLETED'").fetchall()
            processed_filenames = set()
            for doc in docs:
                doc_id = doc["id"]
                file_path = Path(doc["file_path"])
                filename = doc["filename"]
                if file_path.exists() and filename not in processed_filenames:
                    existing = list(extracted_images_dir.glob(f"{doc_id}_*"))
                    if not existing:
                        logger.info("Extracting images retroactively for document: %s (%s)", doc_id, filename)
                        with fitz.open(file_path) as pdf_doc:
                            for page_num, page in enumerate(pdf_doc, start=1):
                                image_list = page.get_images(full=True)
                                for img_idx, img in enumerate(image_list):
                                    xref = img[0]
                                    base_image = pdf_doc.extract_image(xref)
                                    image_bytes = base_image["image"]
                                    ext = base_image["ext"]
                                    filename_out = f"{doc_id}_{page_num}_{img_idx}.{ext}"
                                    (extracted_images_dir / filename_out).write_bytes(image_bytes)
                    processed_filenames.add(filename)
        except Exception as mig_exc:
            logger.warning("Retroactive image extraction failed: %s", mig_exc)


def _state_or_init():
    initialize_app_state()
    return _engine


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    state = _state_or_init()
    # Determine LLM health status
    try:
        async with httpx.AsyncClient(timeout=settings.LLM_HEALTH_TIMEOUT) as client:
            resp = await client.get("http://127.0.0.1:11434/")
            resp.raise_for_status()
        llm_status = "available"
    except Exception:
        llm_status = "unavailable"
    return HealthResponse(
        status="healthy",
        timestamp=_now(),
        components={
            "vector_store": "ready",
            "session_store": "ready",
            "document_registry": "ready",
            "gemini": "available" if state.responder.available else "fallback",
            "llm": llm_status,
        },
    )


@router.get("/system-info", response_model=SystemInfoResponse)

@router.get("/health/llm", response_model=HealthResponse)
async def health_llm() -> HealthResponse:
    try:
        async with httpx.AsyncClient(timeout=settings.LLM_HEALTH_TIMEOUT) as client:
            resp = await client.get("http://127.0.0.1:11434/")
            resp.raise_for_status()
        status = "healthy"
    except Exception:
        status = "unavailable"
    return HealthResponse(status=status, timestamp=_now(), components={"llm": status})
async def system_info() -> SystemInfoResponse:
    state = _state_or_init()
    info = state.get_pipeline_info()
    return SystemInfoResponse(
        embeddings_model=info["embeddings_model"],
        llm_model=info["llm_model"],
        vector_store_stats=info["vector_store_stats"],
        reranking_enabled=info["reranking_enabled"],
        hybrid_search_enabled=info["hybrid_search_enabled"],
        chunk_size=info["chunk_size"],
        chunk_overlap=info["chunk_overlap"],
        top_k_retrieval=info["top_k_retrieval"],
    )


@router.post("/session")
async def create_session() -> dict[str, str]:
    session_id = _session_store.create_session()
    return {"session_id": session_id}


@router.post("/session/create")
async def create_new_session() -> dict[str, Any]:
    session_id = _session_store.create_session()
    session = _session_store.get_session(session_id)
    return session.model_dump()


@router.get("/sessions")
async def get_all_sessions() -> list[dict[str, Any]]:
    return _session_store.list_sessions()


@router.get("/session/{session_id}")
async def get_session_details(session_id: str) -> dict[str, Any]:
    try:
        session = _session_store.get_session(session_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Session not found") from exc
    return session.model_dump()


@router.get("/session/{session_id}/history", response_model=ChatHistoryResponse)
async def get_session_history(session_id: str) -> ChatHistoryResponse:
    try:
        session = _session_store.get_session(session_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Session not found") from exc

    return ChatHistoryResponse(
        session_id=session.session_id,
        messages=session.messages,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


@router.delete("/session/{session_id}")
async def delete_session_endpoint(session_id: str) -> dict[str, str]:
    try:
        _session_store.delete_session(session_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Session not found") from exc

    _delete_session_vectors(session_id)

    return {"status": "deleted", "session_id": session_id}


@router.get("/documents")
async def list_documents() -> dict[str, Any]:
    documents = []
    for item in _document_registry.list():
        document_id = item.get("document_id")
        documents.append({
            **item,
            "file_url": _document_file_url(document_id) if document_id else None,
        })
    return {"documents": documents}


@router.get("/documents/{document_id}/file")
async def get_document_file(document_id: str) -> FileResponse:
    item = _document_registry.get(document_id)
    if not item:
        raise HTTPException(status_code=404, detail="Document not found")

    file_path = _resolve_document_path(item, document_id)
    if not file_path:
        raise HTTPException(status_code=404, detail="Document file not found")

    return FileResponse(path=str(file_path), media_type="application/pdf", filename=item.get("filename") or file_path.name)


@router.delete("/documents/{document_id}")
async def delete_document(document_id: str) -> dict[str, Any]:
    item = _document_registry.get(document_id)
    if not item:
        # Fallback for older session data or stale registry entries.
        for session_file in settings.SESSION_DIR.glob("*.json"):
            try:
                session = ChatSession.model_validate_json(session_file.read_text(encoding="utf-8"))
            except Exception:
                continue
            for document in session.documents:
                document_data = document.model_dump() if hasattr(document, "model_dump") else dict(document)
                if document_data.get("document_id") == document_id:
                    item = {
                        "document_id": document_id,
                        "filename": document_data.get("filename"),
                        "filepath": document_data.get("filepath"),
                        "session_id": session.session_id,
                        "stored_filename": document_data.get("stored_filename"),
                    }
                    break
            if item:
                break

        if not item:
            raise HTTPException(status_code=404, detail="Document not found")

    session_id = item.get("session_id")
    file_path = _resolve_document_path(item, document_id)

    _delete_document_vectors(document_id)

    if file_path and file_path.exists():
        try:
            file_path.unlink()
        except Exception as exc:
            logger.exception("Failed to delete stored PDF for document %s: %s", document_id, exc)

    _document_registry.remove(document_id)
    if session_id:
        try:
            _session_store.remove_document(session_id, document_id)
        except Exception as exc:
            logger.exception("Failed to remove document %s from session %s: %s", document_id, session_id, exc)

    return {"status": "deleted", "document_id": document_id}


@router.post("/documents/{document_id}/reindex")
async def reindex_document(document_id: str) -> dict[str, Any]:
    item = _document_registry.get(document_id)
    if not item:
        raise HTTPException(status_code=404, detail="Document not found")

    file_path = Path(item.get("filepath", ""))
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Stored document file not found")

    session_id = item.get("session_id")
    original_name = item.get("filename") or file_path.name

    _delete_document_vectors(document_id)

    state = _state_or_init()
    result = state.ingest_document(file_path, original_filename=original_name, session_id=session_id, document_id=document_id)
    updated_item = _document_registry.upsert(
        document_id,
        {
            "filename": original_name,
            "pages": result.get("pages", 0),
            "chunks_created": result.get("chunks_created", 0),
            "uploaded_at": result.get("timestamp", _now()),
            "file_url": _document_file_url(document_id),
        },
    )

    if session_id and updated_item:
        _session_store.replace_document(session_id, document_id, updated_item)

    return {
        "status": "reindexed",
        "document_id": document_id,
        "chunks_created": result.get("chunks_created", 0),
        "pages": result.get("pages", 0),
    }


@router.post("/documents/{document_id}/replace")
async def replace_document(document_id: str, file: UploadFile = File(...)) -> dict[str, Any]:
    item = _document_registry.get(document_id)
    if not item:
        raise HTTPException(status_code=404, detail="Document not found")

    if not file.filename:
        raise HTTPException(status_code=400, detail="A PDF file is required")
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    session_id = item.get("session_id")
    old_path = Path(item.get("filepath", ""))
    safe_name = _safe_filename(file.filename)
    stored_name = f"{document_id}_{safe_name}"
    stored_path = settings.UPLOAD_DIR / stored_name
    stored_path.write_bytes(await file.read())

    _delete_document_vectors(document_id)

    if old_path.exists() and old_path != stored_path:
        try:
            old_path.unlink()
        except Exception as exc:
            logger.exception("Failed to remove old file for document %s: %s", document_id, exc)

    state = _state_or_init()
    result = state.ingest_document(stored_path, original_filename=safe_name, session_id=session_id, document_id=document_id)

    updated_item = _document_registry.upsert(
        document_id,
        {
            "filename": safe_name,
            "stored_filename": stored_name,
            "filepath": str(stored_path),
            "pages": result.get("pages", 0),
            "chunks_created": result.get("chunks_created", 0),
            "uploaded_at": result.get("timestamp", _now()),
            "file_url": _document_file_url(document_id),
        },
    )

    if session_id and updated_item:
        _session_store.replace_document(session_id, document_id, updated_item)

    return {
        "status": "replaced",
        "document_id": document_id,
        "filename": safe_name,
        "chunks_created": result.get("chunks_created", 0),
        "pages": result.get("pages", 0),
        "upload_time": result.get("timestamp", _now()),
        "file_url": _document_file_url(document_id),
    }


def background_ingest_document(
    document_id: str,
    file_path: Path,
    filename: str,
    session_id: Optional[str]
) -> None:
    """Asynchronous background worker to parse text, compute embeddings and persist."""
    try:
        logger.info("Starting background ingestion for document %s (%s)", document_id, filename)
        from backend.api.db import get_db_connection
        
        # 1. Update SQLite status to 'PROCESSING'
        with get_db_connection() as conn:
            conn.execute("UPDATE documents SET status = 'PROCESSING' WHERE id = ?", (document_id,))
            conn.commit()

        # 2. Get local RAG engine state and trigger synchronous ingestion
        state = _state_or_init()
        result = state.ingest_document(
            file_path, 
            original_filename=filename, 
            session_id=session_id, 
            document_id=document_id
        )

        # 3. Update SQLite document record to 'COMPLETED'
        with get_db_connection() as conn:
            conn.execute(
                "UPDATE documents SET status = 'COMPLETED', total_pages = ? WHERE id = ?",
                (result.get("pages", 0), document_id)
            )
            conn.commit()

        # 4. Populate legacy flat-file stores to preserve 100% frontend compatibility
        _document_registry.add({
            "document_id": document_id,
            "filename": filename,
            "stored_filename": f"{document_id}.pdf",
            "filepath": str(file_path),
            "pages": result.get("pages", 0),
            "chunks_created": result.get("chunks_created", 0),
            "uploaded_at": result.get("timestamp", _now()),
            "session_id": session_id,
            "file_url": _document_file_url(document_id),
        })
        
        if session_id:
            _session_store.add_document(session_id, document_id, filename, result.get("pages", 0))

        logger.info("Background ingestion completed successfully for %s", document_id)

    except Exception as exc:
        logger.exception("Failed to ingest document %s in background: %s", document_id, exc)
        try:
            from backend.api.db import get_db_connection
            with get_db_connection() as conn:
                conn.execute(
                    "UPDATE documents SET status = 'FAILED', error_message = ? WHERE id = ?",
                    (str(exc), document_id)
                )
                conn.commit()
        except Exception:
            pass


def background_copy_document(
    document_id: str,
    source_document_id: str,
    filename: str,
    session_id: Optional[str],
    file_path: Path
) -> None:
    """Asynchronous background worker to copy existing vector embeddings and populate metadata."""
    try:
        logger.info("Starting background vector copy from %s to %s for %s", source_document_id, document_id, filename)
        from backend.api.db import get_db_connection
        
        # 1. Update SQLite status to 'PROCESSING'
        with get_db_connection() as conn:
            conn.execute("UPDATE documents SET status = 'PROCESSING' WHERE id = ?", (document_id,))
            conn.commit()

        # 2. Get local RAG engine state and trigger vector duplication
        state = _state_or_init()
        total_chunks = state.duplicate_document_vectors(
            source_document_id=source_document_id,
            target_document_id=document_id,
            target_session_id=session_id or "default-session"
        )
        
        # Get page count from source document
        with get_db_connection() as conn:
            source_doc = conn.execute("SELECT total_pages FROM documents WHERE id = ?", (source_document_id,)).fetchone()
            total_pages = source_doc["total_pages"] if source_doc else 0

        # 3. Update SQLite document record to 'COMPLETED'
        with get_db_connection() as conn:
            conn.execute(
                "UPDATE documents SET status = 'COMPLETED', total_pages = ? WHERE id = ?",
                (total_pages, document_id)
            )
            conn.commit()

        # 4. Populate legacy flat-file stores to preserve 100% frontend compatibility
        _document_registry.add({
            "document_id": document_id,
            "filename": filename,
            "stored_filename": f"{document_id}.pdf",
            "filepath": str(file_path),
            "pages": total_pages,
            "chunks_created": total_chunks,
            "uploaded_at": _now(),
            "session_id": session_id,
            "file_url": _document_file_url(document_id),
        })
        
        if session_id:
            _session_store.add_document(session_id, document_id, filename, total_pages)

        logger.info("Background vector duplication completed successfully for %s", document_id)

    except Exception as exc:
        logger.exception("Failed to copy vectors for document %s in background: %s", document_id, exc)
        try:
            from backend.api.db import get_db_connection
            with get_db_connection() as conn:
                conn.execute(
                    "UPDATE documents SET status = 'FAILED', error_message = ? WHERE id = ?",
                    (str(exc), document_id)
                )
                conn.commit()
        except Exception:
            pass


@router.get("/upload/status/{document_id}")
async def get_upload_status(document_id: str) -> dict[str, Any]:
    """Retrieves current processing and indexing status for a document."""
    from backend.api.db import get_db_connection
    try:
        with get_db_connection() as conn:
            doc = conn.execute("SELECT status, error_message, total_pages FROM documents WHERE id = ?", (document_id,)).fetchone()
        
        if not doc:
            item = _document_registry.get(document_id)
            if item:
                return {
                    "status": "COMPLETED",
                    "error_message": None,
                    "total_pages": item.get("pages", 0)
                }
            raise HTTPException(status_code=404, detail="Upload session not found.")
        
        return {
            "status": doc["status"],
            "error_message": doc["error_message"],
            "total_pages": doc["total_pages"]
        }
    except Exception as exc:
        logger.exception("Failed to retrieve upload status: %s", exc)
        if isinstance(exc, HTTPException):
            raise exc
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/session/{session_id}/upload", response_model=UploadResponse)
async def upload_document_to_session(
    session_id: str,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
) -> UploadResponse:
    state = _state_or_init()

    try:
        _session_store.get_session(session_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Session not found")

    if not file.filename:
        raise HTTPException(status_code=400, detail="A file is required")
    filename_lower = file.filename.lower()
    if not (filename_lower.endswith(".pdf") or filename_lower.endswith(".gz") or filename_lower.endswith(".pdf.gz")):
        raise HTTPException(status_code=400, detail="Only PDF and compressed PDF (.gz) files are supported")

    max_size = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    content_length = file.headers.get("content-length")
    if content_length and int(content_length) > max_size:
        raise HTTPException(status_code=413, detail=f"File is too large. Maximum size is {settings.MAX_UPLOAD_SIZE_MB} MB.")

    file_bytes = b""
    chunk_size = 1024 * 1024  # 1 MB chunks
    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        file_bytes += chunk
        if len(file_bytes) > max_size:
            raise HTTPException(status_code=413, detail=f"File is too large. Maximum size is {settings.MAX_UPLOAD_SIZE_MB} MB.")

    file_bytes = _decompress_gzip_if_gzipped(file_bytes)

    md5_hash = hashlib.md5(file_bytes).hexdigest()
    document_id = str(uuid.uuid4())
    safe_name = _safe_filename(file.filename)
    if safe_name.lower().endswith(".gz"):
        safe_name = safe_name[:-3]
    if not safe_name.lower().endswith(".pdf"):
        safe_name = f"{safe_name}.pdf"
    
    stored_name = f"{document_id}_{safe_name}"
    stored_path = settings.UPLOAD_DIR / stored_name
    stored_path.write_bytes(file_bytes)

    # Check SQLite for a duplicate document that was already successfully ingested
    from backend.api.db import get_db_connection
    existing_doc = None
    with get_db_connection() as conn:
        existing_doc = conn.execute(
            "SELECT id, total_pages FROM documents WHERE md5_hash = ? AND status = 'COMPLETED' LIMIT 1",
            (md5_hash,)
        ).fetchone()

    # 1. Update SQLite status to 'PROCESSING'
    with get_db_connection() as conn:
        conn.execute(
            "INSERT INTO documents (id, user_id, session_id, filename, file_path, file_size, status, md5_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (document_id, "default-user", session_id, safe_name, str(stored_path), len(file_bytes), "PROCESSING", md5_hash)
        )
        conn.commit()

    if existing_doc:
        # Deduplication match found! Queue background vector copying.
        background_tasks.add_task(
            background_copy_document,
            document_id,
            existing_doc["id"],
            safe_name,
            session_id,
            stored_path
        )
        logger.info("Enqueued background vector duplication for duplicate PDF upload %s (source doc ID: %s)", safe_name, existing_doc["id"])
        message = "Duplicate PDF detected. Copying existing vector embeddings instantly."
    else:
        # Queue full background ingestion task
        background_tasks.add_task(
            background_ingest_document,
            document_id,
            stored_path,
            safe_name,
            session_id
        )
        logger.info("Enqueued full background ingestion for single-pass uploaded PDF %s", safe_name)
        message = "PDF uploaded successfully. Background ingestion scheduled."

    return UploadResponse(
        status="success",
        document_id=document_id,
        filename=safe_name,
        chunks_created=0,
        pages=0,
        upload_time=_now(),
        message=message,
    )


@router.post("/upload", response_model=UploadResponse)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    session_id: Optional[str] = Form(default=None),
) -> UploadResponse:
    if not session_id:
        session_id = _session_store.create_session()
    return await upload_document_to_session(session_id, background_tasks, file)


@router.post("/upload/initiate", response_model=UploadInitResponse)
async def initiate_upload(payload: UploadInitRequest) -> UploadInitResponse:
    import uuid
    from backend.api.db import get_db_connection
    
    document_id = str(uuid.uuid4())
    safe_name = _safe_filename(payload.filename)
    
    clean_name = safe_name
    if clean_name.lower().endswith(".gz"):
        clean_name = clean_name[:-3]
    if not clean_name.lower().endswith(".pdf"):
        clean_name = f"{clean_name}.pdf"
    
    stored_name = f"{document_id}_{clean_name}"
    stored_path = settings.UPLOAD_DIR / stored_name
    
    with get_db_connection() as conn:
        conn.execute(
            "INSERT INTO documents (id, user_id, session_id, filename, file_path, file_size, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (document_id, payload.user_id, payload.session_id, clean_name, str(stored_path), payload.file_size, "UPLOADING")
        )
        conn.commit()
        
    temp_folder = settings.TEMP_DIR / document_id
    temp_folder.mkdir(parents=True, exist_ok=True)
    
    return UploadInitResponse(
        document_id=document_id,
        chunk_size_limit_mb=settings.MAX_UPLOAD_SIZE_MB,
        message="Resumable upload session initialized."
    )


@router.post("/upload/chunk", response_model=ChunkUploadResponse)
async def upload_chunk(
    document_id: str = Form(...),
    chunk_index: int = Form(...),
    chunk_hash: str = Form(...),
    file: UploadFile = File(...)
) -> ChunkUploadResponse:
    from backend.api.db import get_db_connection
    temp_folder = settings.TEMP_DIR / document_id
    if not temp_folder.exists():
        raise HTTPException(status_code=404, detail="Upload session not initialized")
        
    chunk_data = await file.read()
    
    md5 = hashlib.md5(chunk_data).hexdigest()
    if md5 != chunk_hash:
        raise HTTPException(status_code=400, detail="MD5 Integrity verification failed")
        
    chunk_path = temp_folder / f"{chunk_index:04d}.part"
    chunk_path.write_bytes(chunk_data)
    
    with get_db_connection() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO upload_chunks (document_id, chunk_index, chunk_size, chunk_hash, is_uploaded) VALUES (?, ?, ?, ?, 1)",
            (document_id, chunk_index, len(chunk_data), chunk_hash)
        )
        conn.commit()
        
    return ChunkUploadResponse(
        status="success",
        chunk_index=chunk_index,
        message="Chunk uploaded successfully"
    )


@router.post("/upload/assemble", response_model=AssembleResponse)
async def assemble_file(
    request: AssembleRequest,
    background_tasks: BackgroundTasks
) -> AssembleResponse:
    from backend.api.db import get_db_connection
    with get_db_connection() as conn:
        doc = conn.execute("SELECT * FROM documents WHERE id = ?", (request.document_id,)).fetchone()
        
    if not doc:
        raise HTTPException(status_code=404, detail="Upload session not found")
        
    temp_folder = settings.TEMP_DIR / request.document_id
    parts = sorted(temp_folder.glob("*.part"))
    
    if not parts:
        raise HTTPException(status_code=400, detail="No chunks found for assembly")
        
    uploaded_bytes = b""
    for part in parts:
        uploaded_bytes += part.read_bytes()
        
    actual_hash = hashlib.md5(uploaded_bytes).hexdigest()
    if actual_hash != request.expected_hash:
        raise HTTPException(status_code=400, detail="Assembled PDF fails MD5 hash check")
        
    final_bytes = _decompress_gzip_if_gzipped(uploaded_bytes)
    
    assembled_path = Path(doc["file_path"])
    assembled_path.write_bytes(final_bytes)
    
    for part in parts:
        try:
            part.unlink()
        except Exception:
            pass
    try:
        temp_folder.rmdir()
    except Exception:
        pass
        
    with get_db_connection() as conn:
        conn.execute(
            "UPDATE documents SET status = 'PROCESSING', file_size = ?, md5_hash = ? WHERE id = ?",
            (len(final_bytes), request.expected_hash, request.document_id)
        )
        conn.commit()
        
    background_tasks.add_task(
        background_ingest_document,
        request.document_id,
        assembled_path,
        doc["filename"],
        doc["session_id"]
    )
    
    return AssembleResponse(
        status="success",
        document_id=request.document_id,
        filename=doc["filename"],
        file_path=str(assembled_path),
        message="Chunks assembled and background ingestion enqueued successfully."
    )




@router.post("/session/{session_id}/query", response_model=QueryResponse)
async def query_session(session_id: str, request: QueryRequest) -> QueryResponse:
    state = _state_or_init()
    query = " ".join(request.query.split())
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    try:
        session = _session_store.get_session(session_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        result = state.query(
            query,
            session_id=session_id,
            chat_history=session.messages,
            top_k=request.top_k or settings.TOP_K_RETRIEVAL
        )

        sources = [
            SourceCitation(
                document=source.get("document", "Unknown"),
                page=source.get("page"),
                chunk_index=int(source.get("chunk_index", 0)),
                excerpt=source.get("excerpt"),
                document_id=source.get("document_id"),
                section_title=source.get("section_title"),
                procedure_type=source.get("procedure_type"),
                images=_get_page_images(source.get("document_id"), source.get("page")),
            )
            for source in result.get("sources", [])
        ]

        # Record messages
        _session_store.add_message(session_id, "user", query)
        _session_store.add_message(
            session_id,
            "assistant",
            result["answer"],
            sources=[source.model_dump() for source in sources],
        )

        # Auto-generate title if it's "New Chat"
        updated_session = _session_store.get_session(session_id)
        if updated_session.title == "New Chat" or not updated_session.title:
            words = query.split()
            if len(words) > 5:
                title = " ".join(words[:5]) + "..."
            else:
                title = query
            if len(title) > 40:
                title = title[:37] + "..."
            updated_session.title = title
            _session_store._write_session(updated_session)

        raw_conf = result.get("confidence", 95)
        conf_val = float(raw_conf) / 100.0 if raw_conf > 1.0 else float(raw_conf)

        return QueryResponse(
            answer=result["answer"],
            sources=sources,
            confidence=conf_val,
            query=query,
            session_id=session_id,
            timestamp=result.get("timestamp", _now()),
            retrieval_scores=result.get("retrieval_scores", []),
        )

    except Exception as exc:
        logger.exception("Query pipeline breakdown: %s", exc)
        return QueryResponse(
            answer="A critical error occurred. The query pipeline is currently down. Please contact support.",
            sources=[],
            confidence=0.0,
            query=query,
            session_id=session_id,
            timestamp=_now(),
            retrieval_scores=[]
        )


@router.post("/session/{session_id}/query/stream")
async def query_session_stream(session_id: str, request: QueryRequest) -> StreamingResponse:
    """Streams answer tokens via Server-Sent Events (SSE) and appends final metadata."""
    state = _state_or_init()
    query = " ".join(request.query.split())
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    try:
        session = _session_store.get_session(session_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Session not found")

    async def event_generator():
        try:
            full_answer = ""
            final_metadata = None

            # Stream chunks from RAG Engine
            for chunk in state.query_stream(
                query,
                session_id=session_id,
                chat_history=session.messages,
                top_k=request.top_k or settings.TOP_K_RETRIEVAL
            ):
                if chunk.get("is_metadata"):
                    final_metadata = chunk
                else:
                    token = chunk.get("token", "")
                    full_answer += token
                    yield f"data: {json.dumps({'token': token})}\n\n"

            if final_metadata:
                # Format final citations and metadata
                sources = []
                for src in final_metadata.get("sources", []):
                    sources.append({
                        "document": src.get("document", "Unknown"),
                        "page": src.get("page"),
                        "chunk_index": int(src.get("chunk_index", 0)),
                        "excerpt": src.get("excerpt"),
                        "document_id": src.get("document_id"),
                        "section_title": src.get("section_title"),
                        "procedure_type": src.get("procedure_type"),
                        "images": _get_page_images(src.get("document_id"), src.get("page")),
                    })

                # Record dialogue to session store
                _session_store.add_message(session_id, "user", query)
                _session_store.add_message(
                    session_id,
                    "assistant",
                    final_metadata.get("answer", full_answer),
                    sources=sources,
                )

                # Auto-generate title if it's "New Chat"
                updated_session = _session_store.get_session(session_id)
                if updated_session.title == "New Chat" or not updated_session.title:
                    words = query.split()
                    if len(words) > 5:
                        title = " ".join(words[:5]) + "..."
                    else:
                        title = query
                    if len(title) > 40:
                        title = title[:37] + "..."
                    updated_session.title = title
                    _session_store._write_session(updated_session)

                raw_conf = final_metadata.get("confidence", 95)
                conf_val = float(raw_conf) / 100.0 if raw_conf > 1.0 else float(raw_conf)

                yield f"data: {json.dumps({'sources': sources, 'confidence': conf_val, 'done': True})}\n\n"
            else:
                yield f"data: {json.dumps({'done': True})}\n\n"

        except Exception as exc:
            logger.exception("Streaming generation failure: %s", exc)
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")



@router.post("/query", response_model=QueryResponse)
async def query_documents(request: QueryRequest) -> QueryResponse:
    session_id = request.session_id
    if not session_id:
        session_id = _session_store.create_session()
    return await query_session(session_id, request)


@router.post("/session/{session_id}/rename")
async def rename_session(session_id: str, payload: dict[str, str]) -> dict[str, str]:
    title = payload.get("title", "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="Title cannot be empty")
    try:
        session = _session_store.get_session(session_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Session not found")

    session.title = title
    session.updated_at = _now()
    _session_store._write_session(session)
    return {"status": "renamed", "session_id": session_id, "title": title}


@router.post("/voice-query", response_model=VoiceQueryResponse)
async def voice_query(
    audio: UploadFile = File(...),
    session_id: Optional[str] = Form(default=None),
    top_k: Optional[int] = Form(default=None),
    language: Optional[str] = Form(default=None),
    push_to_talk: bool = Form(default=False),
    safety_mode: bool = Form(default=True),
) -> VoiceQueryResponse:
    """Voice endpoint.

    Expects multipart/form-data with:
    - audio: microphone recording blob (webm/ogg/wav)
    - session_id (optional)
    - top_k (optional)
    - language (optional)
    - push_to_talk (optional)
    - safety_mode (optional)
    """

    if not audio.filename:
        raise HTTPException(status_code=400, detail="Audio file is required")

    session_id = session_id or _session_store.create_session()
    try:
        _session_store.get_session(session_id)
    except FileNotFoundError:
        session_id = _session_store.create_session()

    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio")

    from backend.voice.voice_query_service import VoiceQueryService

    global _voice_service
    if _voice_service is None:
        _voice_service = VoiceQueryService()
    service = _voice_service

    try:
        voice_result = await service.run(
            audio_bytes,
            audio.filename,
            session_id=session_id,
            top_k=top_k,
            language=language,
            push_to_talk=push_to_talk,
            safety_mode=safety_mode,
        )
    except Exception as exc:
        logger.exception("Voice query failed: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to process voice query") from exc

    transcript = " ".join((voice_result.transcript or "").split()).strip()
    if transcript:
        _session_store.add_message(session_id, "user", transcript)

    # Sources come from RAG only; safety intent sets empty sources.
    sources = [
        SourceCitation(
            document=src.get("document", "Unknown"),
            page=src.get("page"),
            chunk_index=int(src.get("chunk_index", 0)),
            excerpt=src.get("excerpt"),
            document_id=src.get("document_id"),
            section_title=src.get("section_title"),
            procedure_type=src.get("procedure_type"),
            images=_get_page_images(src.get("document_id"), src.get("page")),
        )
        for src in (voice_result.sources or [])
    ]

    if voice_result.answer:
        _session_store.add_message(
            session_id,
            "assistant",
            voice_result.answer,
            sources=[s.model_dump() for s in sources],
        )

    return VoiceQueryResponse(
        transcript=transcript,
        answer=voice_result.answer,
        sources=sources,
        session_id=session_id,
        timestamp=_now(),
        language=voice_result.language,
        detected_intent=voice_result.detected_intent,
        tts_audio_b64=voice_result.tts_audio_b64,
    )


@router.get("/document/{document_id}/page/{page_number}/image")
async def get_document_page_image(document_id: str, page_number: int):
    """Render a specific page of a document as a PNG image and return it."""
    from backend.api.db import get_db_connection
    from fastapi.responses import Response
    import fitz
    from pathlib import Path
    
    with get_db_connection() as conn:
        doc = conn.execute("SELECT file_path FROM documents WHERE id = ?", (document_id,)).fetchone()
    
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
        
    file_path = Path(doc["file_path"])
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Document file does not exist on disk.")
        
    try:
        with fitz.open(file_path) as document:
            if page_number < 1 or page_number > len(document):
                raise HTTPException(status_code=400, detail=f"Page number must be between 1 and {len(document)}.")
            page = document.load_page(page_number - 1)
            pix = page.get_pixmap(dpi=150)
            image_bytes = pix.tobytes("png")
            
        return Response(content=image_bytes, media_type="image/png")
    except Exception as exc:
        logger.exception("Failed to render PDF page to image: %s", exc)
        if isinstance(exc, HTTPException):
            raise exc
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/extracted-image/{filename}")
async def get_extracted_image(filename: str):
    """Serve raw images extracted from PDF pages during ingestion."""
    from fastapi.responses import FileResponse
    file_path = settings.DATA_DIR / "extracted_images" / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Image not found.")
    return FileResponse(file_path)

