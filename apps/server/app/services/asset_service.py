"""Asset ingestion + metadata helpers (V1: manual local-file import)."""
from __future__ import annotations

import hashlib
import os
import shutil
import struct
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from ..db.connection import PROJECT_ROOT, get_connection

EXT_MAP = {
    ".png": ("image", "image/png"),
    ".jpg": ("image", "image/jpeg"),
    ".jpeg": ("image", "image/jpeg"),
    ".webp": ("image", "image/webp"),
    ".wav": ("audio", "audio/wav"),
    ".mp3": ("audio", "audio/mpeg"),
    ".ogg": ("audio", "audio/ogg"),
    ".m4a": ("audio", "audio/mp4"),
    ".mp4": ("video", "video/mp4"),
    ".webm": ("video", "video/webm"),
    ".mov": ("video", "video/quicktime"),
}

VALID_PURPOSES = {"background", "midground", "character", "foreground",
                  "prop", "reference", "other"}
VALID_APPROVAL = {"draft", "approved", "rejected"}
VALID_TECH = {"pending", "ready", "failed", "missing", "archived"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _detect_dimensions(path: Path, ext: str):
    """Best-effort image dimension detection using stdlib only."""
    try:
        with path.open("rb") as f:
            if ext == ".png":
                if f.read(8) != b"\x89PNG\r\n\x1a\n":
                    return (None, None)
                f.read(4)
                if f.read(4) != b"IHDR":
                    return (None, None)
                data = f.read(8)
                if len(data) != 8:
                    return (None, None)
                w, h = struct.unpack(">II", data)
                return (int(w), int(h))
            if ext in (".jpg", ".jpeg"):
                data = f.read()
                sof = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                       0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
                i, n = 2, len(data)
                while i + 1 < n:
                    if data[i] != 0xFF:
                        i += 1; continue
                    marker = data[i + 1]
                    if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                        i += 2; continue
                    if marker == 0xD9:
                        break
                    if i + 3 >= n:
                        break
                    seg_len = (data[i + 2] << 8) | data[i + 3]
                    if marker in sof and i + 8 < n:
                        h = (data[i + 5] << 8) | data[i + 6]
                        w = (data[i + 7] << 8) | data[i + 8]
                        return (int(w), int(h))
                    i += 2 + seg_len
    except Exception:
        pass
    return (None, None)


def _resolve_storage_dir(project_id: str) -> Path:
    return PROJECT_ROOT / "storage" / "projects" / project_id / "assets"


def _relative_to_project_root(path: Path) -> str:
    return path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()


def get_asset(asset_id: str):
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
        if row is None:
            return None
        asset = dict(row)
        rel = asset.get("file_path")
        if rel:
            abs_path = (PROJECT_ROOT / rel) if not Path(rel).is_absolute() else Path(rel)
            if not abs_path.exists() and asset.get("technical_status") != "archived":
                asset["technical_status"] = "missing"
        return asset
    finally:
        conn.close()


def list_assets(project_id: str, filters: dict):
    conn = get_connection()
    try:
        sql = "SELECT * FROM assets WHERE project_id = ?"
        args = [project_id]
        for field in ("asset_type", "purpose", "technical_status", "approval_status"):
            v = filters.get(field)
            if v:
                sql += f" AND {field} = ?"
                args.append(v)
        sql += " ORDER BY created_at DESC"
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def update_asset(asset_id: str, changes: dict):
    conn = get_connection()
    try:
        if conn.execute("SELECT id FROM assets WHERE id = ?", (asset_id,)).fetchone() is None:
            return None
        fields, values = [], []
        for key in ("name", "purpose", "approval_status"):
            if key in changes and changes[key] is not None:
                fields.append(f"{key} = ?"); values.append(changes[key])
        if not fields:
            return dict(conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone())
        fields.append("updated_at = ?"); values.append(_utc_now()); values.append(asset_id)
        conn.execute(f"UPDATE assets SET {', '.join(fields)} WHERE id = ?", values)
        conn.commit()
        return dict(conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone())
    finally:
        conn.close()


def import_asset(project_id: str, source_path: str, name=None,
                 purpose=None, approval_status="draft"):
    """Safe ingestion: validate -> copy to tmp -> atomic rename -> insert DB.
    On DB failure, removes the copied file. Never modifies source."""
    src = Path(source_path)
    if not src.exists() or not src.is_file():
        raise ValueError("Source file not found.")
    ext = src.suffix.lower()
    if ext not in EXT_MAP:
        raise ValueError(f"Unsupported file type: {ext or '(no extension)'}")
    asset_type, mime_type = EXT_MAP[ext]

    conn = get_connection()
    try:
        if conn.execute("SELECT id FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
            raise ValueError("Project not found.")

        asset_id = str(uuid4())
        dest_dir = _resolve_storage_dir(project_id)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_final = dest_dir / f"{asset_id}{ext}"
        dest_tmp = dest_dir / f"{asset_id}{ext}.tmp"

        shutil.copy2(src, dest_tmp)
        os.replace(dest_tmp, dest_final)

        size_bytes = dest_final.stat().st_size
        sha = _sha256_file(dest_final)
        width, height = _detect_dimensions(dest_final, ext) if asset_type == "image" else (None, None)
        rel_path = _relative_to_project_root(dest_final)

        now = _utc_now()
        asset_name = ((name or src.stem or asset_id) or "").strip() or asset_id
        try:
            conn.execute(
                """INSERT INTO assets (
                    id, project_id, name, original_filename, asset_type,
                    file_path, mime_type, file_size_bytes, sha256,
                    width, height, has_alpha, duration_ms, media_metadata_json,
                    purpose, source_type, provider_id, model_id,
                    generation_params_json, parent_asset_id, technical_status,
                    approval_status, error_message, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, NULL, NULL,
                          ?, 'manual_import', NULL, NULL, NULL, NULL, 'ready',
                          ?, NULL, ?, ?)""",
                (asset_id, project_id, asset_name, src.name, asset_type,
                 rel_path, mime_type, size_bytes, sha, width, height,
                 purpose, approval_status or "draft", now, now),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            try:
                if dest_final.exists():
                    dest_final.unlink()
            except Exception:
                pass
            raise

        return dict(conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone())
    finally:
        conn.close()
