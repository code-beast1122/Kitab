"""
Stitch the spoken lines into one file.

Every clip comes from Piper at the same sample rate, so this is a plain
concatenation -- no resampling, and no ffmpeg dependency. The output is
WAV rather than MP3 for exactly that reason: no external binary.
"""

import io
import wave

GAP_MS = 320       # pause between turns; shorter sounds rushed, longer sounds dead
LEAD_MS = 250      # a moment of quiet before the first word


def _silence(params, ms: int) -> bytes:
    frames = int(params.framerate * ms / 1000)
    return b"\x00" * frames * params.sampwidth * params.nchannels


def combine(clips: list[bytes], out_path: str) -> float:
    """
    Join WAV clips with small gaps and write the result.

    Returns the duration in seconds.
    """
    if not clips:
        raise ValueError("Nothing to assemble")

    params = None
    pieces: list[bytes] = []

    for clip in clips:
        with wave.open(io.BytesIO(clip)) as wf:
            if params is None:
                params = wf.getparams()
            elif (wf.getframerate(), wf.getsampwidth(), wf.getnchannels()) != (
                    params.framerate, params.sampwidth, params.nchannels):
                # Should not happen with one Piper build, but a silent
                # mismatch would produce chipmunk audio, so say so.
                raise ValueError("Voice clips have different audio formats")
            pieces.append(wf.readframes(wf.getnframes()))

    gap = _silence(params, GAP_MS)
    body = _silence(params, LEAD_MS) + gap.join(pieces)

    with wave.open(out_path, "wb") as out:
        out.setnchannels(params.nchannels)
        out.setsampwidth(params.sampwidth)
        out.setframerate(params.framerate)
        out.writeframes(body)

    return len(body) / (params.framerate * params.sampwidth * params.nchannels)
