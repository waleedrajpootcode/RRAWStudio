from __future__ import annotations
import json
import os
import shutil
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from ..services.milestone65_pipeline import (
    APPROVED_OR_READY_STAGES,
    PIPELINE_STAGES,
    VALID_AUDIO_ROLES,
    build_deterministic_render_plan,
    check_ffmpeg_available,
    ensure_milestone65_tables,
    get_shot_pipeline_bundle,
    get_voice_provider,
    new_id,
)

router = APIRouter(prefix="/api/m65", tags=["milestone-65"])


def _repo_root() -> Path:
    return Path(os.environ.get("RRAW_REPO_ROOT", "D:/RRAWStudio"))


def _db_path() -> Path:
    env_override = os.environ.get("RRAW_DB_PATH")
    if env_override:
        return Path(env_override)
    try:
        from ..db.connection import DATABASE_PATH as CANONICAL_DB_PATH
        return Path(CANONICAL_DB_PATH)
    except Exception:
        return Path(__file__).resolve().parents[3] / "storage" / "rraw.sqlite3"


def _storage_root() -> Path:
    return _repo_root() / "storage"


def _conn() -> sqlite3.Connection:
    db = _db_path()
    ensure_milestone65_tables(db)
    conn = sqlite3.connect(str(db))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


class AudioGenerateRequest(BaseModel):
    shot_id: str
    speaker: str = "Narrator"
    text: str
    provider: str = "edge-tts"
    voice: str = "en-US-AriaNeural"
    track_role: Literal["dialogue", "music", "sfx"] = "dialogue"


class AnimationSaveRequest(BaseModel):
    duration_sec: float = Field(default=5.0, gt=0.1)
    fps: int = Field(default=24, ge=1, le=120)
    preset: str = "custom"
    keyframes: list[dict] = Field(default_factory=list)
    tracks: list[dict] = Field(default_factory=list)


class StageUpdateRequest(BaseModel):
    stage: str


class RenderCreateRequest(BaseModel):
    shot_id: str
    audio_track_id: Optional[str] = None
    width: int = 1920
    height: int = 1080
    fps: int = 24
    codec: str = "libx264"
    simulate_failure: bool = False
    require_approved: bool = False


@router.get("/health")
def health():
    return {"status": "ok", "ffmpeg": check_ffmpeg_available(), "db_path": str(_db_path())}


@router.get("/shots/{shot_id}/pipeline")
def get_shot_pipeline(shot_id: str):
    db = _db_path()
    with _conn() as conn:
        bundle = get_shot_pipeline_bundle(conn, shot_id, db)
    if bundle is None:
        raise HTTPException(status_code=404, detail="Shot not found.")
    return bundle


