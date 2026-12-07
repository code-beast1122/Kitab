"""
Web page -> readable text.

trafilatura strips the navigation, ads, cookie banners and footers, and
keeps the article. That matters a lot for retrieval: without it, half the
chunks would be menu links.
"""

import trafilatura
from trafilatura.settings import use_config

from backend.services.ingest.base import IngestError

# Some sites refuse a request that does not look like a browser.
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
_CONFIG = use_config()
_CONFIG.set("DEFAULT", "USER_AGENTS", UA)


def fetch(url: str) -> tuple[str, str]:
    """
    Download a page and pull out its main text.

    Returns (title, text).
    """
    try:
        downloaded = trafilatura.fetch_url(url, config=_CONFIG)
    except Exception as e:
        raise IngestError(f"Could not reach that page: {e}") from e

    if not downloaded:
        raise IngestError(
            "Could not download that page. It may be offline, private, "
            "or blocking automated requests."
        )

    text = trafilatura.extract(
        downloaded,
        include_comments=False,   # comment sections are noise for retrieval
        include_tables=True,
        favor_precision=True,
    )
    if not text or not text.strip():
        raise IngestError(
            "No readable article text found on that page. "
            "It may be mostly images, video, or built entirely in JavaScript."
        )

    title = url
    meta = trafilatura.extract_metadata(downloaded)
    if meta and meta.title:
        title = meta.title.strip()

    return title, text
