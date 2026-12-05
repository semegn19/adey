"""Multilingual local embeddings adapter powered by fastembed."""

import asyncio
import logging
import os
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any

import numpy as np

from app.core.config import get_settings

# Prevent huggingface_hub hf-xet stalls, symlink warnings, and short 10s read timeouts on Windows
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "120")

logger = logging.getLogger(__name__)

_LOCAL_MODEL_DIR = (
    Path(__file__).resolve().parent.parent.parent.parent
    / "storage"
    / "fastembed_models"
    / "paraphrase-multilingual-MiniLM-L12-v2"
)
_MODEL_LOCK = threading.Lock()
_EMBED_MODEL: Any = None
_EMBED_MODEL_NAME: str | None = None
_QUERY_CACHE: OrderedDict[str, list[float]] = OrderedDict()
_CACHE_MAX = 512


def _get_model(model_name: str) -> Any:
    global _EMBED_MODEL, _EMBED_MODEL_NAME
    if _EMBED_MODEL is not None and _EMBED_MODEL_NAME == model_name:
        return _EMBED_MODEL
    with _MODEL_LOCK:
        if _EMBED_MODEL is not None and _EMBED_MODEL_NAME == model_name:
            return _EMBED_MODEL
        from fastembed import TextEmbedding

        if (_LOCAL_MODEL_DIR / "model_optimized.onnx").is_file() and (
            "paraphrase-multilingual-MiniLM-L12-v2" in model_name
        ):
            logger.info("Loading local fastembed model from %s", _LOCAL_MODEL_DIR)
            _EMBED_MODEL = TextEmbedding(
                model_name=model_name,
                specific_model_path=str(_LOCAL_MODEL_DIR),
            )
        else:
            logger.info("Loading fastembed model %s", model_name)
            _EMBED_MODEL = TextEmbedding(model_name=model_name)
        _EMBED_MODEL_NAME = model_name
        return _EMBED_MODEL


def _embed_sync(texts: list[str], model_name: str) -> list[list[float]]:
    model = _get_model(model_name)
    vectors: list[list[float]] = []
    for vec in model.embed([t or "" for t in texts]):
        arr = np.asarray(vec, dtype=np.float32)
        norm = float(np.linalg.norm(arr))
        if norm > 0.0:
            arr = arr / norm
        vectors.append(arr.tolist())
    return vectors


async def embed_texts(
    texts: list[str],
    *,
    model_name: str | None = None,
) -> list[list[float]] | None:
    """Compute L2-normalized multilingual embeddings without blocking the event loop."""
    if not texts:
        return []
    name = model_name or get_settings().RAG_EMBED_MODEL
    try:
        return await asyncio.to_thread(_embed_sync, texts, name)
    except Exception:
        logger.exception("fastembed embedding generation failed")
        return None


async def embed_query(query: str, *, model_name: str | None = None) -> list[float] | None:
    """Embed a single user query with an in-memory LRU cache."""
    cleaned = (query or "").strip()
    if not cleaned:
        return None
    cache_key = cleaned[:250].lower()
    cached = _QUERY_CACHE.get(cache_key)
    if cached is not None:
        _QUERY_CACHE.move_to_end(cache_key)
        return cached

    vecs = await embed_texts([cleaned], model_name=model_name)
    if not vecs or not vecs[0]:
        return None
    vec = vecs[0]
    _QUERY_CACHE[cache_key] = vec
    if len(_QUERY_CACHE) > _CACHE_MAX:
        _QUERY_CACHE.popitem(last=False)
    return vec
