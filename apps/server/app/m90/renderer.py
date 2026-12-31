"""M90 — Deterministic render plan + real FFmpeg execution + recovery."""
import json, os, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import db
from .ffmpeg import detect_ffmpeg, detect_ffprobe
from .readiness import compute_readiness, _asset_path

RENDER_ROOT = Path(os.environ.get('RRAW_RENDER_ROOT', r'D:\RRAWStudio\storage\renders'))

# M100: subtitle directory (mirrors routers/subtitles.py path resolution)
SUB_DIR = Path(__file__).resolve().parents[4] / 'storage' / 'subtitles'


def _find_layers(conn, shot_id):
    t = db.find_layer_table(conn)
    if not t: return []
    try:
        raw = [dict(r) for r in conn.execute(f"SELECT * FROM {t} WHERE shot_id=?", (shot_id,)).fetchall()]
    except Exception:
        return []
    # M90 fix: enrich layers with asset file paths via shot_layers.asset_id -> assets.id
    at = db.find_asset_table(conn)
    if not at or not raw:
        return raw
    aids = set()
    for l in raw:
        if l.get('asset_id'):
            aids.add(l['asset_id'])
    if not aids:
        return raw
    asset_paths = {}
    try:
        ph = ','.join('?' for _ in aids)
        for r in conn.execute(f"SELECT * FROM {at} WHERE id IN ({ph})", tuple(aids)).fetchall():
            d = dict(r)
            for k in ('image_path', 'file_path', 'path', 'asset_path', 'local_path'):
                v = d.get(k)
                if v:
                    asset_paths[d.get('id')] = v
                    break
    except Exception:
        pass
    for l in raw:
        aid = l.get('asset_id')
        if aid and aid in asset_paths:
            has_direct = False
            for k in ('image_path', 'file_path', 'path', 'asset_path', 'local_path'):
                if l.get(k):
                    has_direct = True
                    break
            if not has_direct:
                l['image_path'] = asset_paths[aid]
    return raw


def _find_audio(conn, shot_id):
    t = db.find_audio_table(conn)
    if not t: return []
    try: return [dict(r) for r in conn.execute(f"SELECT * FROM {t} WHERE shot_id = ?", (shot_id,)).fetchall()]
    except Exception: return []


def _find_shot(conn, shot_id):
    t = db.find_shot_table(conn)
    if not t: return None
    for col in ('id', 'shot_id'):
        try:
            r = conn.execute(f"SELECT * FROM {t} WHERE {col} = ?", (shot_id,)).fetchone()
            if r: return dict(r)
        except Exception: pass
    return None


def _dur(shot) -> float:
    for k in ('duration', 'duration_seconds', 'duration_sec'):
        v = (shot or {}).get(k)
        if v is not None:
            try: return float(v)
            except Exception: pass
    return 0.0


def _classify(layer) -> str:
    t = (layer.get('layer_type') or layer.get('type') or
         layer.get('role') or layer.get('kind') or '').lower()
    if 'background' in t or t == 'bg': return 'background'
    if 'character' in t or t == 'char': return 'character'
    if 'foreground' in t or t == 'fg': return 'foreground'
    if 'overlay' in t: return 'overlay'
    if 'mid' in t: return 'midground'
    return 'midground'


