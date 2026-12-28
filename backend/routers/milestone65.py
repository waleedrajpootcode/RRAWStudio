from __future__ import annotations
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from ..services.milestone65_pipeline import (
    build_ffmpeg_prep_plan,
    check_ffmpeg_available,
    ensure_milestone65_tables,
    get_voice_provider,
    new_id,
)
import sqlite3

router = APIRouter(prefix="/api/m65", tags=["milestone-65"])

def _db_path() -> Path:
    env_db = os.environ.get("RRAW_DB_PATH")
    if env_db:
        return Path(env_db)
    repo_root = Path(__file__).resolve().parents[3]
    for candidate in [
        repo_root / "backend" / "rraw_studio.db",
        repo_root / "backend" / "app" / "rraw.db",
        repo_root / "storage" / "rraw_studio.db",
    ]:
        if candidate.exists():
            return candidate
    return repo_root / "storage" / "rraw_studio.db"

def _storage_root() -> Path:
    return Path(__file__).resolve().parents[3] / "storage"

def _conn() -> sqlite3.Connection:
    db = _db_path()
    ensure_milestone65_tables(db)
    conn = sqlite3.connect(str(db))
    conn.row_factory = sqlite3.Row
    return conn

class AudioGenerateRequest(BaseModel):
    shot_id: str
    speaker: str = "Narrator"
    text: str
    provider: str = "edge-tts"
    voice: str = "en-US-AriaNeural"

class AnimationSaveRequest(BaseModel):
    duration_sec: float = Field(default=5.0, gt=0.1, le=300.0)
    fps: int = Field(default=24, ge=1, le=120)
    preset: str = "custom"
    keyframes: list[dict] = Field(default_factory=list)
    tracks: list[dict] = Field(default_factory=list)

class RenderCreateRequest(BaseModel):
    shot_id: str
    audio_track_id: Optional[str] = None
    width: int = 1920
    height: int = 1080
    fps: int = 24
    codec: str = "libx264"
    simulate_failure: bool = False

@router.get("/health")
def health():
    return {"status": "ok", "ffmpeg": check_ffmpeg_available(), "db_path": str(_db_path())}

@router.post("/audio/generate")
async def generate_audio(req: AudioGenerateRequest):
    audio_id = new_id("aud")
    out_dir = _storage_root() / "audio" / req.shot_id
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = "mp3" if req.provider.lower() == "edge-tts" else "wav"
    out_path = out_dir / f"{audio_id}.{ext}"

    provider = get_voice_provider(req.provider)
    result = await provider.synthesize(req.text, req.voice, out_path)
    status = "generated" if result.get("status") == "generated" and out_path.exists() else "failed"
    err = result.get("error") if status == "failed" else None

    subtitles = [{"index": 0, "speaker": req.speaker, "text": req.text, "start_sec": 0.0}]
    with _conn() as conn:
        conn.execute(
            """INSERT INTO audio_tracks
               (id, shot_id, speaker, text, provider, voice, subtitle_json, file_path, source_type, status, error_message)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'tts', ?, ?)""",
            (audio_id, req.shot_id, req.speaker, req.text, req.provider, req.voice,
             json.dumps(subtitles), str(out_path) if status == "generated" else None, status, err),
        )
        conn.commit()
    return {"id": audio_id, "shot_id": req.shot_id, "status": status, "provider_result": result, "file_path": str(out_path) if status == "generated" else None}

@router.post("/audio/import")
async def import_audio(
    shot_id: str = Form(...),
    speaker: str = Form("Imported"),
    text: str = Form(""),
    file: UploadFile = File(...),
):
    audio_id = new_id("aud")
    out_dir = _storage_root() / "audio" / shot_id
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file.filename or "imported.wav").name
    out_path = out_dir / f"{audio_id}_{safe_name}"
    with out_path.open("wb") as f:
        shutil.copyfileobj(file.file, f)

    with _conn() as conn:
        conn.execute(
            """INSERT INTO audio_tracks
               (id, shot_id, speaker, text, provider, voice, subtitle_json, file_path, source_type, status)
               VALUES (?, ?, ?, ?, 'manual', 'imported', ?, ?, 'manual_import', 'generated')""",
            (audio_id, shot_id, speaker, text or safe_name, json.dumps([{"index": 0, "speaker": speaker, "text": text or safe_name, "start_sec": 0.0}]), str(out_path)),
        )
        conn.commit()
    return {"id": audio_id, "shot_id": shot_id, "status": "generated", "file_path": str(out_path)}

@router.get("/audio/{shot_id}")
def list_shot_audio(shot_id: str):
    with _conn() as conn:
        rows = conn.execute("SELECT * FROM audio_tracks WHERE shot_id = ? ORDER BY created_at DESC", (shot_id,)).fetchall()
    return [dict(r) for r in rows]

