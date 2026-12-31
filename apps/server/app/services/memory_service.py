"""M100 - Memory service (story + production).

Structured, queryable. NOT a rolling "last 50 episodes" buffer.
Additive only - reads/writes the new memory tables from migration 9.
"""
from __future__ import annotations
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from ..db.connection import get_connection


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return str(uuid.uuid4())


def store_story_memory(project_id, episode_id=None, kind="episode_summary",
                       summary="", key_events="", conflicts="", twists="",
                       themes="", characters_involved=""):
    conn = get_connection()
    try:
        mid = _new_id()
        conn.execute(
            """INSERT INTO story_memory
               (id, project_id, episode_id, kind, summary, key_events,
                conflicts, twists, themes, characters_involved, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (mid, project_id, episode_id, kind, summary, key_events,
             conflicts, twists, themes, characters_involved, _now()),
        )
        conn.commit()
        return {"success": True, "id": mid}
    finally:
        conn.close()


def retrieve_relevant_memory(project_id, query_text="", limit=10):
    conn = get_connection()
    try:
        rows = []
        if query_text and query_text.strip():
            like = f"%{query_text.strip()}%"
            rows = conn.execute(
                """SELECT * FROM story_memory
                   WHERE project_id = ? AND (
                       summary LIKE ? OR key_events LIKE ? OR conflicts LIKE ?
                       OR twists LIKE ? OR themes LIKE ? OR characters_involved LIKE ?
                   )
                   ORDER BY created_at DESC LIMIT ?""",
                (project_id, like, like, like, like, like, like, limit),
            ).fetchall()
        if not rows:
            rows = conn.execute(
                "SELECT * FROM story_memory WHERE project_id = ? ORDER BY created_at DESC LIMIT ?",
                (project_id, limit),
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def check_similarity(project_id, new_summary):
    if not new_summary or not new_summary.strip():
        return {"matches": [], "risk": "low"}
    words = [w.strip().lower() for w in new_summary.split() if len(w.strip()) > 4]
    if not words:
        return {"matches": [], "risk": "low"}
    conn = get_connection()
    try:
        matches = []
        rows = conn.execute(
            "SELECT id, summary, conflicts, twists FROM story_memory WHERE project_id = ?",
            (project_id,),
        ).fetchall()
        for r in rows:
            hay = " ".join([r["summary"] or "", r["conflicts"] or "", r["twists"] or ""]).lower()
            hits = [w for w in words if w in hay]
            if len(hits) >= max(2, len(words) // 4):
                matches.append({"id": r["id"], "summary": r["summary"],
                                "matched_terms": hits[:5]})
        risk = "high" if len(matches) >= 3 else ("medium" if matches else "low")
        return {"matches": matches, "risk": risk}
    finally:
        conn.close()


def get_production_memory(project_id, kind, key=None):
    conn = get_connection()
    try:
        if key:
            row = conn.execute(
                "SELECT * FROM production_memory WHERE project_id = ? AND kind = ? AND key = ?",
                (project_id, kind, key),
            ).fetchone()
            return dict(row) if row else None
        rows = conn.execute(
            "SELECT * FROM production_memory WHERE project_id = ? AND kind = ?",
            (project_id, kind),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def set_production_memory(project_id, kind, key, value):
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT id FROM production_memory WHERE project_id = ? AND kind = ? AND key = ?",
            (project_id, kind, key),
        ).fetchone()
        val_json = json.dumps(value) if not isinstance(value, str) else value
        now = _now()
        if existing:
            conn.execute(
                "UPDATE production_memory SET value_json = ?, updated_at = ? WHERE id = ?",
                (val_json, now, existing["id"]),
            )
            mid = existing["id"]
        else:
            mid = _new_id()
            conn.execute(
                """INSERT INTO production_memory
                   (id, project_id, kind, key, value_json, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (mid, project_id, kind, key, val_json, now, now),
            )
        conn.commit()
        return {"success": True, "id": mid}
    finally:
        conn.close()
