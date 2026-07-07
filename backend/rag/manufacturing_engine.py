"""Local manufacturing RAG engine orchestration module.

Serves as the main orchestrator (LocalRAGEngine) and provides backward-compatible re-exports
for components modularized into helper files.
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional

import chromadb
from rank_bm25 import BM25Okapi

try:
    from sentence_transformers import CrossEncoder
except Exception:
    CrossEncoder = None

from backend.config import settings

# Modularized imports
from .helpers import (
    _classify_text_style,
    _dedupe_sources,
    _document_key,
    _document_label,
    _expand_query,
    _extract_relevant_section,
    _mmr_select,
    _normalize_scores,
    _normalize_text,
    _now,
    _sanitize_query,
    _score_to_confidence,
    _tokenize_for_bm25,
)
from .indexed_chunk import IndexedChunk
from .pdf_processor import SectionAwarePDFProcessor
from .embeddings import EmbeddingBackend
from .responder import GeminiResponder
from .ollama_responder import OllamaResponder

# Backward-compatible re-exports
__all__ = [
    "IndexedChunk",
    "SectionAwarePDFProcessor",
    "EmbeddingBackend",
    "GeminiResponder",
    "LocalRAGEngine",
    "get_engine",
]

logger = logging.getLogger("manufacturing_chatbot.engine")


class LocalRAGEngine:
    """End-to-end ingestion, hybrid retrieval, and answer synthesis."""

    def __init__(self) -> None:
        self.pdf_processor = SectionAwarePDFProcessor()
        self.embedding_backend = EmbeddingBackend(settings.EMBEDDING_MODEL)
        if settings.LLM_PROVIDER == "local":
            self.responder = OllamaResponder(settings.LLM_MODEL_NAME)
        else:
            self.responder = GeminiResponder(settings.GEMINI_API_KEY, settings.GEMINI_MODEL)
        self._reranker_model = None
        self._reranker_loaded = False
        self.client = chromadb.PersistentClient(path=str(settings.CHROMA_DB_PATH))
        self.collection = self.client.get_or_create_collection(
            name=settings.CHROMA_COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
        self.documents: dict[str, IndexedChunk] = {}
        self._bm25_index: Optional[BM25Okapi] = None
        self._bm25_ids: list[str] = []
        self._bm25_session_cache: dict[str, dict[str, Any]] = {}
        self._refresh_cache()

    @property
    def reranker(self):
        if not self._reranker_loaded:
            self._reranker_model = self._load_reranker()
            self._reranker_loaded = True
        return self._reranker_model

    def _load_reranker(self):
        try:
            logger.info("Loading reranker model: %s", settings.RERANKER_MODEL)
            return CrossEncoder(settings.RERANKER_MODEL)
        except Exception as exc:  # pragma: no cover - runtime dependent
            logger.warning("Reranker unavailable, will use hybrid scoring only: %s", exc)
            return None

    def _chunk_document_key(self, chunk: IndexedChunk) -> str:
        return _document_key(chunk.metadata)

    def _chunk_document_label(self, chunk: IndexedChunk) -> str:
        return _document_label(chunk.metadata)

    def _query_style(self, query: str, candidate_documents: Optional[list[dict[str, Any]]] = None) -> str:
        query_style = _classify_text_style(query)
        if query_style != "general":
            return query_style

        if candidate_documents:
            document_text = " ".join(
                " ".join(
                    str(value)
                    for value in [
                        document.get("document_name"),
                        document.get("section_title"),
                        document.get("procedure_type"),
                    ]
                    if value
                )
                for document in candidate_documents
            )
            document_style = _classify_text_style(document_text)
            if document_style != "general":
                return document_style

        return "general"

    def _group_candidates_by_document(self, query: str, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        grouped: dict[str, dict[str, Any]] = {}
        query_tokens = set(_tokenize_for_bm25(query))

        for candidate in candidates:
            chunk = candidate["chunk"]
            metadata = chunk.metadata
            document_key = self._chunk_document_key(chunk)
            group = grouped.setdefault(
                document_key,
                {
                    "document_key": document_key,
                    "document_id": metadata.get("document_id"),
                    "document_name": self._chunk_document_label(chunk),
                    "document_style": _classify_text_style(
                        f"{metadata.get('document_name', '')} {metadata.get('section_title', '')} {metadata.get('procedure_type', '')}"
                    ),
                    "candidates": [],
                },
            )
            group["candidates"].append(candidate)

        grouped_documents: list[dict[str, Any]] = []
        for group in grouped.values():
            group_candidates = sorted(group["candidates"], key=lambda item: item["combined_score"], reverse=True)
            group["candidates"] = group_candidates
            top_scores = [float(item["combined_score"]) for item in group_candidates[:3]]
            top_score = top_scores[0] if top_scores else 0.0
            avg_top_score = sum(top_scores) / len(top_scores) if top_scores else 0.0

            doc_tokens = set(_tokenize_for_bm25(group["document_name"]))
            doc_tokens.update(_tokenize_for_bm25(group["candidates"][0]["chunk"].section_title if group["candidates"] else ""))
            doc_tokens.update(_tokenize_for_bm25(group["candidates"][0]["chunk"].procedure_type if group["candidates"] else ""))
            overlap_bonus = min(0.2, len(query_tokens & doc_tokens) * 0.05)

            style_bonus = 0.0
            query_style = self._query_style(query)
            if query_style != "general" and group["document_style"] == query_style:
                style_bonus = 0.18
            elif query_style != "general" and group["document_style"] != query_style:
                style_bonus = -0.06

            document_score = round(
                float((top_score * 0.62) + (avg_top_score * 0.28) + overlap_bonus + style_bonus),
                4,
            )

            group["top_score"] = round(float(top_score), 4)
            group["avg_top_score"] = round(float(avg_top_score), 4)
            group["document_score"] = document_score
            grouped_documents.append(group)

        grouped_documents.sort(key=lambda item: item["document_score"], reverse=True)
        logger.debug(
            "Document-ranked candidates: %s",
            [
                {
                    "document_name": item["document_name"],
                    "document_style": item["document_style"],
                    "document_score": item["document_score"],
                    "top_score": item["top_score"],
                    "candidate_count": len(item["candidates"]),
                }
                for item in grouped_documents
            ],
        )
        return grouped_documents

    def _is_dominant_document(self, document_groups: list[dict[str, Any]]) -> bool:
        if not document_groups:
            return False

        top_group = document_groups[0]
        top_score = float(top_group["document_score"])
        if top_score < max(settings.RETRIEVAL_SCORE_THRESHOLD, 0.25):
            return False

        if len(document_groups) == 1:
            return True

        second_score = float(document_groups[1]["document_score"])
        if top_score >= 0.55 and (top_score - second_score) >= 0.18:
            return True
        if second_score > 0 and top_score >= (second_score * 1.4):
            return True
        return False

    def _select_candidate_chunks(
        self,
        query: str,
        document_groups: list[dict[str, Any]],
        final_top_k: int,
    ) -> list[dict[str, Any]]:
        if not document_groups:
            return []

        selected_documents = document_groups[:1] if self._is_dominant_document(document_groups) else document_groups[:2]
        selected_context: list[dict[str, Any]] = []
        query_style = self._query_style(query, selected_documents)

        for document_index, document_group in enumerate(selected_documents):
            candidates = document_group["candidates"]
            if not candidates:
                continue

            top_candidate_score = float(candidates[0]["combined_score"])
            document_floor = max(
                settings.RETRIEVAL_SCORE_THRESHOLD,
                float(document_group["document_score"]) * 0.58,
                top_candidate_score * 0.65,
            )

            per_document_cap = final_top_k if len(selected_documents) == 1 else max(1, min(3, final_top_k - document_index))
            kept = 0
            for candidate in candidates:
                combined_score = float(candidate["combined_score"])
                if combined_score < document_floor:
                    continue
                if kept >= per_document_cap:
                    break
                chunk = candidate["chunk"]
                excerpt = _extract_relevant_section(query, chunk.content)
                selected_context.append(
                    {
                        "content": excerpt,
                        "metadata": chunk.metadata,
                        "score": combined_score,
                        "document_score": float(document_group["document_score"]),
                        "document_style": document_group["document_style"],
                        "response_style": query_style,
                    }
                )
                kept += 1

            if kept == 0:
                top_candidate = candidates[0]
                chunk = top_candidate["chunk"]
                selected_context.append(
                    {
                        "content": _extract_relevant_section(query, chunk.content),
                        "metadata": chunk.metadata,
                        "score": float(top_candidate["combined_score"]),
                        "document_score": float(document_group["document_score"]),
                        "document_style": document_group["document_style"],
                        "response_style": query_style,
                    }
                )

        selected_context.sort(key=lambda item: item["score"], reverse=True)
        return selected_context[:final_top_k]

    def _refresh_cache(self) -> None:
        self._bm25_session_cache = {}
        try:
            results = self.collection.get(include=["documents", "metadatas"])
        except Exception as exc:
            logger.warning("Could not refresh retrieval cache: %s", exc)
            results = {"documents": [], "metadatas": [], "ids": []}

        documents = results.get("documents", []) or []
        metadatas = results.get("metadatas", []) or []
        ids = results.get("ids", []) or []

        self.documents = {}
        tokenized_docs: list[list[str]] = []
        self._bm25_ids = []

        for chunk_id, document, metadata in zip(ids, documents, metadatas):
            metadata = dict(metadata or {})
            metadata.setdefault("chunk_id", chunk_id)
            metadata.setdefault("document_name", "Unknown")
            metadata.setdefault("section_title", "General")
            metadata.setdefault("page_number", 1)
            metadata.setdefault("procedure_type", "general")
            indexed_chunk = IndexedChunk(
                chunk_id=chunk_id,
                document_name=metadata.get("document_name", "Unknown"),
                section_title=metadata.get("section_title", "General"),
                page_number=int(metadata.get("page_number", 1)),
                procedure_type=metadata.get("procedure_type", "general"),
                content=document,
                section_text=document,
                bm25_text=f"{metadata.get('section_title', '')} {metadata.get('procedure_type', '')} {metadata.get('document_name', '')} {document}",
                metadata=metadata,
            )
            self.documents[chunk_id] = indexed_chunk
            self._bm25_ids.append(chunk_id)
            tokenized_docs.append(_tokenize_for_bm25(indexed_chunk.bm25_text))

        self._bm25_index = BM25Okapi(tokenized_docs) if tokenized_docs else None

    def ingest_document(
        self,
        pdf_path: Path | str,
        original_filename: Optional[str] = None,
        session_id: Optional[str] = None,
        document_id: Optional[str] = None,
    ) -> dict[str, Any]:
        path = Path(pdf_path)
        document_name = original_filename or path.name
        logger.info("Ingesting document for session %s: %s", session_id, document_name)

        chunks, total_pages, pages = self.pdf_processor.build_indexed_chunks(path, document_name)
        if not chunks:
            raise ValueError("No readable content found in the uploaded PDF")

        # Extract and save raw raster images from PDF pages
        try:
            import fitz
            extracted_images_dir = settings.DATA_DIR / "extracted_images"
            extracted_images_dir.mkdir(parents=True, exist_ok=True)
            with fitz.open(path) as doc:
                for page_number, page in enumerate(doc, start=1):
                    image_list = page.get_images(full=True)
                    for img_idx, img in enumerate(image_list):
                        xref = img[0]
                        base_image = doc.extract_image(xref)
                        image_bytes = base_image["image"]
                        ext = base_image["ext"]
                        if document_id:
                            filename = f"{document_id}_{page_number}_{img_idx}.{ext}"
                            (extracted_images_dir / filename).write_bytes(image_bytes)
        except Exception as img_exc:
            logger.warning("Failed to extract page images during ingestion: %s", img_exc)

        for chunk in chunks:
            if session_id:
                chunk.metadata["session_id"] = session_id
            if document_id:
                chunk.metadata["document_id"] = document_id

        documents = [f"{chunk.section_title}\n{chunk.content}" for chunk in chunks]

        # Batch embedding generation to report granular progress and avoid CPU locks
        embeddings = []
        batch_size = settings.EMBEDDING_BATCH_SIZE
        total_chunks = len(documents)

        for i in range(0, total_chunks, batch_size):
            batch_docs = documents[i : i + batch_size]
            batch_embeddings = self.embedding_backend.embed_texts(batch_docs, batch_size=batch_size)
            embeddings.extend(batch_embeddings)

            if document_id:
                try:
                    from backend.api.db import get_db_connection
                    progress_text = f"PROCESSING: Embedded {min(i + batch_size, total_chunks)} of {total_chunks} chunks"
                    with get_db_connection() as conn:
                        conn.execute(
                            "UPDATE documents SET status = ? WHERE id = ?",
                            (progress_text, document_id)
                        )
                        conn.commit()
                except Exception as db_exc:
                    logger.warning("Failed to update batch progress in DB: %s", db_exc)

        metadatas = [chunk.metadata for chunk in chunks]
        ids = [chunk.chunk_id for chunk in chunks]

        # Bulk insert to ChromaDB in batches of 256 to avoid lock/index bottlenecks
        chroma_batch_size = 256
        for idx in range(0, total_chunks, chroma_batch_size):
            end_idx = min(idx + chroma_batch_size, total_chunks)
            self.collection.upsert(
                ids=ids[idx:end_idx],
                documents=documents[idx:end_idx],
                metadatas=metadatas[idx:end_idx],
                embeddings=embeddings[idx:end_idx]
            )
        self._refresh_cache()

        result = {
            "status": "success",
            "document": document_name,
            "chunks_created": len(chunks),
            "pages": total_pages,
            "timestamp": _now(),
            "extracted_pages": pages,
        }
        logger.info("Document ingested successfully: %s", result)
        return result

    def duplicate_document_vectors(self, source_document_id: str, target_document_id: str, target_session_id: str) -> int:
        """Fetch and copy existing vectors in ChromaDB to bypass parsing and embedding for duplicate uploads."""
        try:
            logger.info("Duplicating vectors from document %s to %s for session %s", source_document_id, target_document_id, target_session_id)
            results = self.collection.get(
                where={"document_id": source_document_id},
                include=["embeddings", "documents", "metadatas"]
            )
            documents = results.get("documents") or []
            metadatas = results.get("metadatas") or []
            embeddings = results.get("embeddings") or []
            
            if not documents:
                logger.warning("No vectors found to duplicate for document ID: %s", source_document_id)
                return 0
                
            new_ids = []
            new_metadatas = []
            new_documents = []
            new_embeddings = []
            
            import uuid
            for doc, meta, emb in zip(documents, metadatas, embeddings):
                new_chunk_id = str(uuid.uuid4())[:24]
                new_meta = dict(meta)
                new_meta["document_id"] = target_document_id
                new_meta["session_id"] = target_session_id
                new_meta["chunk_id"] = new_chunk_id
                
                new_ids.append(new_chunk_id)
                new_metadatas.append(new_meta)
                new_documents.append(doc)
                new_embeddings.append(emb)
                
            total_chunks = len(new_ids)
            chroma_batch_size = 256
            for idx in range(0, total_chunks, chroma_batch_size):
                end_idx = min(idx + chroma_batch_size, total_chunks)
                self.collection.upsert(
                    ids=new_ids[idx:end_idx],
                    documents=new_documents[idx:end_idx],
                    metadatas=new_metadatas[idx:end_idx],
                    embeddings=new_embeddings[idx:end_idx]
                )
                
            self._refresh_cache()
            logger.info("Successfully duplicated %d vectors to %s", total_chunks, target_document_id)
            return total_chunks
        except Exception as exc:
            logger.exception("Failed to duplicate vectors for document %s: %s", source_document_id, exc)
            raise

    def _semantic_search(self, query_variants: list[str], top_k: int, session_id: Optional[str] = None) -> dict[str, float]:
        scores: dict[str, float] = defaultdict(float)
        if not self.documents:
            return scores

        for variant in query_variants:
            try:
                query_embedding = self.embedding_backend.embed_query(variant)
                # Fetch more candidates for MMR to select from
                n_results = min(top_k * 2, max(len(self.documents), 1))
                results = self.collection.query(
                    query_embeddings=[query_embedding],
                    n_results=n_results,
                    where={"session_id": session_id} if session_id else None,
                    include=["documents", "metadatas", "distances", "embeddings"],
                )
            except Exception as exc:
                logger.exception("Semantic search failed for variant '%s': %s", variant, exc)
                continue

            result_ids = results.get("ids", [[]])[0] if results.get("ids") else []
            distances = results.get("distances", [[]])[0] if results.get("distances") else []
            embeddings = results.get("embeddings", [[]])[0] if results.get("embeddings") else []

            # Prepare list for MMR selection
            candidates_for_mmr = []
            candidate_embeddings = []
            for chunk_id, dist, emb in zip(result_ids, distances, embeddings):
                similarity = max(0.0, 1.0 - float(dist))
                candidates_for_mmr.append({
                    "chunk_id": chunk_id,
                    "similarity": similarity
                })
                candidate_embeddings.append(emb)

            # Apply MMR selection to filter down to top_k
            selected_candidates = _mmr_select(
                query_embedding=query_embedding,
                candidate_embeddings=candidate_embeddings,
                candidates=candidates_for_mmr,
                top_k=min(top_k, len(candidates_for_mmr)),
                lambda_param=0.6  # Standard lambda for MMR
            )

            for cand in selected_candidates:
                chunk_id = cand["chunk_id"]
                similarity = cand["similarity"]
                scores[chunk_id] = max(scores[chunk_id], similarity)

        return scores

    def _bm25_search(self, query_variants: list[str], top_k: int, session_id: Optional[str] = None) -> dict[str, float]:
        cache_key = session_id or "__global__"
        if cache_key in self._bm25_session_cache:
            cache_entry = self._bm25_session_cache[cache_key]
            bm25_index = cache_entry["index"]
            bm25_ids = cache_entry["ids"]
        else:
            session_chunks = [
                chunk for chunk in self.documents.values()
                if not session_id or chunk.metadata.get("session_id") == session_id
            ]
            if not session_chunks:
                return {}

            tokenized_docs = [_tokenize_for_bm25(chunk.bm25_text) for chunk in session_chunks]
            bm25_ids = [chunk.chunk_id for chunk in session_chunks]
            bm25_index = BM25Okapi(tokenized_docs) if tokenized_docs else None

            self._bm25_session_cache[cache_key] = {
                "index": bm25_index,
                "ids": bm25_ids
            }

        if not bm25_index:
            return {}

        scores: dict[str, float] = defaultdict(float)
        for variant in query_variants:
            tokenized_query = _tokenize_for_bm25(variant)
            if not tokenized_query:
                continue
            raw_scores = bm25_index.get_scores(tokenized_query)
            for index, raw_score in enumerate(raw_scores):
                if raw_score <= 0:
                    continue
                chunk_id = bm25_ids[index]
                scores[chunk_id] = max(scores[chunk_id], float(raw_score))

        return scores

    def _metadata_boost(self, query: str, indexed_chunk: IndexedChunk) -> float:
        query_tokens = set(_tokenize_for_bm25(query))
        title_tokens = set(_tokenize_for_bm25(indexed_chunk.section_title))
        procedure_tokens = set(_tokenize_for_bm25(indexed_chunk.procedure_type))
        doc_tokens = set(_tokenize_for_bm25(indexed_chunk.document_name))
        content_tokens = set(_tokenize_for_bm25(indexed_chunk.bm25_text))

        overlap = len(query_tokens & (title_tokens | procedure_tokens | doc_tokens))
        boost = min(0.25, overlap * 0.05)

        lowered_query = query.lower()
        lowered_title = indexed_chunk.section_title.lower()
        lowered_procedure = indexed_chunk.procedure_type.lower()

        if lowered_procedure != "general" and lowered_procedure in lowered_query:
            boost += 0.18
        if lowered_title and lowered_title in lowered_query:
            boost += 0.22

        if any(term in lowered_query for term in ["shutdown", "startup", "maintenance", "ppe", "safety", "changeover"]):
            if indexed_chunk.procedure_type in ["shutdown", "startup", "maintenance", "ppe", "safety", "changeover"]:
                boost += 0.15

        if any(token in content_tokens for token in query_tokens):
            boost += 0.05

        if re.search(r"\bcnc\b", lowered_query) and "cnc" in _tokenize_for_bm25(indexed_chunk.content):
            boost += 0.12

        return min(0.45, boost)

    def _build_candidates(self, query: str, top_k_initial: int, session_id: Optional[str] = None) -> list[dict[str, Any]]:
        query_variants = _expand_query(query)
        logger.debug("Query variants for '%s' (session: %s): %s", query, session_id, query_variants)

        try:
            semantic_scores = self._semantic_search(query_variants, top_k_initial, session_id=session_id)
        except Exception as sem_exc:
            logger.exception("Semantic search encountered an error: %s", sem_exc)
            semantic_scores = {}

        try:
            bm25_scores = self._bm25_search(query_variants, top_k_initial, session_id=session_id)
        except Exception as bm_exc:
            logger.exception("BM25 search encountered an error: %s", bm_exc)
            bm25_scores = {}

        semantic_values = list(semantic_scores.values())
        bm25_values = list(bm25_scores.values())
        normalized_semantic = _normalize_scores(semantic_values)
        normalized_bm25 = _normalize_scores(bm25_values)

        semantic_lookup = dict(zip(semantic_scores.keys(), normalized_semantic))
        bm25_lookup = dict(zip(bm25_scores.keys(), normalized_bm25))

        combined: dict[str, dict[str, Any]] = {}
        candidate_ids = set(semantic_scores) | set(bm25_scores)

        for chunk_id in candidate_ids:
            chunk = self.documents.get(chunk_id)
            if not chunk:
                continue
            semantic_score = semantic_lookup.get(chunk_id, 0.0)
            bm25_score = bm25_lookup.get(chunk_id, 0.0)
            boost = self._metadata_boost(query, chunk)
            combined_score = (
                settings.SEMANTIC_WEIGHT * semantic_score
                + settings.BM25_WEIGHT * bm25_score
                + boost
            )
            combined[chunk_id] = {
                "chunk": chunk,
                "semantic_score": round(float(semantic_score), 4),
                "bm25_score": round(float(bm25_score), 4),
                "metadata_boost": round(float(boost), 4),
                "combined_score": round(float(combined_score), 4),
            }

        ranked = sorted(combined.values(), key=lambda item: item["combined_score"], reverse=True)
        logger.debug(
            "Retrieved candidate chunks: %s",
            [
                {
                    "chunk_id": item["chunk"].chunk_id,
                    "section_title": item["chunk"].section_title,
                    "procedure_type": item["chunk"].procedure_type,
                    "semantic_score": item["semantic_score"],
                    "bm25_score": item["bm25_score"],
                    "metadata_boost": item["metadata_boost"],
                    "combined_score": item["combined_score"],
                }
                for item in ranked[:top_k_initial]
            ],
        )
        return ranked[:top_k_initial]

    def _rerank(self, query: str, candidates: list[dict[str, Any]], top_k: int) -> list[dict[str, Any]]:
        if not candidates:
            return []

        if self.reranker is None:
            return candidates[:top_k]

        pairs = [
            [query, f"{candidate['chunk'].section_title}\n{candidate['chunk'].content}"]
            for candidate in candidates
        ]

        try:
            scores = self.reranker.predict(pairs)
            if hasattr(scores, "tolist"):
                scores = scores.tolist()
        except Exception as exc:
            logger.exception("Reranker failure: %s", exc)
            return candidates[:top_k]

        reranked: list[dict[str, Any]] = []
        for candidate, rerank_score in zip(candidates, scores):
            updated = dict(candidate)
            updated["reranker_score"] = round(float(rerank_score), 4)
            updated["combined_score"] = round(
                float(candidate["combined_score"]) * 0.55 + float(rerank_score) * 0.45,
                4,
            )
            reranked.append(updated)

        reranked.sort(key=lambda item: item["combined_score"], reverse=True)
        logger.debug(
            "Reranker scores: %s",
            [
                {
                    "chunk_id": item["chunk"].chunk_id,
                    "section_title": item["chunk"].section_title,
                    "reranker_score": item.get("reranker_score", 0.0),
                    "final_score": item["combined_score"],
                }
                for item in reranked[:top_k]
            ],
        )
        return reranked[:top_k]

    def _has_strong_match(self, query: str, candidates: list[dict[str, Any]]) -> bool:
        if not candidates:
            return False

        top = candidates[0]
        top_score = float(top["combined_score"])
        query_tokens = set(_tokenize_for_bm25(query))
        chunk = top["chunk"]
        title_tokens = set(_tokenize_for_bm25(chunk.section_title))
        procedure_tokens = set(_tokenize_for_bm25(chunk.procedure_type))
        content_tokens = set(_tokenize_for_bm25(chunk.content))

        overlap = len(query_tokens & (title_tokens | procedure_tokens | content_tokens))
        if top_score >= settings.RETRIEVAL_SCORE_THRESHOLD:
            return True
        if overlap >= 2 and top_score >= max(0.15, settings.RETRIEVAL_SCORE_THRESHOLD * 0.75):
            return True
        return False

    def query(self, query: str, session_id: Optional[str] = None, chat_history: Optional[list[Any]] = None, top_k: Optional[int] = None) -> dict[str, Any]:
        cleaned_query = _normalize_text(query)
        if not cleaned_query:
            return {
                "answer": "No relevant information found.",
                "sources": [],
                "query": query,
                "timestamp": _now(),
                "retrieval_scores": [],
                "context_chunks": [],
                "confidence": 0,
            }

        initial_top_k = settings.TOP_K_INITIAL_RETRIEVAL
        final_top_k = top_k or settings.TOP_K_RETRIEVAL

        candidates = self._build_candidates(cleaned_query, initial_top_k, session_id=session_id)
        if not candidates:
            logger.debug("No retrieval candidates found for query '%s' in session '%s'", cleaned_query, session_id)
            return {
                "answer": "No relevant information found.",
                "sources": [],
                "query": cleaned_query,
                "timestamp": _now(),
                "retrieval_scores": [],
                "context_chunks": [],
                "confidence": 0,
            }

        document_groups = self._group_candidates_by_document(cleaned_query, candidates)
        if not document_groups:
            logger.debug("No document groups found for query '%s' in session '%s'", cleaned_query, session_id)
            return {
                "answer": "No relevant information found.",
                "sources": [],
                "query": cleaned_query,
                "timestamp": _now(),
                "retrieval_scores": [],
                "context_chunks": [],
                "confidence": 0,
            }

        selected_context = self._select_candidate_chunks(cleaned_query, document_groups, final_top_k)

        # Metadata query boosting: if the user asks about the author, project title, creator, or who did it,
        # we explicitly inject page 1 chunks from this session to ensure cover page metadata is present.
        lowered_query = cleaned_query.lower()
        is_metadata_query = any(term in lowered_query for term in [
            "who", "author", "creator", "title", "done by", "created by", "written by", 
            "submitted by", "prepared by", "report on", "project name", "who done"
        ])
        if is_metadata_query:
            p1_chunks = [
                doc for doc in self.documents.values()
                if doc.page_number == 1 and (not session_id or doc.metadata.get("session_id") == session_id)
            ]
            existing_p1_ids = {ctx["metadata"].get("chunk_id") for ctx in selected_context if int(ctx["metadata"].get("page_number", 0)) == 1}
            for doc in p1_chunks:
                if doc.chunk_id not in existing_p1_ids:
                    selected_context.append({
                        "content": doc.content,
                        "metadata": doc.metadata,
                        "score": 0.9,  # High score to ensure inclusion
                        "document_score": 0.9,
                        "document_style": "general",
                        "response_style": "general",
                    })

        retrieval_scores = [float(ctx["score"]) for ctx in selected_context]

        logger.debug(
            "Final selected context: %s",
            [
                {
                    "chunk_id": ctx["metadata"]["chunk_id"],
                    "document_name": ctx["metadata"]["document_name"],
                    "section_title": ctx["metadata"]["section_title"],
                    "page_number": ctx["metadata"]["page_number"],
                    "procedure_type": ctx["metadata"]["procedure_type"],
                    "score": ctx["score"],
                }
                for ctx in selected_context
            ],
        )

        if not selected_context:
            return {
                "answer": "No relevant information found.",
                "sources": [],
                "query": cleaned_query,
                "timestamp": _now(),
                "retrieval_scores": [],
                "context_chunks": [],
                "confidence": 0,
            }

        top_confidence = _score_to_confidence(max(retrieval_scores or [0.0]))
        response_style = self._query_style(cleaned_query, document_groups)

        # Convert histories to dictionary format
        history_dicts = []
        if chat_history:
            for msg in chat_history:
                if hasattr(msg, "model_dump"):
                    history_dicts.append(msg.model_dump())
                elif isinstance(msg, dict):
                    history_dicts.append(msg)
                else:
                    history_dicts.append({
                        "role": getattr(msg, "role", "user"),
                        "content": getattr(msg, "content", "")
                    })

        answer = self.responder.generate(
            cleaned_query,
            selected_context,
            top_confidence,
            chat_history=history_dicts,
            response_style=response_style,
        )

        if answer.strip() == "No relevant information found." or answer.strip() == "I could not find this information in the uploaded documents.":
            return {
                "answer": "No relevant information found.",
                "sources": [],
                "query": cleaned_query,
                "timestamp": _now(),
                "retrieval_scores": retrieval_scores,
                "context_chunks": selected_context,
                "confidence": 0,
            }

        sources = [
            {
                "document": ctx["metadata"]["document_name"],
                "page": ctx["metadata"]["page_number"],
                "chunk_index": idx,
                "excerpt": ctx["content"][:240],
                "section_title": ctx["metadata"]["section_title"],
                "procedure_type": ctx["metadata"]["procedure_type"],
                "document_id": ctx["metadata"].get("document_id"),
            }
            for idx, ctx in enumerate(selected_context, start=1)
        ]
        sources = _dedupe_sources(sources)

        return {
            "answer": answer,
            "sources": sources,
            "query": cleaned_query,
            "timestamp": _now(),
            "retrieval_scores": retrieval_scores,
            "context_chunks": selected_context,
            "confidence": top_confidence,
        }

    def query_stream(self, query: str, session_id: Optional[str] = None, chat_history: Optional[list[Any]] = None, top_k: Optional[int] = None):
        """Generates real-time answer token chunks and final metadata via a generator."""
        cleaned_query = _normalize_text(query)
        if not cleaned_query:
            yield {
                "answer": "No relevant information found.",
                "sources": [],
                "confidence": 0,
                "is_metadata": True
            }
            return

        initial_top_k = settings.TOP_K_INITIAL_RETRIEVAL
        final_top_k = top_k or settings.TOP_K_RETRIEVAL

        candidates = self._build_candidates(cleaned_query, initial_top_k, session_id=session_id)
        if not candidates:
            yield {
                "answer": "No relevant information found.",
                "sources": [],
                "confidence": 0,
                "is_metadata": True
            }
            return

        document_groups = self._group_candidates_by_document(cleaned_query, candidates)
        if not document_groups:
            yield {
                "answer": "No relevant information found.",
                "sources": [],
                "confidence": 0,
                "is_metadata": True
            }
            return

        selected_context = self._select_candidate_chunks(cleaned_query, document_groups, final_top_k)
        retrieval_scores = [float(ctx["score"]) for ctx in selected_context]

        if not selected_context:
            yield {
                "answer": "No relevant information found.",
                "sources": [],
                "confidence": 0,
                "is_metadata": True
            }
            return

        top_confidence = _score_to_confidence(max(retrieval_scores or [0.0]))
        response_style = self._query_style(cleaned_query, document_groups)

        history_dicts = []
        if chat_history:
            for msg in chat_history:
                if hasattr(msg, "model_dump"):
                    history_dicts.append(msg.model_dump())
                elif isinstance(msg, dict):
                    history_dicts.append(msg)
                else:
                    history_dicts.append({
                        "role": getattr(msg, "role", "user"),
                        "content": getattr(msg, "content", "")
                    })

        full_answer = []
        for token in self.responder.generate_stream(
            cleaned_query,
            selected_context,
            top_confidence,
            chat_history=history_dicts,
            response_style=response_style,
        ):
            full_answer.append(token)
            yield {
                "token": token,
                "is_metadata": False
            }

        complete_answer = "".join(full_answer)
        if complete_answer.strip() == "No relevant information found." or complete_answer.strip() == "I could not find this information in the uploaded documents.":
            yield {
                "answer": "No relevant information found.",
                "sources": [],
                "confidence": 0,
                "is_metadata": True
            }
            return

        sources = [
            {
                "document": ctx["metadata"]["document_name"],
                "page": ctx["metadata"]["page_number"],
                "chunk_index": idx,
                "excerpt": ctx["content"][:240],
                "section_title": ctx["metadata"]["section_title"],
                "procedure_type": ctx["metadata"]["procedure_type"],
                "document_id": ctx["metadata"].get("document_id"),
            }
            for idx, ctx in enumerate(selected_context, start=1)
        ]
        sources = _dedupe_sources(sources)

        yield {
            "answer": complete_answer,
            "sources": sources,
            "confidence": top_confidence,
            "is_metadata": True,
            "retrieval_scores": retrieval_scores,
            "context_chunks": selected_context,
        }

    def get_pipeline_info(self) -> dict[str, Any]:
        return {
            "embeddings_model": self.embedding_backend.get_model_info(),
            "llm_model": {
                "provider": settings.LLM_PROVIDER,
                "model": settings.LLM_MODEL_NAME if settings.LLM_PROVIDER == "local" else settings.GEMINI_MODEL,
                "available": self.responder.available,
                "timeout_seconds": settings.GEMINI_TIMEOUT_SECONDS,
                "max_retries": settings.GEMINI_MAX_RETRIES,
            },
            "vector_store_stats": {
                "collection_name": settings.CHROMA_COLLECTION_NAME,
                "document_count": len(self.documents),
                "persist_directory": str(settings.CHROMA_DB_PATH),
            },
            "reranking_enabled": self.reranker is not None,
            "hybrid_search_enabled": True,
            "chunk_size": settings.CHUNK_SIZE,
            "chunk_overlap": settings.CHUNK_OVERLAP,
            "top_k_retrieval": settings.TOP_K_RETRIEVAL,
            "top_k_initial_retrieval": settings.TOP_K_INITIAL_RETRIEVAL,
            "semantic_weight": settings.SEMANTIC_WEIGHT,
            "bm25_weight": settings.BM25_WEIGHT,
        }


_ENGINE: Optional[LocalRAGEngine] = None


def get_engine() -> LocalRAGEngine:
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = LocalRAGEngine()
    return _ENGINE
