"""
Storing vectors in SQLite and running similarity search over them.

Instead of LanceDB we use SQLite BLOBs plus a NumPy brute-force scan.
Notebooks are small (a few thousand chunks at most), so this is fast
enough and it is one dependency fewer.
"""

import struct

import numpy as np


def to_blob(vec: list[float]) -> bytes:
    """Float list -> compact bytes, ready for the DB."""
    return struct.pack(f"{len(vec)}f", *vec)


def from_blob(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)


def top_k(query_vec: np.ndarray, items: list, k: int = 5) -> list[tuple[float, dict]]:
    """
    Cosine similarity between the query and every chunk; return the k closest.

    This used to be a Python loop, one chunk at a time. Now every vector goes
    into a single matrix and NumPy scores them all in one multiply.
    """
    if not items:
        return []

    matrix = np.stack([from_blob(item["embedding"]) for item in items])   # (n, dim)

    denom = np.linalg.norm(matrix, axis=1) * np.linalg.norm(query_vec)
    denom[denom == 0] = 1e-9   # avoid dividing by zero

    scores = (matrix @ query_vec) / denom

    # highest score first
    best = np.argsort(-scores)[:k]
    return [(float(scores[i]), items[i]) for i in best]
