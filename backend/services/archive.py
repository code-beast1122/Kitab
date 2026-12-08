"""Export and import portable .kitab notebook archives (ZIP)."""

import base64
import binascii
import io
import json
import os
import uuid
import zipfile
from datetime import datetime

import backend.config as config
from backend.db import queries as q
from backend.utils.files import remove_files, safe_filename

FORMAT_NAME = "kitab"
FORMAT_VERSION = 1


class ArchiveError(ValueError):
    """Raised when an imported .kitab file is corrupt, invalid, or wrong version."""


def _encode_embedding(blob: bytes | None) -> str | None:
    if blob is None:
        return None
    return base64.b64encode(bytes(blob)).decode("ascii")


def _decode_embedding(encoded: str | None) -> bytes | None:
    if encoded is None:
        return None
    if not isinstance(encoded, str):
        raise ArchiveError("Corrupt .kitab file: chunk embedding must be a base64 string or null")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ArchiveError("Corrupt .kitab file: invalid base64 chunk embedding") from exc
    if len(raw) % 4 != 0:
        raise ArchiveError("Corrupt .kitab file: invalid float32 embedding byte length")
    return raw


def _read_json_member(zf: zipfile.ZipFile, name: str):
    try:
        raw = zf.read(name)
    except KeyError as exc:
        raise ArchiveError(f"Invalid .kitab file: missing {name}") from exc
    except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
        raise ArchiveError(f"Corrupt .kitab file: could not read {name}") from exc

    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ArchiveError(f"Corrupt .kitab file: invalid JSON in {name}") from exc


def export_notebook(nb_id: str) -> tuple[bytes, str]:
    """
    Package a notebook (metadata, sources, chunks+embeddings, notes, chat
    messages, study aids, audio overview records, and original source files)
    into a portable .kitab ZIP archive.

    Returns (zip_bytes, suggested_filename).
    """
    nb = q.get_notebook(nb_id)
    if not nb:
        raise KeyError(nb_id)

    buf = io.BytesIO()
    sources_out = []
    audio_out = []

    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for src in q.list_sources_full(nb_id):
            raw_path = src.get("raw_path")
            file_entry = None
            orig_name = None
            if raw_path and os.path.isfile(raw_path):
                orig_name = os.path.basename(raw_path)
                file_entry = f"files/{src['id']}_{safe_filename(orig_name)}"
                zf.write(raw_path, arcname=file_entry)

            chunks_out = [
                {
                    "id": c["id"],
                    "seq": c["seq"],
                    "text": c["text"],
                    "page": c["page"],
                    "embedding": _encode_embedding(c["embedding"]),
                }
                for c in q.fetch_source_chunks_full(src["id"])
            ]

            sources_out.append({
                "id": src["id"],
                "type": src["type"],
                "title": src["title"],
                "url": src.get("url"),
                "summary": src.get("summary"),
                "status": src.get("status", "ready"),
                "meta": src.get("meta", "{}"),
                "created_at": src["created_at"],
                "file_entry": file_entry,
                "original_filename": orig_name,
                "chunks": chunks_out,
            })

        for ao in q.list_audio_full(nb_id):
            ao_path = ao.get("file_path")
            ao_entry = None
            ao_name = None
            if ao_path and os.path.isfile(ao_path):
                ao_name = os.path.basename(ao_path)
                ao_entry = f"audio/{ao['id']}_{safe_filename(ao_name)}"
                zf.write(ao_path, arcname=ao_entry)

            audio_out.append({
                "id": ao["id"],
                "title": ao["title"],
                "language": ao.get("language", "en"),
                "script": ao.get("script"),
                "duration_sec": ao.get("duration_sec"),
                "status": ao.get("status", "done"),
                "progress": ao.get("progress", "{}"),
                "model": ao.get("model"),
                "created_at": ao["created_at"],
                "file_entry": ao_entry,
                "original_filename": ao_name,
            })

        manifest = {
            "format": FORMAT_NAME,
            "version": FORMAT_VERSION,
            "exported_at": datetime.now().isoformat(),
            "embed_model": q.get_embed_model(),
            "notebook": {
                "title": nb["title"],
                "description": nb.get("description", ""),
                "created_at": nb["created_at"],
            },
        }

        data = {
            "notebook": {
                "id": nb["id"],
                "title": nb["title"],
                "description": nb.get("description", ""),
                "created_at": nb["created_at"],
            },
            "sources": sources_out,
            "notes": q.list_notes(nb_id),
            "messages": q.list_messages(nb_id),
            "study_aids": q.list_aids(nb_id),
            "audio_overviews": audio_out,
        }

        zf.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))
        zf.writestr("data.json", json.dumps(data, ensure_ascii=False))

    filename = f"{safe_filename(nb['title'])}.kitab"
    return buf.getvalue(), filename