@router.put("/shots/{shot_id}/animation")
def save_animation(shot_id: str, req: AnimationSaveRequest):
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as conn:
        conn.execute(
            """INSERT INTO shot_animations (shot_id, duration_sec, fps, preset, keyframes_json, tracks_json, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(shot_id) DO UPDATE SET
                 duration_sec=excluded.duration_sec,
                 fps=excluded.fps,
                 preset=excluded.preset,
                 keyframes_json=excluded.keyframes_json,
                 tracks_json=excluded.tracks_json,
                 updated_at=excluded.updated_at""",
            (shot_id, req.duration_sec, req.fps, req.preset, json.dumps(req.keyframes), json.dumps(req.tracks), now),
        )
        conn.commit()
    return {"shot_id": shot_id, "duration_sec": req.duration_sec, "fps": req.fps, "preset": req.preset, "updated_at": now}

@router.get("/shots/{shot_id}/animation")
def get_animation(shot_id: str):
    with _conn() as conn:
        row = conn.execute("SELECT * FROM shot_animations WHERE shot_id = ?", (shot_id,)).fetchone()
    if not row:
        return {"shot_id": shot_id, "duration_sec": 5.0, "fps": 24, "preset": "none", "keyframes": [], "tracks": []}
    d = dict(row)
    d["keyframes"] = json.loads(d.pop("keyframes_json") or "[]")
    d["tracks"] = json.loads(d.pop("tracks_json") or "[]")
    return d

@router.post("/renders")
def create_render_job(req: RenderCreateRequest):
    job_id = new_id("rnd")
    now = datetime.now(timezone.utc).isoformat()
    out_dir = _storage_root() / "renders" / req.shot_id
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{job_id}_prep.mp4"

    audio_path = None
    with _conn() as conn:
        if req.audio_track_id:
            arow = conn.execute("SELECT file_path FROM audio_tracks WHERE id = ?", (req.audio_track_id,)).fetchone()
            if arow:
                audio_path = arow["file_path"]
        ar = conn.execute("SELECT duration_sec, fps FROM shot_animations WHERE shot_id = ?", (req.shot_id,)).fetchone()
        duration = float(ar["duration_sec"]) if ar else 5.0
        fps = int(ar["fps"]) if ar else req.fps
        ff_args = build_ffmpeg_prep_plan(req.shot_id, duration, fps, audio_path, out_path)

        status = "failed" if req.simulate_failure else "pending"
        err = "Simulated render preparation failure for recovery testing" if req.simulate_failure else None
        conn.execute(
            """INSERT INTO render_jobs
               (id, shot_id, status, attempts, config_json, ffmpeg_args_json, output_path, error_message, created_at, updated_at)
               VALUES (?, ?, ?, 0, ?, ?, ?, ?, ?, ?)""",
            (job_id, req.shot_id, status, json.dumps(req.model_dump()), json.dumps(ff_args), str(out_path), err, now, now),
        )
        conn.commit()
    return {"id": job_id, "shot_id": req.shot_id, "status": status, "output_path": str(out_path), "ffmpeg_args": ff_args, "error_message": err}

@router.post("/renders/{job_id}/prepare")
def prepare_render_job(job_id: str):
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as conn:
        row = conn.execute("SELECT * FROM render_jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Render job not found")
        attempts = int(row["attempts"]) + 1
        conn.execute("UPDATE render_jobs SET status='processing', attempts=?, updated_at=? WHERE id=?", (attempts, now, job_id))
        conn.commit()

        ff = check_ffmpeg_available()
        args = json.loads(row["ffmpeg_args_json"] or "[]")
        if not args:
            conn.execute("UPDATE render_jobs SET status='failed', error_message='Missing FFmpeg args', updated_at=? WHERE id=?", (now, job_id))
            conn.commit()
            raise HTTPException(status_code=400, detail="Missing FFmpeg args")

        # Prepared state (validated plan + filesystem target); actual encoding only if explicitly requested
        plan_file = Path(row["output_path"]).with_suffix(".plan.json")
        plan_file.write_text(json.dumps({"job_id": job_id, "ffmpeg_available": ff["available"], "args": args}, indent=2), encoding="utf-8")
        conn.execute(
            "UPDATE render_jobs SET status='completed', error_message=NULL, updated_at=? WHERE id=?",
            (datetime.now(timezone.utc).isoformat(), job_id),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM render_jobs WHERE id = ?", (job_id,)).fetchone()
    return dict(updated)

@router.post("/renders/{job_id}/retry")
def retry_render_job(job_id: str):
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as conn:
        row = conn.execute("SELECT * FROM render_jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Render job not found")
        attempts = int(row["attempts"]) + 1
        conn.execute(
            "UPDATE render_jobs SET status='pending', attempts=?, error_message=NULL, updated_at=? WHERE id=?",
            (attempts, now, job_id),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM render_jobs WHERE id = ?", (job_id,)).fetchone()
    return dict(updated)

@router.get("/renders/{shot_id}")
def list_render_jobs(shot_id: str):
    with _conn() as conn:
        rows = conn.execute("SELECT * FROM render_jobs WHERE shot_id = ? ORDER BY created_at DESC", (shot_id,)).fetchall()
    return [dict(r) for r in rows]
