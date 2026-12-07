"""
Background job that turns a notebook into a finished audio file.

Three stages, all slow: the model writes a script, TTS speaks every line
(Piper offline for English, edge-tts online for Urdu/Hindi), then the clips
are joined. Runs off the request thread so the window stays usable, and
reports progress the same way ingestion does.
"""

import asyncio
import json
import os
from concurrent.futures import ThreadPoolExecutor

from backend.config import AUDIO_DIR
from backend.db import queries as q
from backend.services.audio import assemble, script_gen, tts
from backend.services.audio.tts import TTSError
from backend.utils.files import remove_files

# Synthesis is CPU-bound like embedding, so one at a time.
_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="kitab-audio")


def submit(audio_id: str, nb_id: str, source_ids: list[str] | None, language: str = "en"):
    _pool.submit(_run, audio_id, nb_id, source_ids, language)


def _progress(audio_id: str, status: str, stage: str, done: int = 0, total: int = 0) -> bool:
    """False means the overview was deleted and the worker should stop."""
    if not q.audio_exists(audio_id):
        return False
    q.set_audio_progress(
        audio_id, status, json.dumps({"stage": stage, "done": done, "total": total})
    )
    return True


def _fail(audio_id: str, message: str):
    if q.audio_exists(audio_id):
        q.set_audio_progress(audio_id, "failed", json.dumps({"error": message}))


def _run(audio_id: str, nb_id: str, source_ids: list[str] | None, language: str = "en"):
    out_path = os.path.join(AUDIO_DIR, f"{audio_id}.wav")
    try:
        _build(audio_id, nb_id, source_ids, language, out_path)
    except (ValueError, TTSError) as e:
        remove_files([out_path])
        _fail(audio_id, str(e))
    except Exception as e:                                   # noqa: BLE001
        remove_files([out_path])
        _fail(audio_id, f"Unexpected error while making the audio: {e}")


async def _speak_edge_turns(
    audio_id: str, script: list[dict], language: str
) -> list[bytes] | None:
    total = len(script)
    clips: list[bytes] = []
    for i, turn in enumerate(script):
        if not _progress(audio_id, "voicing", "speaking", i, total):
            return None
        clips.append(await tts.speak_edge(turn["line"], turn["speaker"], language))
    return clips


def _build(
    audio_id: str,
    nb_id: str,
    source_ids: list[str] | None,
    language: str,
    out_path: str,
):
    # ---- 1. the script ----
    if not _progress(audio_id, "scripting", "writing"):
        return

    script, title, model = asyncio.run(
        script_gen.generate(nb_id, source_ids, language=language)
    )
    if not q.audio_exists(audio_id):
        return
    q.set_audio_script(audio_id, json.dumps(script), model)

    # ---- 2. voices ----
    # Piper downloads two ~60MB models on first English run, which is worth its
    # own stage so the user is not staring at a stalled progress bar.
    if tts.uses_piper(language) and tts.missing_voices(language):
        if not _progress(audio_id, "voicing", "downloading_voices"):
            return
        tts.ensure_voices(language)

    total = len(script)
    if tts.uses_piper(language):
        clips: list[bytes] = []
        for i, turn in enumerate(script):
            if not _progress(audio_id, "voicing", "speaking", i, total):
                return
            clips.append(tts.speak(turn["line"], turn["speaker"], language))
    else:
        clips_or_none = asyncio.run(_speak_edge_turns(audio_id, script, language))
        if clips_or_none is None:
            return
        clips = clips_or_none

    # ---- 3. assembly ----
    if not _progress(audio_id, "voicing", "assembling", total, total):
        return

    duration = assemble.combine(clips, out_path)

    if not q.audio_exists(audio_id):
        remove_files([out_path])    # deleted while we were finishing
        return

    q.finish_audio(audio_id, out_path, duration, title)
    print(f"[Kitab] Audio overview ready: {title} ({duration:.0f}s)")
