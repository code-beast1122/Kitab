"""
YouTube -> transcript text.

Uses the captions YouTube already has (auto-generated ones included). No
audio is downloaded and nothing is transcribed locally, so this is fast --
but it only works on videos that actually have captions.
"""

import re

from youtube_transcript_api import (
    CouldNotRetrieveTranscript,
    NoTranscriptFound,
    TranscriptsDisabled,
    VideoUnavailable,
    YouTubeTranscriptApi,
)

from backend.services.ingest.base import IngestError

# youtube.com/watch?v=ID · youtu.be/ID · /embed/ID · /shorts/ID · /live/ID
_PATTERNS = [
    r"(?:youtube\.com|youtube-nocookie\.com)/watch\?(?:.*&)?v=([A-Za-z0-9_-]{11})",
    r"youtu\.be/([A-Za-z0-9_-]{11})",
    r"(?:youtube\.com|youtube-nocookie\.com)/(?:embed|shorts|live|v)/([A-Za-z0-9_-]{11})",
]

# Languages to try, in order. English first, then Urdu and Hindi, then
# whatever else the video happens to have.
PREFERRED = ("en", "en-US", "en-GB", "ur", "hi")


def video_id(url: str) -> str | None:
    """Pull the 11-character video id out of any YouTube URL shape."""
    for pattern in _PATTERNS:
        m = re.search(pattern, url)
        if m:
            return m.group(1)
    # a bare id pasted on its own
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", url.strip()):
        return url.strip()
    return None


def is_youtube(url: str) -> bool:
    return video_id(url) is not None


def fetch(url: str) -> tuple[str, str]:
    """
    Get a video's transcript.

    Returns (title, text). YouTube's caption API does not hand back the video
    title, so the title is built from the id -- the user can see which video
    it is from the URL stored on the source.
    """
    vid = video_id(url)
    if not vid:
        raise IngestError("That does not look like a YouTube link")

    api = YouTubeTranscriptApi()

    # Ask for a preferred language; if none of those exist, take whatever
    # the video does have rather than failing.
    try:
        try:
            fetched = api.fetch(vid, languages=PREFERRED)
        except NoTranscriptFound:
            available = api.list(vid)
            first = next(iter(available), None)
            if first is None:
                raise
            fetched = first.fetch()

    except TranscriptsDisabled as e:
        raise IngestError(
            "This video has captions turned off, so there is no transcript to read. "
            "You can paste the text in as a .txt file instead."
        ) from e
    except NoTranscriptFound as e:
        raise IngestError("This video has no captions in any language") from e
    except VideoUnavailable as e:
        raise IngestError("That video is unavailable, private, or deleted") from e
    except CouldNotRetrieveTranscript as e:
        raise IngestError(f"Could not get the transcript: {e}") from e
    except Exception as e:                                  # noqa: BLE001
        raise IngestError(f"Could not reach YouTube: {e}") from e

    # Caption snippets are tiny fragments; joining them into flowing text
    # gives the chunker something sensible to split.
    text = " ".join(s.text.strip() for s in fetched if s.text.strip())
    text = re.sub(r"\s+", " ", text).strip()

    if not text:
        raise IngestError("The transcript came back empty")

    return f"YouTube: {vid}", text