def build_render_command(shot_id: str, layers: List[Dict], audio: List[Dict],
                         output_path: str, duration: float,
                         fps: int = 24, width: int = 1920, height: int = 1080,
                         ffmpeg_bin: str = 'ffmpeg'
                         ) -> Tuple[Optional[List[str]], Optional[str]]:
    usable = []
    for l in layers:
        p = _asset_path(l)
        if p: usable.append((l, p))
    if not usable:
        return None, "NO_USABLE_LAYERS"

    order = {'background': 0, 'midground': 1, 'character': 2, 'foreground': 3, 'overlay': 4}
    usable.sort(key=lambda pair: (order.get(_classify(pair[0]), 5),
                                  pair[0].get('z_order') or pair[0].get('z_index') or 0))

    bg_layer, bg_path = usable[0]
    overlays = usable[1:]

    cmd = [ffmpeg_bin, '-y', '-hide_banner', '-loglevel', 'error',
           '-loop', '1', '-framerate', str(fps), '-t', str(duration), '-i', bg_path]
    input_idx = 1

    filters = []
    filters.append(
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},"
        f"zoompan=z='min(1+0.0005*on,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":s={width}x{height}:fps={fps},"
        f"trim=duration={duration},setpts=PTS-STARTPTS[bg]"
    )
    current = "bg"

    for i, (layer, path) in enumerate(overlays):
        cmd.extend(['-loop', '1', '-framerate', str(fps), '-t', str(duration), '-i', path])
        idx = input_idx; input_idx += 1
        try: x = int(float(layer.get('x') or layer.get('pos_x') or 0))
        except Exception: x = 0
        try: y = int(float(layer.get('y') or layer.get('pos_y') or 0))
        except Exception: y = 0
        try: opacity = float(layer.get('opacity', 1.0) or 1.0)
        except Exception: opacity = 1.0
        opacity = max(0.0, min(1.0, opacity))
        try: scale = float(layer.get('scale') or 1.0)
        except Exception: scale = 1.0
        sfx = f"scale=iw*{scale}:ih*{scale}:eval=frame," if (scale > 0 and scale != 1.0) else ""
        filters.append(f"[{idx}:v]{sfx}format=rgba,colorchannelmixer=aa={opacity}[lay{i}]")
        nxt = f"v{i+1}"
        filters.append(f"[{current}][lay{i}]overlay={x}:{y}:shortest=1[{nxt}]")
        current = nxt

    # Audio
    valid_audio = []
    for a in audio:
        for k in ('file_path', 'audio_path', 'path', 'local_path'):
            v = a.get(k)
            if v and os.path.isfile(v):
                valid_audio.append((a, v)); break
    audio_idx = None
    for a, path in valid_audio:
        cmd.extend(['-i', path])
        if audio_idx is None: audio_idx = input_idx
        input_idx += 1

    # M100_SUBTITLE_INJECT: conditional subtitle burn-in
    srt_file = SUB_DIR / f"{shot_id}.srt"
    if srt_file.is_file():
        _bs = chr(92)
        sp = str(srt_file).replace(_bs, '/')
        if len(sp) >= 2 and sp[1] == ':':
            sp = sp[0] + _bs + ':' + sp[2:]
        sp = sp.replace("'", _bs + "'")
        filters.append(f"[{current}]subtitles='{sp}'[vsub]")
        current = 'vsub'

    cmd.extend(['-filter_complex', ';'.join(filters)])
    cmd.extend(['-map', f'[{current}]'])
    if audio_idx is not None:
        cmd.extend(['-map', f'{audio_idx}:a'])
    cmd.extend(['-t', str(duration), '-r', str(fps),
                '-pix_fmt', 'yuv420p', '-c:v', 'libx264',
                '-preset', 'medium', '-crf', '20'])
    if audio_idx is not None:
        cmd.extend(['-c:a', 'aac', '-b:a', '192k'])
    cmd.extend(['-movflags', '+faststart', output_path])
    return cmd, None


