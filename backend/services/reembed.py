"""
Rebuild the stored vectors when the embedding model changes.

A vector only means something relative to other vectors from the same model.
Two models put "invoice" in completely different places, so a database that
mixes them silently returns nonsense -- not an error, just bad answers. When
the model changes, every chunk has to be embedded again.

The text is already in the database, so this never re-reads the original
files: it is only the embedding step, about two minutes for a long book.
"""

import threading

from backend.db import queries as q
from backend.services.embeddings import MODEL_NAME, embed_texts
from backend.services.vectors import to_blob

BATCH = 32

# Set while a rebuild is running, so /api/health can report it.
status: dict = {"running": False, "done": 0, "total": 0}


def check_and_start():
    """
    Compare the model that built the vectors with the one we use now.

    Called once at startup. Returns immediately -- any rebuild happens on a
    background thread so the window still opens straight away.
    """
    stored = q.get_embed_model()

    if stored == MODEL_NAME:
        return

    total = q.count_chunks()

    # Nothing embedded yet: just record the model and carry on. This is the
    # normal path for a fresh install and for every database created before
    # the column existed but with no sources in it.
    if total == 0:
        q.save_embed_model(MODEL_NAME)
        return

    what = f"from {stored}" if stored else "with an older model"
    print(f"[Kitab] Embedding model changed. Rebuilding {total} vectors {what}.")
    print("[Kitab] Search results will be poor until this finishes.")

    threading.Thread(target=_rebuild, args=(total,), daemon=True,
                     name="kitab-reembed").start()


def _rebuild(total: int):
    status.update(running=True, done=0, total=total)
    try:
        cursor, done = 0, 0
        while True:
            rows = q.fetch_chunk_texts(cursor, BATCH)
            if not rows:
                break

            vectors = embed_texts([r["text"] for r in rows])
            q.update_embeddings(
                [(to_blob(v), r["id"]) for r, v in zip(rows, vectors)]
            )

            cursor = rows[-1]["rid"]
            done += len(rows)
            status["done"] = done
            if done % (BATCH * 10) == 0:
                print(f"[Kitab] Re-embedded {done}/{total}")

        # Only now is the database consistent with the new model. If we
        # crashed above, the name stays stale and the next launch retries.
        q.save_embed_model(MODEL_NAME)
        print(f"[Kitab] Vectors rebuilt for {MODEL_NAME} ({done} chunks)")
    except Exception as e:                                   # noqa: BLE001
        print(f"[Kitab] Could not rebuild vectors: {e}")
    finally:
        status["running"] = False