def _remap_message_sources(sources_json: str, source_id_map: dict[str, str]) -> str:
    """Update source_id references inside a chat message's citation JSON."""
    if not sources_json:
        return "[]"
    try:
        parsed = json.loads(sources_json)
    except (TypeError, json.JSONDecodeError):
        return sources_json
    if not isinstance(parsed, list):
        return sources_json
    updated = []
    for item in parsed:
        if isinstance(item, dict) and item.get("source_id") in source_id_map:
            item = {**item, "source_id": source_id_map[item["source_id"]]}
        updated.append(item)
    return json.dumps(updated, ensure_ascii=False)


def _validate_archive(zf: zipfile.ZipFile) -> tuple[dict, dict, list[list[bytes | None]]]:
    manifest = _read_json_member(zf, "manifest.json")
    if not isinstance(manifest, dict):
        raise ArchiveError("Invalid .kitab file: manifest.json must be an object")

    if manifest.get("format") != FORMAT_NAME:
        raise ArchiveError("Invalid .kitab file: unrecognized archive format")

    version = manifest.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version != FORMAT_VERSION:
        raise ArchiveError(
            f"Unsupported .kitab version: {version!r} (expected version {FORMAT_VERSION})"
        )

    data = _read_json_member(zf, "data.json")
    if not isinstance(data, dict):
        raise ArchiveError("Invalid .kitab file: data.json must be an object")

    for key in ("sources", "notes", "messages", "study_aids"):
        if key not in data or not isinstance(data[key], list):
            raise ArchiveError(f"Corrupt .kitab file: '{key}' must be a list")

    if "audio_overviews" in data and not isinstance(data["audio_overviews"], list):
        raise ArchiveError("Corrupt .kitab file: 'audio_overviews' must be a list")

    # Decode all embeddings up front so corrupt data fails before DB writes.
    decoded_embeddings: list[list[bytes | None]] = []
    for src in data["sources"]:
        if not isinstance(src, dict):
            raise ArchiveError("Corrupt .kitab file: invalid source entry")
        chunks = src.get("chunks", [])
        if not isinstance(chunks, list):
            raise ArchiveError("Corrupt .kitab file: source chunks must be a list")
        src_embs = []
        for ch in chunks:
            if not isinstance(ch, dict) or "text" not in ch or "seq" not in ch:
                raise ArchiveError("Corrupt .kitab file: invalid chunk entry")
            src_embs.append(_decode_embedding(ch.get("embedding")))
        decoded_embeddings.append(src_embs)

    return manifest, data, decoded_embeddings


