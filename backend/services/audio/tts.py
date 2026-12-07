"""
Speech synthesis with Piper (offline English) and edge-tts (online Urdu/Hindi).

Piper is ONNX, so it reuses the onnxruntime that fastembed already pulls in
-- no torch, no GPU. Voices are ~60MB each and download on first use.

Urdu and Hindi use Microsoft Edge's online neural TTS via edge-tts, decoded
from MP3 to 24 kHz mono PCM WAV in memory with miniaudio so assembly and WAV
streaming work identically across all languages without ffmpeg.
"""

import asyncio
import io
import os
import subprocess
import sys
import wave

from backend.config import VOICES_DIR

# One voice per host. Two clearly different speakers matter more than
# either voice being perfect.
PIPER_VOICES = {
    "A": "en_US-lessac-medium",   # female, warm
    "B": "en_US-ryan-medium",     # male, lower
}

EDGE_VOICES: dict[str, dict[str, str]] = {
    "ur": {
        "A": "ur-PK-UzmaNeural",   # female
        "B": "ur-PK-AsadNeural",   # male
    },
    "hi": {
        "A": "hi-IN-SwaraNeural",  # female
        "B": "hi-IN-MadhurNeural", # male
    },
}

VOICES_BY_LANG: dict[str, tuple[str, dict[str, str]]] = {
    "en": ("piper", PIPER_VOICES),
    "ur": ("edge", EDGE_VOICES["ur"]),
    "hi": ("edge", EDGE_VOICES["hi"]),
}

_loaded: dict = {}     # model name -> PiperVoice


class TTSError(Exception):
    """Speech synthesis failed, phrased for the user."""


def uses_piper(language: str = "en") -> bool:
    backend, _ = VOICES_BY_LANG.get(language, ("piper", PIPER_VOICES))
    return backend == "piper"


def voice_path(name: str) -> str:
    return os.path.join(VOICES_DIR, f"{name}.onnx")


def is_installed(name: str) -> bool:
    return os.path.exists(voice_path(name))


def missing_voices(language: str = "en") -> list[str]:
    if not uses_piper(language):
        return []
    return [n for n in PIPER_VOICES.values() if not is_installed(n)]


def download(name: str):
    """
    Fetch a voice model. Runs Piper's own downloader in a subprocess so a
    failure cannot take the app down with it.
    """
    print(f"[Kitab] Downloading voice {name} (about 60 MB, one time)")
    try:
        result = subprocess.run(
            [sys.executable, "-m", "piper.download_voices", name, "--data-dir", VOICES_DIR],
            capture_output=True, text=True, timeout=600,
        )
    except subprocess.TimeoutExpired as e:
        raise TTSError(f"Downloading the voice {name} timed out") from e

    if not is_installed(name):
        detail = (result.stderr or result.stdout or "").strip().splitlines()
        raise TTSError(f"Could not download the voice {name}. {detail[-1] if detail else ''}")


def ensure_voices(language: str = "en"):
    """Make sure both hosts have a voice before we start synthesising."""
    for name in missing_voices(language):
        download(name)


def _load(name: str):
    if name not in _loaded:
        try:
            from piper import PiperVoice
        except ImportError as e:
            raise TTSError(
                "Piper is not installed. Run: pip install piper-tts"
            ) from e

        if not is_installed(name):
            download(name)
        _loaded[name] = PiperVoice.load(voice_path(name))
    return _loaded[name]


def _speak_piper(text: str, speaker: str) -> bytes:
    """One line of English dialogue -> WAV bytes via Piper."""
    voice = _load(PIPER_VOICES.get(speaker, PIPER_VOICES["A"]))

    buf = io.BytesIO()
    try:
        with wave.open(buf, "wb") as wf:
            voice.synthesize_wav(text, wf)
    except Exception as e:                                   # noqa: BLE001
        raise TTSError(f"Could not synthesise a line: {e}") from e

    return buf.getvalue()


def _mp3_to_wav(mp3_bytes: bytes) -> bytes:
    """Decode an MP3 buffer to 24 kHz mono 16-bit PCM WAV bytes in memory."""
    try:
        import miniaudio
    except ImportError as e:
        raise TTSError("miniaudio is not installed. Run: pip install miniaudio") from e

    try:
        decoded = miniaudio.decode(
            mp3_bytes,
            output_format=miniaudio.SampleFormat.SIGNED16,
            nchannels=1,
            sample_rate=24000,
        )
    except Exception as e:                                   # noqa: BLE001
        raise TTSError(f"Could not decode synthesised audio: {e}") from e

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(decoded.nchannels)
        wf.setsampwidth(decoded.sample_width)
        wf.setframerate(decoded.sample_rate)
        wf.writeframes(decoded.samples.tobytes())
    return buf.getvalue()


async def speak_edge(text: str, speaker: str, language: str) -> bytes:
    """One line of Urdu/Hindi dialogue -> WAV bytes via edge-tts + miniaudio."""
    from backend.services import settings_store
    if settings_store.is_offline():
        raise TTSError(
            "Offline mode is enabled: online edge-tts is blocked. "
            "Use English (local Piper TTS) or turn off Offline mode in Settings."
        )
    try:
        import aiohttp
        import edge_tts
        from edge_tts.exceptions import (
            ConnectionClosedBeforeAudio,
            EdgeTTSException,
            WebSocketError,
        )
    except ImportError as e:
        raise TTSError("edge-tts is not installed. Run: pip install edge-tts") from e

    voices = EDGE_VOICES.get(language)
    if not voices:
        raise TTSError(f"Unsupported language for online voices: {language}")
    voice_name = voices.get(speaker, voices["A"])

    try:
        communicate = edge_tts.Communicate(text, voice_name)
        chunks: list[bytes] = []
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                chunks.append(chunk["data"])
    except (
        aiohttp.ClientError,
        OSError,
        TimeoutError,
        asyncio.TimeoutError,
        WebSocketError,
        ConnectionClosedBeforeAudio,
    ) as e:
        raise TTSError(
            "Urdu/Hindi voices require an internet connection. "
            "Please check your connection and try again."
        ) from e
    except EdgeTTSException as e:
        raise TTSError(f"Could not synthesise a line: {e}") from e

    mp3_bytes = b"".join(chunks)
    if not mp3_bytes:
        raise TTSError("No audio returned by the voice service")

    return _mp3_to_wav(mp3_bytes)


def speak(text: str, speaker: str, language: str = "en") -> bytes:
    """One line of dialogue -> WAV bytes."""
    if uses_piper(language):
        return _speak_piper(text, speaker)
    return asyncio.run(speak_edge(text, speaker, language))
