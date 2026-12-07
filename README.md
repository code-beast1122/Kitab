# Kitab

**Your documents. Your models. Your machine. Zero Docker.**

Kitab (کتاب — "book") is a local-first, open-source NotebookLM alternative built as a native desktop application. It runs on your machine with a `pywebview` desktop window, a FastAPI backend, and a React frontend—no Docker, no external vector database server, and no cloud account required.

---

## Features

- **Notebooks** — Organize research into separate notebooks (create, rename, and delete).
- **Multi-Format Source Ingestion** — Add **PDF**, **DOCX**, **TXT**, **Markdown**, **web URLs**, **YouTube** transcripts, or **pasted text**.
- **Hybrid Search (`Ctrl+K`)** — Search across your notebook sources using a combination of local semantic embeddings (`fastembed` + NumPy cosine similarity) and exact keyword matching (SQLite FTS5).
- **Grounded Chat with Citations** — Ask questions and receive SSE-streamed answers grounded in your sources with clickable `[1]`-style citations.
- **Studio** — Save freeform **notes** and generate **summaries**, **flashcards**, and **quizzes** from your selected sources.
- **Audio Overviews** — Generate two-host podcast-style audio discussions in **English**, **Urdu**, and **Hindi**:
  - **English**: offline synthesis via **Piper TTS**
  - **Urdu & Hindi**: neural synthesis via **edge-tts**
- **Bring Your Own Key (BYOK)** — Configure your own API keys in Settings with support for **NVIDIA NIM**, **Groq**, **OpenAI**, **OpenRouter**, **Anthropic**, **Ollama** (local/offline), and custom OpenAI-compatible endpoints.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Desktop Window | [pywebview](https://pywebview.flowrl.com/) |
| Backend | Python, [FastAPI](https://fastapi.tiangolo.com/), Uvicorn, `httpx` |
| Frontend | React 19, Vite, Tailwind CSS |
| Database & Full-Text Search | SQLite + FTS5 |
| Embeddings & Vector Search | `fastembed` (`BAAI/bge-small-en`, ONNX on CPU) + NumPy cosine similarity |
| Document & Web Ingestion | PyMuPDF, `python-docx`, `trafilatura`, `youtube-transcript-api` |
| Audio Synthesis | `piper-tts` (English), `edge-tts` (Urdu/Hindi), `miniaudio` |
| Key Encryption | `cryptography` (Fernet with machine-derived PBKDF2 key) |

---

## Requirements

- **Python** — for the backend
- **Node.js** — so the launcher (`run.bat` / `run.sh`) can build the frontend automatically

---

## Quick Start

### One-Step Launch

- **Windows:** Double-click `run.bat` (or run `.\run.bat` in a terminal).
- **Linux / macOS:**
  ```bash
  chmod +x run.sh
  ./run.sh
  ```

The launcher creates a Python virtual environment (`venv`), installs dependencies from `requirements.txt`, and opens the Kitab desktop window.

### Manual Setup

```bash
python -m venv venv

# Windows:
venv\Scripts\activate
# Linux / macOS:
source venv/bin/activate

pip install -r requirements.txt
python main.py
```

> **Note:** `run.bat` and `run.sh` automatically build the frontend when Node.js is installed; rebuilds are only needed after frontend changes.

---

## Project Structure

```text
kitab/
├── main.py                  # Entry point: starts FastAPI + pywebview window
├── requirements.txt         # Python dependencies
├── run.bat                  # Windows launcher
├── run.sh                   # Linux/macOS launcher
├── backend/
│   ├── config.py            # App paths, chunking, and search constants
│   ├── main.py              # FastAPI app, API routers, static UI mount
│   ├── db/
│   │   ├── database.py      # SQLite schema & FTS5 setup
│   │   └── queries.py       # Database queries
│   ├── routers/             # API endpoints (notebooks, sources, chat, search, study, audio, notes, settings)
│   ├── services/
│   │   ├── audio/           # Script generation, Piper/edge-tts synthesis, WAV assembly
│   │   ├── ingest/          # PDF, DOCX, text, web, and YouTube extractors
│   │   ├── chunking.py      # Text chunking
│   │   ├── crypto.py        # Machine-derived Fernet key encryption
│   │   ├── embeddings.py    # fastembed local embedding model
│   │   ├── keyword.py       # SQLite FTS5 keyword search
│   │   ├── llm.py           # LLM client (OpenAI-compatible & Anthropic)
│   │   ├── providers.py     # Provider presets (NVIDIA NIM, Groq, OpenAI, OpenRouter, Anthropic, Ollama, Custom)
│   │   ├── rag.py           # Hybrid retrieval & grounded prompt assembly
│   │   ├── study.py         # Summary, flashcards, and quiz generation
│   │   └── vectors.py       # NumPy cosine similarity search over SQLite BLOBs
│   └── utils/               # File helpers
└── frontend/
    ├── package.json
    └── src/
        ├── App.jsx
        ├── api.js
        └── components/      # UI panels (sources, chat, studio, audio player, search, settings)
```

---

## Privacy & Security

- **Local-first storage:** Notebooks, uploaded files, extracted chunks, embeddings, notes, and generated audio are stored locally under `data/` (which is excluded from git via `.gitignore`).
- **Encrypted API keys:** Provider API keys are encrypted before being saved to SQLite using Fernet symmetric encryption with a key derived at runtime from machine-specific attributes via PBKDF2-HMAC-SHA256.
- **Network calls:** Embeddings and English Piper TTS run locally on your machine. Network requests are only made when you fetch web/YouTube sources, use `edge-tts` (Urdu/Hindi), or call a cloud LLM provider (use **Ollama** for fully local LLM inference).

---

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
