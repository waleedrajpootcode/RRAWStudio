from __future__ import annotations
import asyncio
import hashlib
import os
import shutil
import sqlite3
import subprocess
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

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
        conn.commit()

def build_ffmpeg_prep_plan(shot_id: str, duration_sec: float, fps: int, audio_path: Optional[str], out_path: Path) -> list[str]:
    args = ["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=black:s=1920x1080:r={fps}:d={duration_sec}"]
    if audio_path and Path(audio_path).exists():
        args.extend(["-i", audio_path, "-c:a", "aac", "-shortest"])
    args.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", str(out_path)])
    return args

def check_ffmpeg_available() -> dict:
    exe = shutil.which("ffmpeg")
    if not exe:
        return {"available": False, "path": None}
    try:
        res = subprocess.run([exe, "-version"], capture_output=True, text=True, timeout=5)
        first_line = (res.stdout or "").splitlines()[0] if res.stdout else "ffmpeg"
        return {"available": res.returncode == 0, "path": exe, "version": first_line}
    except Exception as exc:
        return {"available": False, "path": exe, "error": str(exc)}

def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"
