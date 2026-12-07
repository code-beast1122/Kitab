"""Tests for text chunking and vector similarity search."""

import numpy as np

from backend.services.chunking import chunk_text
from backend.services.vectors import from_blob, to_blob, top_k


def test_chunk_text_empty_and_short():
    assert chunk_text("") == []
    assert chunk_text("   \n\t  ") == []
    assert chunk_text("Short paragraph.", size=100, overlap=20) == ["Short paragraph."]


def test_chunk_text_splits_with_overlap_and_word_boundaries():
    words = [f"word{i}" for i in range(60)]
    text = " ".join(words)
    chunks = chunk_text(text, size=80, overlap=20)

    assert len(chunks) > 2
    for chunk in chunks:
        assert len(chunk) <= 80
        # Should not slice inside a word when spaces are available
        assert not chunk.startswith("ord")

    # Consecutive chunks should share overlapping text
    assert chunks[0].split()[-1] in chunks[1]


def test_vector_blob_roundtrip_and_top_k():
    v1 = [1.0, 0.0, 0.0]
    v2 = [0.0, 1.0, 0.0]
    v3 = [0.8, 0.6, 0.0]

    arr = from_blob(to_blob(v3))
    assert np.allclose(arr, np.array(v3, dtype=np.float32))

    items = [
        {"id": "a", "embedding": to_blob(v1)},
        {"id": "b", "embedding": to_blob(v2)},
        {"id": "c", "embedding": to_blob(v3)},
    ]
    query = np.array([1.0, 0.0, 0.0], dtype=np.float32)

    ranked = top_k(query, items, k=2)
    assert [item["id"] for _, item in ranked] == ["a", "c"]
    assert ranked[0][0] > ranked[1][0]


def test_top_k_handles_empty_and_zero_vectors():
    query = np.array([1.0, 0.0], dtype=np.float32)
    assert top_k(query, [], k=5) == []

    items = [{"id": "zero", "embedding": to_blob([0.0, 0.0])}]
    ranked = top_k(query, items, k=1)
    assert len(ranked) == 1
    assert ranked[0][0] == 0.0