def _insert_attempt(conn, shot_id, status, error=None, plan_path=None,
                    output_path=None, command=None, exit_code=None,
                    size_bytes=0, duration_ms=0):
    aid = db.new_id()
    try:
        row = conn.execute(
            "SELECT COALESCE(MAX(attempt_number),0) FROM m90_render_attempts WHERE shot_id = ?",
            (shot_id,)).fetchone()
        num = (row[0] or 0) + 1
    except Exception:
        num = 1
    conn.execute(
        """INSERT INTO m90_render_attempts
           (id, shot_id, attempt_number, status, plan_path, output_path,
            ffmpeg_command, exit_code, error, output_size_bytes, duration_ms,
            started_at, finished_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (aid, shot_id, num, status, plan_path, output_path, command,
         exit_code, error, size_bytes, duration_ms,
         db.now_iso(), db.now_iso() if status in ('completed', 'failed') else None)
    )
    conn.commit()
    return aid


def execute_render(shot_id: str, force: bool = False) -> Dict[str, Any]:
    conn = db.connect()
    try:
        db.ensure_m90_tables(conn)

        readiness = compute_readiness(shot_id)
        if not readiness['ready'] and not force:
            return {"success": False, "error": "NOT_READY", "readiness": readiness}

        shot = _find_shot(conn, shot_id)
        if not shot:
            return {"success": False, "error": "SHOT_NOT_FOUND"}

        duration = _dur(shot)
        if duration <= 0:
            return {"success": False, "error": "DURATION_INVALID"}

        layers = _find_layers(conn, shot_id)
        audio  = _find_audio(conn, shot_id)

        ff = detect_ffmpeg()
        if not ff.get('available'):
            aid = _insert_attempt(conn, shot_id, 'failed',
                                  error='FFMPEG_ENVIRONMENT_BLOCKED')
            return {"success": False, "error": "FFMPEG_ENVIRONMENT_BLOCKED",
                    "attempt_id": aid, "detail": ff.get('message')}

        RENDER_ROOT.mkdir(parents=True, exist_ok=True)
        shot_dir = RENDER_ROOT / shot_id
        shot_dir.mkdir(parents=True, exist_ok=True)
        output_path = str(shot_dir / f"shot_{shot_id}.mp4")
        plan_path   = str(shot_dir / f"shot_{shot_id}_plan.json")

        cmd, err = build_render_command(
            shot_id, layers, audio, output_path, duration,
            fps=24, width=1920, height=1080, ffmpeg_bin=ff['path'])

        if err or not cmd:
            aid = _insert_attempt(conn, shot_id, 'failed', error=err or "PLAN_BUILD_FAILED")
            return {"success": False, "error": err or "PLAN_BUILD_FAILED", "attempt_id": aid}

        plan = {
            "shot_id": shot_id,
            "project_id": shot.get('project_id'),
            "scene_id": shot.get('scene_id'),
            "duration": duration, "fps": 24, "width": 1920, "height": 1080,
            "layers": layers, "audio": audio,
            "ffmpeg_bin": ff['path'],
            "output_path": output_path, "command": cmd,
            "created_at": db.now_iso(),
        }
        with open(plan_path, 'w', encoding='utf-8') as fh:
            json.dump(plan, fh, indent=2)

        aid = _insert_attempt(conn, shot_id, 'processing',
                              plan_path=plan_path, output_path=output_path,
                              command=' '.join(cmd))
        started = datetime.now(timezone.utc)
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
            finished = datetime.now(timezone.utc)
            dur_ms = int((finished - started).total_seconds() * 1000)

            if result.returncode == 0 and os.path.isfile(output_path):
                size = os.path.getsize(output_path)
                if size > 0:
                    probe = None
                    fp = detect_ffprobe()
                    if fp.get('available'):
                        try:
                            pr = subprocess.run([fp['path'], '-v', 'error',
                                '-show_format', '-show_streams', '-of', 'json', output_path],
                                capture_output=True, text=True, timeout=30)
                            if pr.returncode == 0:
                                try: probe = json.loads(pr.stdout)
                                except Exception: probe = None
                        except Exception: probe = None
                    conn.execute(
                        """UPDATE m90_render_attempts
                           SET status=?, exit_code=?, finished_at=?,
                               output_size_bytes=?, duration_ms=?, metadata_json=?
                           WHERE id=?""",
                        ('completed', 0, db.now_iso(), size, dur_ms,
                         json.dumps({"probe": probe}) if probe else None, aid))
                    conn.commit()
                    return {"success": True, "attempt_id": aid,
                            "output_path": output_path, "plan_path": plan_path,
                            "size_bytes": size, "duration_ms": dur_ms,
                            "verified": bool(probe) or size > 1024}
                err_txt = "OUTPUT_EMPTY"
            else:
                err_txt = (result.stderr or result.stdout or "FFMPEG_NONZERO_EXIT")[:2000]

            conn.execute(
                """UPDATE m90_render_attempts
                   SET status=?, exit_code=?, error=?, finished_at=?,
                       output_size_bytes=?, duration_ms=?
                   WHERE id=?""",
                ('failed', result.returncode, err_txt, db.now_iso(), 0, dur_ms, aid))
            conn.commit()
            return {"success": False, "error": "RENDER_FAILED",
                    "stderr": err_txt, "attempt_id": aid}
        except subprocess.TimeoutExpired:
            conn.execute(
                """UPDATE m90_render_attempts
                   SET status=?, error=?, finished_at=?, duration_ms=?
                   WHERE id=?""",
                ('failed', 'RENDER_TIMEOUT', db.now_iso(), 1800000, aid))
            conn.commit()
            return {"success": False, "error": "RENDER_TIMEOUT", "attempt_id": aid}
    finally:
        conn.close()


def retry_render(shot_id: str) -> Dict[str, Any]:
    conn = db.connect()
    try:
        db.ensure_m90_tables(conn)
        cnt = conn.execute(
            "SELECT COUNT(*) FROM m90_render_attempts WHERE shot_id = ?", (shot_id,)).fetchone()[0]
        if cnt == 0:
            return {"success": False, "error": "NO_PREVIOUS_ATTEMPT"}
    finally:
        conn.close()
    return execute_render(shot_id, force=False)


def attempt_history(shot_id: str):
    conn = db.connect()
    try:
        db.ensure_m90_tables(conn)
        rows = conn.execute(
            "SELECT * FROM m90_render_attempts WHERE shot_id = ? ORDER BY attempt_number DESC",
            (shot_id,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()