def import_notebook(raw_bytes: bytes) -> dict:
    """
    Validate and restore a .kitab ZIP archive as a brand-new notebook.
    Returns the newly created notebook dict.
    """
    if not raw_bytes:
        raise ArchiveError("Invalid .kitab file: empty upload")

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes), "r")
    except (zipfile.BadZipFile, OSError) as exc:
        raise ArchiveError("Invalid .kitab file: not a valid ZIP archive") from exc

    with zf:
        manifest, data, decoded_embeddings = _validate_archive(zf)

        nb_meta = manifest.get("notebook") or data.get("notebook") or {}
        title = (nb_meta.get("title") or "").strip() or "Imported Notebook"
        description = nb_meta.get("description") or ""
        created_at = nb_meta.get("created_at") or datetime.now().isoformat()

        nb_id = uuid.uuid4().hex[:8]
        q.create_notebook(nb_id, title, description, created_at)

        written_files: list[str] = []
        source_id_map: dict[str, str] = {}

        try:
            os.makedirs(config.FILES_DIR, exist_ok=True)
            os.makedirs(config.AUDIO_DIR, exist_ok=True)

            for src, src_embs in zip(data["sources"], decoded_embeddings):
                new_src_id = uuid.uuid4().hex[:8]
                if src.get("id"):
                    source_id_map[src["id"]] = new_src_id

                raw_path = None
                file_entry = src.get("file_entry")
                if file_entry:
                    try:
                        file_bytes = zf.read(file_entry)
                    except KeyError as exc:
                        raise ArchiveError(
                            f"Corrupt .kitab file: missing source file '{file_entry}'"
                        ) from exc
                    orig_name = src.get("original_filename") or os.path.basename(file_entry)
                    raw_path = os.path.join(
                        config.FILES_DIR,
                        f"{uuid.uuid4().hex[:8]}_{safe_filename(orig_name)}",
                    )
                    with open(raw_path, "wb") as f:
                        f.write(file_bytes)
                    written_files.append(raw_path)

                meta_val = src.get("meta", "{}")
                if not isinstance(meta_val, str):
                    meta_val = json.dumps(meta_val)

                q.create_source(
                    new_src_id,
                    nb_id,
                    src.get("type", "text"),
                    src.get("title") or "Untitled Source",
                    raw_path,
                    src.get("url"),
                    src.get("status", "ready"),
                    meta_val,
                    src.get("created_at") or datetime.now().isoformat(),
                )
                if src.get("summary"):
                    q.set_source_summary(new_src_id, src["summary"])

                chunks = src.get("chunks", [])
                if chunks:
                    chunk_rows = [
                        (
                            uuid.uuid4().hex[:8],
                            new_src_id,
                            int(ch["seq"]),
                            ch["text"],
                            ch.get("page"),
                            emb,
                        )
                        for ch, emb in zip(chunks, src_embs)
                    ]
                    q.insert_chunks(chunk_rows)

            for note in data["notes"]:
                now = note.get("created_at") or datetime.now().isoformat()
                q.create_note(
                    uuid.uuid4().hex[:8],
                    nb_id,
                    note.get("title", ""),
                    note.get("content", ""),
                    now,
                    updated_at=note.get("updated_at") or now,
                )

            for msg in data["messages"]:
                sources_val = msg.get("sources", "[]")
                if not isinstance(sources_val, str):
                    sources_val = json.dumps(sources_val)
                q.add_message(
                    uuid.uuid4().hex[:8],
                    nb_id,
                    msg.get("role", "user"),
                    msg.get("content", ""),
                    _remap_message_sources(sources_val, source_id_map),
                    msg.get("model"),
                    msg.get("created_at") or datetime.now().isoformat(),
                )

            for aid in data["study_aids"]:
                q.create_aid(
                    uuid.uuid4().hex[:8],
                    nb_id,
                    aid.get("kind", "summary"),
                    aid.get("title", "Study Aid"),
                    aid.get("format", "text"),
                    aid.get("content", ""),
                    aid.get("model"),
                    aid.get("created_at") or datetime.now().isoformat(),
                )

            for ao in data.get("audio_overviews", []):
                ao_path = None
                ao_entry = ao.get("file_entry")
                if ao_entry:
                    try:
                        ao_bytes = zf.read(ao_entry)
                    except KeyError as exc:
                        raise ArchiveError(
                            f"Corrupt .kitab file: missing audio file '{ao_entry}'"
                        ) from exc
                    orig_ao = ao.get("original_filename") or os.path.basename(ao_entry)
                    ao_path = os.path.join(
                        config.AUDIO_DIR,
                        f"{uuid.uuid4().hex[:8]}_{safe_filename(orig_ao)}",
                    )
                    with open(ao_path, "wb") as f:
                        f.write(ao_bytes)
                    written_files.append(ao_path)

                script_val = ao.get("script")
                if script_val is not None and not isinstance(script_val, str):
                    script_val = json.dumps(script_val)
                progress_val = ao.get("progress", "{}")
                if not isinstance(progress_val, str):
                    progress_val = json.dumps(progress_val)

                q.import_audio_overview(
                    uuid.uuid4().hex[:8],
                    nb_id,
                    ao.get("title", "Audio Overview"),
                    ao.get("language", "en"),
                    script_val,
                    ao_path,
                    ao.get("duration_sec"),
                    ao.get("status", "done"),
                    progress_val,
                    ao.get("model"),
                    ao.get("created_at") or datetime.now().isoformat(),
                )
        except Exception:
            q.delete_notebook(nb_id)
            remove_files(written_files)
            raise

    return q.get_notebook(nb_id)
