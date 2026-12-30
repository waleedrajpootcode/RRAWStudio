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