@router.post("/shots/{shot_id}/stage")
def update_shot_pipeline_stage(shot_id: str, req: StageUpdateRequest):
    stage = (req.stage or "").strip().lower()
    if stage not in PIPELINE_STAGES:
        raise HTTPException(status_code=400, detail=f"Invalid pipeline stage: {req.stage}. Valid: {list(PIPELINE_STAGES)}")
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as conn:
        row = conn.execute("SELECT * FROM shots WHERE id = ?", (shot_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Shot not found.")
        next_status = "approved" if stage in APPROVED_OR_READY_STAGES else ("draft" if stage in {"draft", "ai_suggested", "user_edited"} else row["status"])
        conn.execute(
            "UPDATE shots SET pipeline_stage = ?, status = ?, updated_at = ? WHERE id = ?",
            (stage, next_status, now, shot_id),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM shots WHERE id = ?", (shot_id,)).fetchone()
    return dict(updated)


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

    subtitles = [{"index": 0, "speaker": req.speaker, "text": req.text, "start_sec": 0.0, "role": req.track_role}] if req.track_role == "dialogue" else []
    with _conn() as conn:
        conn.execute(
            """INSERT INTO audio_tracks
               (id, shot_id, speaker, text, provider, voice, subtitle_json, file_path, source_type, status, error_message, track_role)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'tts', ?, ?, ?)""",
            (audio_id, req.shot_id, req.speaker, req.text, req.provider, req.voice,
             json.dumps(subtitles), str(out_path) if status == "generated" else None, status, err, req.track_role),
        )
        conn.commit()
    return {"id": audio_id, "shot_id": req.shot_id, "track_role": req.track_role, "status": status, "provider_result": result, "file_path": str(out_path) if status == "generated" else None}


@router.post("/audio/import")
async def import_audio(
    shot_id: str = Form(...),
    speaker: str = Form("Imported"),
    text: str = Form(""),
    track_role: str = Form("dialogue"),
    file: UploadFile = File(...),
):
    role = (track_role or "dialogue").strip().lower()
    if role not in VALID_AUDIO_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid track_role: {track_role}")
    audio_id = new_id("aud")
    out_dir = _storage_root() / "audio" / shot_id
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file.filename or "imported.wav").name
    out_path = out_dir / f"{audio_id}_{safe_name}"
    with out_path.open("wb") as f:
        shutil.copyfileobj(file.file, f)

    subs = [{"index": 0, "speaker": speaker, "text": text or safe_name, "start_sec": 0.0, "role": role}] if role == "dialogue" else []
    with _conn() as conn:
        conn.execute(
            """INSERT INTO audio_tracks
               (id, shot_id, speaker, text, provider, voice, subtitle_json, file_path, source_type, status, track_role)
               VALUES (?, ?, ?, ?, 'manual', 'imported', ?, ?, 'manual_import', 'generated', ?)""",
            (audio_id, shot_id, speaker, text or safe_name, json.dumps(subs), str(out_path), role),
        )
        conn.commit()
    return {"id": audio_id, "shot_id": shot_id, "track_role": role, "status": "generated", "file_path": str(out_path)}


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
    out_path = out_dir / f"{job_id}.mp4"
    db = _db_path()

    with _conn() as conn:
        bundle = get_shot_pipeline_bundle(conn, req.shot_id, db)
        if bundle is None:
            raise HTTPException(status_code=404, detail="Shot not found.")

        is_approved = (bundle["shot"].get("status") == "approved") or (bundle["pipeline_stage"] in APPROVED_OR_READY_STAGES)
        if req.require_approved and not is_approved:
            raise HTTPException(
                status_code=409,
                detail=f"Human approval required before production render (current stage: {bundle['pipeline_stage']}).",
            )

        plan, ff_args = build_deterministic_render_plan(
            bundle=bundle,
            out_path=out_path,
            width=req.width,
            height=req.height,
            fps=req.fps,
            codec=req.codec,
            audio_track_id=req.audio_track_id,
        )
        ff = check_ffmpeg_available()
        ff_status = ff.get("status", "FFMPEG_ENVIRONMENT_BLOCKED")

        status = "failed" if req.simulate_failure else "pending"
        err = "Simulated render preparation failure for recovery testing" if req.simulate_failure else None
        conn.execute(
            """INSERT INTO render_jobs
               (id, shot_id, status, attempts, config_json, ffmpeg_args_json, output_path, error_message, created_at, updated_at, plan_json, ffmpeg_status)
               VALUES (?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (job_id, req.shot_id, status, json.dumps(req.model_dump()), json.dumps(ff_args), str(out_path), err, now, now, json.dumps(plan), ff_status),
        )
        conn.commit()
    return {
        "id": job_id,
        "shot_id": req.shot_id,
        "status": status,
        "output_path": str(out_path),
        "ffmpeg_args": ff_args,
        "ffmpeg_status": ff_status,
        "plan": plan,
        "error_message": err,
    }


@router.post("/renders/{job_id}/prepare")
def prepare_render_job(job_id: str):
    now = datetime.now(timezone.utc).isoformat()
    db = _db_path()
    with _conn() as conn:
        row = conn.execute("SELECT * FROM render_jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Render job not found")

        attempts = int(row["attempts"]) + 1
        conn.execute(
            "UPDATE render_jobs SET status='processing', attempts=?, updated_at=? WHERE id=?",
            (attempts, now, job_id),
        )
        conn.commit()

        bundle = get_shot_pipeline_bundle(conn, row["shot_id"], db)
        cfg = json.loads(row["config_json"] or "{}")
        out_path = Path(row["output_path"])
        out_path.parent.mkdir(parents=True, exist_ok=True)

        if bundle is not None:
            plan, args = build_deterministic_render_plan(
                bundle=bundle,
                out_path=out_path,
                width=int(cfg.get("width") or 1920),
                height=int(cfg.get("height") or 1080),
                fps=int(cfg.get("fps") or 24),
                codec=str(cfg.get("codec") or "libx264"),
                audio_track_id=cfg.get("audio_track_id"),
            )
        else:
            args = json.loads(row["ffmpeg_args_json"] or "[]")
            plan = json.loads(row["plan_json"] or "{}")

        if not args:
            conn.execute(
                "UPDATE render_jobs SET status='failed', error_message='Missing FFmpeg args', updated_at=? WHERE id=?",
                (datetime.now(timezone.utc).isoformat(), job_id),
            )
            conn.commit()
            raise HTTPException(status_code=400, detail="Missing FFmpeg args")

        ff = check_ffmpeg_available()
        ff_status = ff.get("status", "FFMPEG_ENVIRONMENT_BLOCKED")
        plan_file = out_path.with_suffix(".plan.json")
        plan_payload = {
            "job_id": job_id,
            "ffmpeg_available": bool(ff.get("available")),
            "ffmpeg_status": ff_status,
            "plan": plan,
            "args": args,
        }
        plan_file.write_text(json.dumps(plan_payload, indent=2), encoding="utf-8")

        if not ff.get("available"):
            err_msg = "FFMPEG_ENVIRONMENT_BLOCKED: ffmpeg executable unavailable. Deterministic render plan preserved for retry."
            conn.execute(
                """UPDATE render_jobs
                   SET status='failed', error_message=?, ffmpeg_args_json=?, plan_json=?, ffmpeg_status=?, updated_at=?
                   WHERE id=?""",
                (err_msg, json.dumps(args), json.dumps(plan), "FFMPEG_ENVIRONMENT_BLOCKED", datetime.now(timezone.utc).isoformat(), job_id),
            )
            conn.commit()
            updated = dict(conn.execute("SELECT * FROM render_jobs WHERE id = ?", (job_id,)).fetchone())
            updated["plan_path"] = str(plan_file)
            updated["retryable"] = True
            return updated

        ff_exe = str(ff["path"])
        run_args = [ff_exe] + args[1:]
        proc = subprocess.run(run_args, capture_output=True, text=True, timeout=1800)
        if proc.returncode != 0 or not out_path.exists() or out_path.stat().st_size == 0:
            err_msg = f"FFmpeg exited with {proc.returncode}: {(proc.stderr or '')[-500:]}"
            conn.execute(
                """UPDATE render_jobs
                   SET status='failed', error_message=?, ffmpeg_args_json=?, plan_json=?, ffmpeg_status='AVAILABLE', updated_at=?
                   WHERE id=?""",
                (err_msg, json.dumps(args), json.dumps(plan), datetime.now(timezone.utc).isoformat(), job_id),
            )
            conn.commit()
            updated = dict(conn.execute("SELECT * FROM render_jobs WHERE id = ?", (job_id,)).fetchone())
            updated["plan_path"] = str(plan_file)
            updated["retryable"] = True
            return updated

        done_ts = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """UPDATE render_jobs
               SET status='completed', error_message=NULL, ffmpeg_args_json=?, plan_json=?, ffmpeg_status='AVAILABLE', updated_at=?
               WHERE id=?""",
            (json.dumps(args), json.dumps(plan), done_ts, job_id),
        )
        conn.execute(
            "UPDATE shots SET pipeline_stage='completed', status='approved', updated_at=? WHERE id=?",
            (done_ts, row["shot_id"]),
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM render_jobs WHERE id = ?", (job_id,)).fetchone())
        updated["plan_path"] = str(plan_file)
        return updated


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
