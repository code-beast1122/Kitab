"""fastembed wrapper: turns text into vectors. Runs locally, on CPU."""

import os

from fastembed import TextEmbedding

# Why not bge-small-en-v1.5, the newer model?
#
# fastembed serves v1.5 only as an INT8-quantized graph. Quantized models are
# fast on CPUs with VNNI instructions and slow on CPUs without them, because
# onnxruntime cannot fuse the quantize/dequantize pairs and falls back to
# unpacking every matmul back to float. On a 2017 laptop that measured
# 628 ms per chunk against 68 ms for this plain float model -- a 9x penalty
# for the "optimized" one, with no batching gain at all.
#
# v1 scores a shade below v1.5 on retrieval benchmarks. Nine minutes of a
# user's life per textbook is the more expensive number.
MODEL_NAME = "BAAI/bge-small-en"        # 384 dimensions, ~130MB, float32

_model: TextEmbedding | None = None   # singleton so the model loads only once


def get_model() -> TextEmbedding:
    """Load the model on first use (first run also downloads it)."""
    global _model
    if _model is None:
        print(f"[Kitab] Loading embedding model: {MODEL_NAME}")
        _model = TextEmbedding(model_name=MODEL_NAME)
    return _model


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed many texts at once - batching is much faster than one by one."""
    if not texts:
        return []
    return [list(e) for e in get_model().embed(texts)]


def embed_one(text: str) -> list[float]:
    return embed_texts([text])[0]


def cache_status() -> dict:
    """Report whether the local embedding model is loaded or cached on disk."""
    cached = False
    try:
        from fastembed.common.utils import define_cache_dir
        cache_dir = define_cache_dir()
        if os.path.isdir(cache_dir):
            slug = MODEL_NAME.split("/")[-1].lower()
            cached = any(slug in entry.lower() for entry in os.listdir(cache_dir))
    except Exception:                                       # noqa: BLE001
        cached = False
    return {
        "model": MODEL_NAME,
        "loaded": _model is not None,
        "cached": cached,
    }
