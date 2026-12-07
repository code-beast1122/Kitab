import os

APP_NAME = "Kitab"
HOST = "127.0.0.1"
PORT = 8417

# ---------- Paths ----------
# ROOT = two folders up from this file (backend/config.py -> backend/ -> project/)
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT_DIR, "data")
FILES_DIR = os.path.join(DATA_DIR, "files")    # raw files uploaded by the user
AUDIO_DIR = os.path.join(DATA_DIR, "audio")    # generated audio overviews
VOICES_DIR = os.path.join(DATA_DIR, "voices")  # Piper voice models
SAMPLES_DIR = os.path.join(ROOT_DIR, "samples")
DB_PATH = os.path.join(DATA_DIR, "kitab.db")

# ---------- Chunking ----------
CHUNK_SIZE = 800      # characters per chunk
CHUNK_OVERLAP = 120   # shared text between two consecutive chunks

# ---------- Search ----------
SEARCH_TOP_K = 5      # how many chunks to retrieve per question

# Creating FILES_DIR creates DATA_DIR along the way.
for _d in (FILES_DIR, AUDIO_DIR, VOICES_DIR):
    os.makedirs(_d, exist_ok=True)
