"""Shared pytest configuration and temporary database isolation."""

import atexit
import os
import shutil
import sys
import tempfile

import pytest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

# Redirect all mutable data paths to a temp directory BEFORE any test imports
# backend.main (which runs init_db() at import time).
_TEST_TMP_DIR = tempfile.mkdtemp(prefix="kitab_pytest_")
atexit.register(lambda: shutil.rmtree(_TEST_TMP_DIR, ignore_errors=True))

import backend.config as config  # noqa: E402

config.DATA_DIR = _TEST_TMP_DIR
config.FILES_DIR = os.path.join(_TEST_TMP_DIR, "files")
config.AUDIO_DIR = os.path.join(_TEST_TMP_DIR, "audio")
config.VOICES_DIR = os.path.join(_TEST_TMP_DIR, "voices")
config.DB_PATH = os.path.join(_TEST_TMP_DIR, "kitab_test.db")

for _d in (config.FILES_DIR, config.AUDIO_DIR, config.VOICES_DIR):
    os.makedirs(_d, exist_ok=True)

import backend.db.database as database  # noqa: E402

database.DB_PATH = config.DB_PATH


@pytest.fixture()
def temp_db(tmp_path, monkeypatch):
    """Give a test its own fresh, isolated SQLite database."""
    db_file = str(tmp_path / "isolated.db")
    monkeypatch.setattr(config, "DB_PATH", db_file)
    monkeypatch.setattr(database, "DB_PATH", db_file)
    database.init_db()
    return db_file
