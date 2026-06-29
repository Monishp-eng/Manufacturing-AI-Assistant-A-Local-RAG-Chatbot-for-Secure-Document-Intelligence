"""EmbeddingBackend service using CPU-optimized ONNX models or PyTorch fallbacks."""

from __future__ import annotations

import logging
import math
import hashlib
from hashlib import sha256
from pathlib import Path
from typing import Any, Optional

try:
    from sentence_transformers import SentenceTransformer
except Exception:
    SentenceTransformer = None

from backend.config import settings
from .helpers import _normalize_for_tokens

logger = logging.getLogger("manufacturing_chatbot.engine")


class EmbeddingBackend:
    """ONNX-Runtime CPU accelerated embeddings with PyTorch fallback."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self.embedding_dim = 384
        self._fallback_mode = False
        self._onnx_mode = False

        # ONNX session and tokenizer references
        self.onnx_session = None
        self.tokenizer = None
        self.model = None

        # 1. Try to load local INT8 quantized ONNX model for CPU acceleration
        backend_dir = Path(__file__).resolve().parent.parent
        onnx_model_path = backend_dir / "data" / "models" / "bge_small_quantized.onnx"

        if onnx_model_path.exists():
            try:
                import os
                import onnxruntime as ort
                from transformers import AutoTokenizer

                logger.info("Initializing CPU-optimized ONNX Runtime Inference Session...")

                # Configure ONNX Runtime to avoid hybrid core (E-core) thrashing on Intel CPU
                opts = ort.SessionOptions()
                opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL

                # Bind to Performance cores (i5-1335U has 2 physical P-cores, hyper-threaded = 4 logical threads)
                opts.intra_op_num_threads = 4
                opts.inter_op_num_threads = 1

                # Configure OpenMP/oneDNN environment variables
                os.environ["OMP_NUM_THREADS"] = "4"
                os.environ["ONNXRUNTIME_ONEDNN_PROVIDER"] = "1"

                # Load Inference Session with CPU provider
                providers = ["CPUExecutionProvider"]
                if "OpenVINOExecutionProvider" in ort.get_available_providers():
                    # Optional: support OpenVINO if user configures it later
                    providers.insert(0, "OpenVINOExecutionProvider")

                self.onnx_session = ort.InferenceSession(
                    str(onnx_model_path), sess_options=opts, providers=providers
                )

                # Load huggingface tokenizer
                logger.info("Loading HuggingFace tokenizer from local cache: %s", self.model_name)
                self.tokenizer = AutoTokenizer.from_pretrained(self.model_name)
                self._onnx_mode = True
                logger.info("ONNX Runtime embedding backend initialized successfully!")
                return
            except Exception as ort_exc:
                logger.warning("Failed to initialize ONNX backend: %s. Falling back to PyTorch.", ort_exc)

        # 2. Fall back to PyTorch SentenceTransformer
        self._load_local_model_fallback()

    def _load_local_model_fallback(self) -> None:
        if self.model is not None or self._fallback_mode:
            return

        logger.info("Initializing fallback local SentenceTransformer model...")
        try:
            import os
            import torch

            # Detect device (GPU vs CPU) and configure PyTorch globally
            if torch.cuda.is_available():
                device = "cuda"
                logger.info("CUDA is available. Setting up embedding backend on GPU.")
                torch.backends.cuda.matmul.allow_tf32 = True
                torch.backends.cudnn.allow_tf32 = True
            else:
                device = "cpu"
                logger.info("CUDA is not available. Setting up embedding backend on CPU.")
                num_cores = os.cpu_count() or 4
                optimal_threads = max(1, min(4, num_cores // 2))
                torch.set_num_threads(optimal_threads)
                logger.info("Configured PyTorch CPU thread count to %d", optimal_threads)

            logger.info("Loading embedding model: %s", self.model_name)
            self.model = SentenceTransformer(self.model_name, device=device)
            self.embedding_dim = self.model.get_sentence_embedding_dimension()
            logger.info("Embedding model ready with dimension %s", self.embedding_dim)
        except Exception as exc:  # pragma: no cover
            logger.warning("Falling back to local hash embeddings: %s", exc)
            self._fallback_mode = True
            self.model = None

    def _hash_embed(self, text: str) -> list[float]:
        vector = [0.0] * self.embedding_dim
        tokens = _normalize_for_tokens(text)
        if not tokens:
            return vector
        for index, token in enumerate(tokens):
            digest = sha256(token.encode("utf-8")).hexdigest()
            slot = int(digest[:8], 16) % self.embedding_dim
            vector[slot] += 1.0
            if index + 1 < len(tokens):
                bigram = f"{token}_{tokens[index + 1]}"
                digest = sha256(bigram.encode("utf-8")).hexdigest()
                slot = int(digest[8:16], 16) % self.embedding_dim
                vector[slot] += 0.5
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]

    def embed_texts(self, texts: list[str], batch_size: Optional[int] = None) -> list[list[float]]:
        """Compute embeddings for a list of texts with an in‑process MD5 cache.
        The cache is stored in the instance attribute ``_cache`` and keyed by the
        MD5 hash of each text. Cached vectors are returned directly, avoiding
        recomputation for duplicate uploads within the same process.
        """
        if not texts:
            return []

        # Initialise cache dict if not present
        if not hasattr(self, "_cache"):
            self._cache: dict[str, list[float]] = {}

        # Prepare result list preserving order
        results: list[list[float] | None] = [None] * len(texts)
        to_compute: list[str] = []
        compute_idx_map: dict[int, int] = {}

        # First pass – check cache
        for i, txt in enumerate(texts):
            txt_hash = hashlib.md5(txt.encode("utf-8")).hexdigest()
            if txt_hash in self._cache:
                results[i] = self._cache[txt_hash]
            else:
                compute_idx_map[len(to_compute)] = i
                to_compute.append(txt)

        # If everything was cached, return early
        if not to_compute:
            return [r for r in results if r is not None]

        # Compute embeddings for uncached texts using existing backend logic
        if self._onnx_mode:
            try:
                import numpy as np
                batch_sz = batch_size or settings.EMBEDDING_BATCH_SIZE
                all_embeds: list[list[float]] = []
                for start in range(0, len(to_compute), batch_sz):
                    batch = to_compute[start : start + batch_sz]
                    encoded = self.tokenizer(
                        batch, padding=True, truncation=True, max_length=512, return_tensors="np"
                    )
                    onnx_inputs = {
                        "input_ids": encoded["input_ids"].astype(np.int64),
                        "attention_mask": encoded["attention_mask"].astype(np.int64),
                    }
                    if "token_type_ids" in encoded:
                        onnx_inputs["token_type_ids"] = encoded["token_type_ids"].astype(np.int64)
                    outputs = self.onnx_session.run(None, onnx_inputs)
                    last_hidden_state = outputs[0]
                    cls_embeddings = last_hidden_state[:, 0, :]
                    norms = np.linalg.norm(cls_embeddings, axis=1, keepdims=True)
                    normalized = cls_embeddings / np.where(norms == 0, 1e-12, norms)
                    all_embeds.extend(normalized.tolist())
                # Map back to original positions and cache
                for batch_pos, vec in enumerate(all_embeds):
                    orig_idx = compute_idx_map[batch_pos]
                    results[orig_idx] = vec
                    txt_hash = hashlib.md5(to_compute[batch_pos].encode("utf-8")).hexdigest()
                    self._cache[txt_hash] = vec
            except Exception as ort_run_exc:
                logger.warning("ONNX Runtime inference failed, falling back: %s", ort_run_exc)
                self._onnx_mode = False
                self._load_local_model_fallback()
                # fall through to fallback handling below
        # Fallback to hash embeddings if in fallback mode
        if self._fallback_mode:
            for batch_pos, txt in enumerate(to_compute):
                vec = self._hash_embed(txt)
                orig_idx = compute_idx_map[batch_pos]
                results[orig_idx] = vec
                txt_hash = hashlib.md5(txt.encode("utf-8")).hexdigest()
                self._cache[txt_hash] = vec
        # Normal path – SentenceTransformer model
        if not self._fallback_mode and not self._onnx_mode:
            batch_sz = batch_size or settings.EMBEDDING_BATCH_SIZE
            embeddings = self.model.encode(
                to_compute,
                batch_size=batch_sz,
                show_progress_bar=False,
                convert_to_tensor=False,
                normalize_embeddings=True,
            )
            if hasattr(embeddings, "tolist"):
                embeddings = embeddings.tolist()
            for batch_pos, vec in enumerate(embeddings):
                orig_idx = compute_idx_map[batch_pos]
                results[orig_idx] = vec
                txt_hash = hashlib.md5(to_compute[batch_pos].encode("utf-8")).hexdigest()
                self._cache[txt_hash] = vec

        # Filter out any None entries (should not happen) and return
        return [r for r in results if r is not None]

    def embed_query(self, query: str) -> list[float]:
        embeddings = self.embed_texts([query])
        return embeddings[0] if embeddings else [0.0] * self.embedding_dim

    def get_model_info(self) -> dict[str, Any]:
        return {
            "model_name": self.model_name,
            "embedding_dimension": self.embedding_dim,
            "fallback_mode": self._fallback_mode,
            "onnx_acceleration": self._onnx_mode,
        }
