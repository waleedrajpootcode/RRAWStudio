from __future__ import annotations
import asyncio
import json
import os
import shutil
import sqlite3
import subprocess
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Optional

PIPELINE_STAGES = (
    "draft",
    "ai_suggested",
    "user_edited",
    "approved",
    "ready",
    "rendering",
    "completed",
    "failed",
)

APPROVED_OR_READY_STAGES = {"approved", "ready", "rendering", "completed"}
VALID_AUDIO_ROLES = ("dialogue", "music", "sfx")


class VoiceProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def synthesize(self, text: str, voice: str, out_path: Path) -> dict:
        raise NotImplementedError


class EdgeTTSProvider(VoiceProvider):
    name = "edge-tts"

    async def synthesize(self, text: str, voice: str, out_path: Path) -> dict:
        try:
            import edge_tts  # type: ignore
            communicate = edge_tts.Communicate(text=text, voice=voice or "en-US-AriaNeural")
            await communicate.save(str(out_path))
            return {"provider": self.name, "voice": voice, "status": "generated", "path": str(out_path)}
        except Exception as exc:
            return {"provider": self.name, "voice": voice, "status": "unavailable", "error": str(exc)}


class PiperTTSProvider(VoiceProvider):
    name = "piper"

    async def synthesize(self, text: str, voice: str, out_path: Path) -> dict:
        piper_bin = shutil.which("piper") or os.environ.get("RRAW_PIPER_BIN")
        model_path = os.environ.get("RRAW_PIPER_MODEL")
        if not piper_bin or not model_path or not Path(model_path).exists():
            return {"provider": self.name, "voice": voice, "status": "unavailable", "error": "Piper binary or model not configured"}
        proc = await asyncio.create_subprocess_exec(
            piper_bin, "--model", model_path, "--output_file", str(out_path),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await proc.communicate(input=text.encode("utf-8"))
        if proc.returncode != 0:
            return {"provider": self.name, "voice": voice, "status": "failed", "error": stderr.decode("utf-8", "ignore")}
        return {"provider": self.name, "voice": voice, "status": "generated", "path": str(out_path)}


def get_voice_provider(provider_name: str = "edge-tts") -> VoiceProvider:
    key = (provider_name or "edge-tts").lower().strip()
    if key == "piper":
        return PiperTTSProvider()
    return EdgeTTSProvider()


def _ensure_col(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    cols = {r[1] for r in conn.execute(f'PRAGMA table_info("{table}")').fetchall()}
    if column not in cols:
        conn.execute(f'ALTER TABLE "{table}" ADD COLUMN {column} {definition}')


def ensure_milestone65_tables(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS audio_tracks (
                id TEXT PRIMARY KEY,
                shot_id TEXT NOT NULL,
                speaker TEXT NOT NULL DEFAULT 'Narrator',
                text TEXT NOT NULL,
                provider TEXT NOT NULL DEFAULT 'edge-tts',
                voice TEXT NOT NULL DEFAULT 'en-US-AriaNeural',
                subtitle_json TEXT NOT NULL DEFAULT '[]',
                file_path TEXT,
                source_type TEXT NOT NULL DEFAULT 'tts',
                status TEXT NOT NULL DEFAULT 'pending',
                error_message TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS shot_animations (
                shot_id TEXT PRIMARY KEY,
                duration_sec REAL NOT NULL DEFAULT 5.0,
                fps INTEGER NOT NULL DEFAULT 24,
                preset TEXT NOT NULL DEFAULT 'custom',
                keyframes_json TEXT NOT NULL DEFAULT '[]',
                tracks_json TEXT NOT NULL DEFAULT '[]',
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS render_jobs (
                id TEXT PRIMARY KEY,
                shot_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                attempts INTEGER NOT NULL DEFAULT 0,
                config_json TEXT NOT NULL DEFAULT '{}',
                ffmpeg_args_json TEXT NOT NULL DEFAULT '[]',
                output_path TEXT,
                error_message TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        _ensure_col(conn, "audio_tracks", "track_role", "TEXT NOT NULL DEFAULT 'dialogue'")
        _ensure_col(conn, "audio_tracks", "duration_sec", "REAL")
        _ensure_col(conn, "render_jobs", "plan_json", "TEXT NOT NULL DEFAULT '{}'")
        _ensure_col(conn, "render_jobs", "ffmpeg_status", "TEXT NOT NULL DEFAULT 'unknown'")
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='shots'").fetchone():
            _ensure_col(conn, "shots", "pipeline_stage", "TEXT NOT NULL DEFAULT 'draft'")
        conn.commit()


def _repo_root_from_db(db_path: Path) -> Path:
    if db_path.parent.name == "storage":
        return db_path.parent.parent
    return Path(os.environ.get("RRAW_REPO_ROOT", "D:/RRAWStudio"))


def _is_valid_image_file(path: Path) -> bool:
    if not path.exists() or not path.is_file() or path.stat().st_size < 16:
        return False
    header = path.read_bytes()[:12]
    if header.startswith(b"\x89PNG\r\n\x1a\n") or header.startswith(b"\xff\xd8\xff"):
        return True
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return True
    return False


def get_shot_pipeline_bundle(conn: sqlite3.Connection, shot_id: str, db_path: Path) -> Optional[dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    repo_root = _repo_root_from_db(db_path)

    shot_row = conn.execute("SELECT * FROM shots WHERE id = ?", (shot_id,)).fetchone()
    if not shot_row:
        return None
    shot = dict(shot_row)
    stage = shot.get("pipeline_stage") or ("approved" if shot.get("status") == "approved" else "draft")
    shot["pipeline_stage"] = stage

    scene = None
    chapter = None
    episode = None
    story = None
    project = None

    if shot.get("scene_id"):
        s_row = conn.execute("SELECT * FROM scenes WHERE id = ?", (shot["scene_id"],)).fetchone()
        if s_row:
            scene = dict(s_row)
    if scene and scene.get("chapter_id"):
        c_row = conn.execute("SELECT * FROM chapters WHERE id = ?", (scene["chapter_id"],)).fetchone()
        if c_row:
            chapter = dict(c_row)
    if chapter and chapter.get("episode_id"):
        e_row = conn.execute("SELECT * FROM episodes WHERE id = ?", (chapter["episode_id"],)).fetchone()
        if e_row:
            episode = dict(e_row)
    if episode and episode.get("story_id"):
        st_row = conn.execute("SELECT * FROM stories WHERE id = ?", (episode["story_id"],)).fetchone()
        if st_row:
            story = dict(st_row)
    if episode and episode.get("project_id"):
        p_row = conn.execute("SELECT * FROM projects WHERE id = ?", (episode["project_id"],)).fetchone()
        if p_row:
            project = dict(p_row)
        if not story:
            st_row = conn.execute("SELECT * FROM stories WHERE project_id = ?", (episode["project_id"],)).fetchone()
            if st_row:
                story = dict(st_row)

    layer_rows = conn.execute(
        """
        SELECT sl.*, a.name AS asset_name, a.asset_type, a.file_path AS asset_file_path,
               a.mime_type AS asset_mime_type, a.technical_status AS asset_technical_status,
               a.approval_status AS asset_approval_status, a.width AS asset_width, a.height AS asset_height
        FROM shot_layers sl
        LEFT JOIN assets a ON a.id = sl.asset_id
        WHERE sl.shot_id = ?
        ORDER BY sl.z_order ASC, sl.created_at ASC
        """,
        (shot_id,),
    ).fetchall()
    layers = []
    missing_assets = 0
    for lr in layer_rows:
        ld = dict(lr)
        rel = ld.get("asset_file_path")
        abs_path = (repo_root / rel) if rel and not Path(rel).is_absolute() else (Path(rel) if rel else None)
        ld["resolved_path"] = str(abs_path) if abs_path else None
        ld["file_exists"] = bool(abs_path and abs_path.exists())
        ld["valid_image_media"] = bool(abs_path and _is_valid_image_file(abs_path))
        if not ld["file_exists"] or ld.get("asset_technical_status") == "missing":
            missing_assets += 1
        layers.append(ld)

    audio_rows = conn.execute(
        "SELECT * FROM audio_tracks WHERE shot_id = ? ORDER BY created_at DESC",
        (shot_id,),
    ).fetchall()
    audio_tracks = []
    for ar in audio_rows:
        ad = dict(ar)
        ad["track_role"] = ad.get("track_role") or "dialogue"
        try:
            ad["subtitles"] = json.loads(ad.get("subtitle_json") or "[]")
        except Exception:
            ad["subtitles"] = []
        fp = ad.get("file_path")
        ad["file_exists"] = bool(fp and Path(fp).exists())
        audio_tracks.append(ad)

    anim_row = conn.execute("SELECT * FROM shot_animations WHERE shot_id = ?", (shot_id,)).fetchone()
    if anim_row:
        animation = dict(anim_row)
        animation["keyframes"] = json.loads(animation.pop("keyframes_json") or "[]")
        animation["tracks"] = json.loads(animation.pop("tracks_json") or "[]")
    else:
        default_dur = float(shot.get("duration") or 5.0)
        if default_dur <= 0:
            default_dur = 5.0
        animation = {
            "shot_id": shot_id,
            "duration_sec": default_dur,
            "fps": 24,
            "preset": "none",
            "keyframes": [],
            "tracks": [],
        }

    render_rows = conn.execute(
        "SELECT * FROM render_jobs WHERE shot_id = ? ORDER BY created_at DESC",
        (shot_id,),
    ).fetchall()
    render_jobs = [dict(rr) for rr in render_rows]

    ff = check_ffmpeg_available()
    is_approved = (shot.get("status") == "approved") or (stage in APPROVED_OR_READY_STAGES)
    ready_audio = [a for a in audio_tracks if a.get("status") == "generated" and a.get("file_exists")]
    readiness = {
        "has_context": bool(project and scene and shot),
        "has_layers": len(layers) > 0,
        "visible_layers": sum(1 for l in layers if l.get("visible", 1)),
        "missing_assets": missing_assets,
        "has_audio": len(ready_audio) > 0,
        "has_animation": bool(anim_row),
        "is_approved_or_ready": is_approved,
        "ffmpeg_available": bool(ff.get("available")),
        "ffmpeg_status": "AVAILABLE" if ff.get("available") else "FFMPEG_ENVIRONMENT_BLOCKED",
        "can_prepare_plan": True,
        "can_render_mp4": bool(ff.get("available")) and is_approved,
    }

    return {
        "shot": shot,
        "pipeline_stage": stage,
        "context": {
            "project": project,
            "story": story,
            "episode": episode,
            "chapter": chapter,
            "scene": scene,
            "shot": shot,
        },
        "layers": layers,
        "audio_tracks": audio_tracks,
        "animation": animation,
        "render_jobs": render_jobs,
        "ffmpeg": ff,
        "readiness": readiness,
    }


def build_deterministic_render_plan(
    bundle: dict[str, Any],
    out_path: Path,
    width: int = 1920,
    height: int = 1080,
    fps: int = 24,
    codec: str = "libx264",
    audio_track_id: Optional[str] = None,
) -> tuple[dict[str, Any], list[str]]:
    shot = bundle["shot"]
    anim = bundle["animation"]
    duration_sec = float(anim.get("duration_sec") or shot.get("duration") or 5.0)
    if duration_sec <= 0.1:
        duration_sec = 5.0
    eff_fps = int(anim.get("fps") or fps or 24)

    layers = [l for l in bundle["layers"] if l.get("visible", 1)]
    valid_visual_layers = [l for l in layers if l.get("asset_type") == "image" and l.get("valid_image_media") and l.get("resolved_path")]

    all_audio = bundle["audio_tracks"]
    selected_audio: list[dict[str, Any]] = []
    if audio_track_id:
        selected_audio = [a for a in all_audio if a["id"] == audio_track_id and a.get("file_exists")]
    if not selected_audio:
        selected_audio = [a for a in all_audio if a.get("status") == "generated" and a.get("file_exists")][:2]

    subtitles = []
    for a in selected_audio:
        subtitles.extend(a.get("subtitles") or [])

    chunk_sec = 60.0
    chunk_count = max(1, int((duration_sec + chunk_sec - 0.001) // chunk_sec))

    args: list[str] = [
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", f"color=c=#0b1020:s={width}x{height}:r={eff_fps}:d={duration_sec:.3f}",
    ]
    filter_steps: list[str] = []
    last_video = "[0:v]"
    input_idx = 1

    for idx, layer in enumerate(valid_visual_layers):
        args.extend(["-loop", "1", "-t", f"{duration_sec:.3f}", "-i", layer["resolved_path"]])
        scale = max(0.05, float(layer.get("scale") or 1.0))
        x_off = int(round(float(layer.get("x") or 0.0)))
        y_off = int(round(float(layer.get("y") or 0.0)))
        scaled_tag = f"[v_s{idx}]"
        out_tag = f"[v_o{idx}]"
        filter_steps.append(f"[{input_idx}:v]scale=iw*{scale:.3f}:ih*{scale:.3f}{scaled_tag}")
        filter_steps.append(f"{last_video}{scaled_tag}overlay=(W-w)/2+({x_off}):(H-h)/2+({y_off}):shortest=1{out_tag}")
        last_video = out_tag
        input_idx += 1

    audio_input_indices: list[int] = []
    for a in selected_audio:
        args.extend(["-i", a["file_path"]])
        audio_input_indices.append(input_idx)
        input_idx += 1

    if len(audio_input_indices) > 1:
        amix_in = "".join(f"[{i}:a]" for i in audio_input_indices)
        filter_steps.append(f"{amix_in}amix=inputs={len(audio_input_indices)}:duration=longest[a_out]")

    if filter_steps:
        args.extend(["-filter_complex", ";".join(filter_steps), "-map", last_video])
        if len(audio_input_indices) > 1:
            args.extend(["-map", "[a_out]", "-c:a", "aac"])
        elif len(audio_input_indices) == 1:
            args.extend(["-map", f"{audio_input_indices[0]}:a", "-c:a", "aac"])
    elif len(audio_input_indices) == 1:
        args.extend(["-map", "0:v", "-map", f"{audio_input_indices[0]}:a", "-c:a", "aac"])

    args.extend(["-t", f"{duration_sec:.3f}", "-c:v", codec, "-pix_fmt", "yuv420p", str(out_path)])

    plan = {
        "schema": "rraw.m75.render_plan.v1",
        "shot_id": shot["id"],
        "pipeline_stage": bundle["pipeline_stage"],
        "context": {
            "project_id": (bundle["context"]["project"] or {}).get("id"),
            "episode_id": (bundle["context"]["episode"] or {}).get("id"),
            "chapter_id": (bundle["context"]["chapter"] or {}).get("id"),
            "scene_id": (bundle["context"]["scene"] or {}).get("id"),
            "shot_number": shot.get("shot_number"),
            "shot_title": shot.get("title"),
        },
        "video": {"width": width, "height": height, "fps": eff_fps, "duration_sec": duration_sec, "codec": codec},
        "long_form": {"chunk_duration_sec": chunk_sec, "chunk_count": chunk_count, "unbounded_duration": True},
        "animation": {"preset": anim.get("preset", "none"), "keyframes": anim.get("keyframes", []), "tracks": anim.get("tracks", [])},
        "layers": [
            {
                "layer_id": l["id"],
                "asset_id": l["asset_id"],
                "plane": l["layer_plane"],
                "z_order": l["z_order"],
                "x": l["x"],
                "y": l["y"],
                "scale": l["scale"],
                "rotation": l["rotation"],
                "opacity": l["opacity"],
                "parallax": l["parallax"],
                "file_path": l.get("resolved_path"),
                "valid_image_media": l.get("valid_image_media"),
            }
            for l in layers
        ],
        "audio": [
            {
                "audio_id": a["id"],
                "track_role": a.get("track_role", "dialogue"),
                "speaker": a.get("speaker"),
                "provider": a.get("provider"),
                "file_path": a.get("file_path"),
            }
            for a in selected_audio
        ],
        "subtitles": subtitles,
        "ffmpeg_args": args,
    }
    return plan, args


def build_ffmpeg_prep_plan(shot_id: str, duration_sec: float, fps: int, audio_path: Optional[str], out_path: Path) -> list[str]:
    args = ["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=#0b1020:s=1920x1080:r={fps}:d={duration_sec}"]
    if audio_path and Path(audio_path).exists():
        args.extend(["-i", audio_path, "-c:a", "aac", "-shortest"])
    args.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", str(out_path)])
    return args


def check_ffmpeg_available() -> dict:
    exe = os.environ.get("FFMPEG_PATH") or os.environ.get("RRAW_FFMPEG_PATH") or shutil.which("ffmpeg")
    if not exe or (not Path(exe).exists() and not shutil.which(str(exe))):
        return {"available": False, "path": None, "status": "FFMPEG_ENVIRONMENT_BLOCKED"}
    try:
        res = subprocess.run([exe, "-version"], capture_output=True, text=True, timeout=5)
        first_line = (res.stdout or "").splitlines()[0] if res.stdout else "ffmpeg"
        ok = res.returncode == 0
        return {"available": ok, "path": exe, "version": first_line, "status": "AVAILABLE" if ok else "FFMPEG_ENVIRONMENT_BLOCKED"}
    except Exception as exc:
        return {"available": False, "path": exe, "error": str(exc), "status": "FFMPEG_ENVIRONMENT_BLOCKED"}


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"
