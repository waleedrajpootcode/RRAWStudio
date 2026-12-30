"""M90 — FFmpeg / FFprobe detection (no auto-install)."""
import os, shutil, subprocess


def _probe(bin_path, *args):
    try:
        r = subprocess.run([bin_path, *args], capture_output=True, text=True, timeout=5)
        return r.returncode == 0, r.stdout
    except Exception:
        return False, ""


def detect_ffmpeg():
    candidates = []
    env_path = os.environ.get('FFMPEG_PATH')
    if env_path and os.path.isfile(env_path):
        candidates.append(env_path)
    for name in ('ffmpeg', 'ffmpeg.exe'):
        w = shutil.which(name)
        if w: candidates.append(w)
    for p in (r'C:\ffmpeg\bin\ffmpeg.exe',
              r'C:\Program Files\ffmpeg\bin\ffmpeg.exe',
              os.path.expanduser(r'~\scoop\shims\ffmpeg.exe'),
              os.path.expanduser(r'~\AppData\Local\Microsoft\WinGet\Links\ffmpeg.exe')):
        if os.path.isfile(p): candidates.append(p)
    seen = set()
    for c in candidates:
        if not c or c in seen: continue
        seen.add(c)
        ok, out = _probe(c, '-version')
        if ok:
            first = (out or '').splitlines()[0] if out else ''
            return {"available": True, "path": c, "version": first}
    return {
        "available": False,
        "reason": "FFMPEG_ENVIRONMENT_BLOCKED",
        "message": "FFmpeg binary not found. Set FFMPEG_PATH or add ffmpeg to PATH.",
    }


def detect_ffprobe():
    candidates = []
    env_path = os.environ.get('FFPROBE_PATH')
    if env_path and os.path.isfile(env_path): candidates.append(env_path)
    w = shutil.which('ffprobe') or shutil.which('ffprobe.exe')
    if w: candidates.append(w)
    for c in candidates:
        ok, _ = _probe(c, '-version')
        if ok: return {"available": True, "path": c}
    return {"available": False}