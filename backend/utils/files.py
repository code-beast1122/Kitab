"""Small file helpers."""

import os
import re


def safe_filename(name: str | None) -> str:
    r"""
    Writing a user-supplied filename straight to disk is unsafe -- something
    like ".." or "C:\..." could escape the data folder. This strips it down
    to a plain, harmless name.
    """
    base = os.path.basename(name or "").strip()
    base = re.sub(r'[<>:"/\|?*\x00-\x1f]', "_", base)
    return base[:120] or "file"


def remove_files(paths) -> int:
    """Delete files from disk. Missing files are not an error."""
    removed = 0
    for path in paths or []:
        if path and os.path.exists(path):
            try:
                os.remove(path)
                removed += 1
            except OSError as e:
                print(f"[Kitab] Could not delete file: {path} ({e})")
    return removed
