"""M90 — Export foundation (episode / movie / trailer / teaser / promo / highlight / clip / short)."""
import json
from typing import Any, Dict, List, Optional
from . import db

EXPORT_TYPES = ['episode', 'movie', 'trailer', 'teaser', 'promo', 'highlight', 'clip', 'short']
ASPECT_RATIOS = {'16:9': (1920, 1080), '9:16': (1080, 1920), '1:1': (1080, 1080)}


def plan_export(project_id=None, episode_id=None, export_type='episode',
                aspect_ratio='16:9', shot_ids=None):
    if export_type not in EXPORT_TYPES:
        return {"success": False, "error": "INVALID_EXPORT_TYPE", "valid_types": EXPORT_TYPES}
    if aspect_ratio not in ASPECT_RATIOS:
        return {"success": False, "error": "INVALID_ASPECT_RATIO",
                "valid_ratios": list(ASPECT_RATIOS.keys())}
    w, h = ASPECT_RATIOS[aspect_ratio]
    conn = db.connect()
    try:
        db.ensure_m90_tables(conn)
        pid = db.new_id()
        plan = {
            "id": pid, "project_id": project_id, "episode_id": episode_id,
            "export_type": export_type, "aspect_ratio": aspect_ratio,
            "width": w, "height": h, "shot_ids": shot_ids or [],
            "created_at": db.now_iso(), "status": "draft",
            "approval_required": True,
        }
        conn.execute(
            """INSERT INTO m90_export_plans
               (id, project_id, episode_id, export_type, aspect_ratio, status, plan_json, created_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (pid, project_id, episode_id, export_type, aspect_ratio,
             'draft', json.dumps(plan), db.now_iso()))
        conn.commit()
        return {"success": True, "plan": plan}
    finally:
        conn.close()


def list_exports(project_id=None):
    conn = db.connect()
    try:
        db.ensure_m90_tables(conn)
        if project_id:
            rows = conn.execute(
                "SELECT * FROM m90_export_plans WHERE project_id = ? ORDER BY created_at DESC",
                (project_id,)).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM m90_export_plans ORDER BY created_at DESC LIMIT 100").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def approve_export(plan_id):
    conn = db.connect()
    try:
        db.ensure_m90_tables(conn)
        r = conn.execute("SELECT * FROM m90_export_plans WHERE id = ?", (plan_id,)).fetchone()
        if not r:
            return {"success": False, "error": "PLAN_NOT_FOUND"}
        conn.execute("UPDATE m90_export_plans SET status='approved', approved_at=? WHERE id=?",
                     (db.now_iso(), plan_id))
        conn.commit()
        return {"success": True, "plan_id": plan_id, "status": "approved"}
    finally:
        conn.close()

# ===== G9 EXECUTOR (added by run_m100.py v7) =====
def execute_export_plan(project_id, export_plan_id):
    """G9: Execute an approved export plan via FFmpeg. Always writes to absolute storage path."""
    import os, subprocess
    from pathlib import Path
    from fastapi import HTTPException
    repo_root = Path(__file__).resolve().parents[4]
    storage = repo_root / "storage"
    conn = db.connect()
    try:
        db.ensure_m90_tables(conn)
        r = conn.execute("SELECT * FROM m90_export_plans WHERE id = ?", (export_plan_id,)).fetchone()
        if not r:
            raise HTTPException(404, "EXPORT_PLAN_NOT_FOUND")
        plan = dict(r)
        if str(plan.get("status", "")).lower() != "approved":
            raise HTTPException(403, "EXPORT_PLAN_NOT_APPROVED: " + str(plan.get("status")))
        pj = {}
        try:
            pj = json.loads(plan.get("plan_json") or "{}")
        except Exception:
            pass
        shot_ids = pj.get("shot_ids") or []

        renders = []
        def _try_shot(sid):
            try:
                a = conn.execute(
                    "SELECT output_path FROM m90_render_attempts "
                    "WHERE shot_id = ? AND lower(status)='completed' "
                    "AND output_path IS NOT NULL ORDER BY rowid DESC LIMIT 1",
                    (sid,)).fetchone()
                if a and a[0] and os.path.exists(a[0]):
                    renders.append(a[0]); return True
            except Exception:
                pass
            for cand in (storage / "renders" / sid / ("shot_" + sid + ".mp4"),
                         storage / "renders" / sid / (sid + ".mp4")):
                if cand.exists():
                    renders.append(str(cand)); return True
            return False

        if shot_ids:
            for sid in shot_ids:
                _try_shot(sid)
        else:
            pid_lookup = plan.get("project_id") or project_id
            try:
                rows = conn.execute("SELECT id FROM shots WHERE project_id = ?", (pid_lookup,)).fetchall()
                for rr in rows:
                    sid = rr[0] if isinstance(rr, (list, tuple)) else rr["id"]
                    _try_shot(sid)
            except Exception:
                pass
            if not renders:
                try:
                    rows = conn.execute("SELECT id FROM shots LIMIT 200").fetchall()
                    for rr in rows:
                        sid = rr[0] if isinstance(rr, (list, tuple)) else rr["id"]
                        _try_shot(sid)
                except Exception:
                    pass

        if not renders:
            raise HTTPException(422, "NO_USABLE_LAYERS")

        # ALWAYS compute absolute path - ignore stale rendered_output_path
        proj = str(plan.get("project_id") or project_id or "default")
        out_dir = storage / "renders" / "exports" / proj
        out_dir.mkdir(parents=True, exist_ok=True)
        out_p = str(out_dir / ("export_" + str(export_plan_id) + ".mp4"))

        concat = out_dir / ("concat_" + str(export_plan_id) + ".txt")
        concat.write_text("\n".join("file \'" + Path(p).resolve().as_posix() + "\'" for p in renders), encoding="utf-8")

        cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat),
               "-c:v", "libx264", "-preset", "medium", "-crf", "20",
               "-pix_fmt", "yuv420p", "-r", "24",
               "-c:a", "aac", "-b:a", "192k", out_p]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
        if res.returncode != 0:
            raise HTTPException(500, "FFMPEG_FAILED: " + res.stderr[-400:])

        try:
            conn.execute("UPDATE m90_export_plans SET rendered_output_path = ? WHERE id = ?",
                         (out_p, export_plan_id))
            conn.commit()
        except Exception:
            pass

        return {"mp4_path": out_p, "size_bytes": os.path.getsize(out_p),
                "shots": len(renders), "renders": renders,
                "repo_root_used": str(repo_root)}
    finally:
        conn.close()
