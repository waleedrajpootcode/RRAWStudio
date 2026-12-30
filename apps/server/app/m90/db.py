"""M90 — DB helpers (introspection-first, additive schema only)."""
import os, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DB = Path(r'D:\RRAWStudio\storage\rraw.sqlite3')


def db_path():
    return os.environ.get('RRAW_DB_PATH', str(DEFAULT_DB))


def connect():
    c = sqlite3.connect(db_path())
    c.row_factory = sqlite3.Row
    return c


def tables(conn):
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()]


def _first(conn, names):
    ts = tables(conn)
    for n in names:
        if n in ts: return n
    return None


def find_shot_table(conn):
    t = _first(conn, ['shots', 'shot', 'rraw_shots'])
    if t: return t
    for t in tables(conn):
        try:
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({t})")]
        except Exception:
            continue
        if 'duration' in cols and ('shot_number' in cols or 'scene_id' in cols):
            return t
    return None


def find_layer_table(conn):
    return _first(conn, ['shot_layers', 'layers', 'shot_layer', 'rraw_layers', 'animation_layers'])


def find_asset_table(conn):
    return _first(conn, ['assets', 'asset', 'rraw_assets', 'media_assets'])


def find_audio_table(conn):
    return _first(conn, ['audio_tracks', 'audio', 'shot_audio', 'rraw_audio'])


def find_scene_table(conn):
    return _first(conn, ['scenes', 'scene', 'rraw_scenes'])


def find_project_table(conn):
    return _first(conn, ['projects', 'project'])


def find_character_table(conn):
    return _first(conn, ['characters', 'character', 'character_dna', 'rraw_characters'])


def find_universe_table(conn):
    return _first(conn, ['universes', 'universe', 'worlds', 'world'])


def ensure_m90_tables(conn):
    """Additive, idempotent. Never touches existing tables."""
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS m90_render_attempts (
            id TEXT PRIMARY KEY,
            shot_id TEXT NOT NULL,
            attempt_number INTEGER NOT NULL DEFAULT 1,
            status TEXT NOT NULL,
            plan_path TEXT,
            output_path TEXT,
            ffmpeg_command TEXT,
            exit_code INTEGER,
            error TEXT,
            output_size_bytes INTEGER,
            duration_ms INTEGER,
            started_at TEXT NOT NULL,
            finished_at TEXT,
            metadata_json TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_m90_attempts_shot   ON m90_render_attempts(shot_id);
        CREATE INDEX IF NOT EXISTS idx_m90_attempts_status ON m90_render_attempts(status);

        CREATE TABLE IF NOT EXISTS m90_export_plans (
            id TEXT PRIMARY KEY,
            project_id TEXT,
            episode_id TEXT,
            export_type TEXT NOT NULL,
            aspect_ratio TEXT,
            status TEXT NOT NULL DEFAULT 'draft',
            plan_json TEXT,
            created_at TEXT NOT NULL,
            approved_at TEXT,
            rendered_output_path TEXT
        );

        CREATE TABLE IF NOT EXISTS m90_readiness_log (
            id TEXT PRIMARY KEY,
            shot_id TEXT NOT NULL,
            ready INTEGER NOT NULL,
            blockers_json TEXT,
            warnings_json TEXT,
            created_at TEXT NOT NULL
        );
    ''')
    conn.commit()


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def new_id():
    return str(uuid.uuid4())