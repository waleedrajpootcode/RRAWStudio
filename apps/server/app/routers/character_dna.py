"""M100 - Character DNA change-impact (read-only).

When Character DNA changes, show which existing shots may be affected.
User decides: review, regenerate selected, or keep existing.
Does NOT auto-regenerate anything.
"""
from __future__ import annotations
from fastapi import APIRouter, HTTPException

from ..db.connection import get_connection

router = APIRouter(
    prefix="/api/projects/{project_id}/characters/{character_id}",
    tags=["character-dna"],
)


@router.get("/change-impact")
def character_change_impact(project_id: str, character_id: str):
    """Which shots reference this character and could be affected by DNA changes."""
    conn = get_connection()
    try:
        char = conn.execute(
            "SELECT id, name FROM characters WHERE id = ? AND project_id = ?",
            (character_id, project_id),
        ).fetchone()
        if not char:
            raise HTTPException(status_code=404, detail="Character not found")

        shots = conn.execute(
            "SELECT id, scene_id, shot_number, title, status, pipeline_stage, characters, emotion, poses, dialogue "
            "FROM shots WHERE characters LIKE ?",
            (f"%{character_id}%",),
        ).fetchall()

        affected = []
        for s in shots:
            status = s["pipeline_stage"] or s["status"] or "unknown"
            render_sensitive = status in ("approved", "ready", "rendering", "completed")
            affected.append({
                "shot_id": s["id"],
                "scene_id": s["scene_id"],
                "title": s["title"],
                "status": status,
                "render_sensitive": render_sensitive,
                "warning": (
                    "Already approved/rendered - regenerate only if you accept re-render cost."
                    if render_sensitive
                    else "Not yet rendered - safe to regenerate."
                ),
            })

        return {
            "success": True,
            "character": {"id": char["id"], "name": char["name"]},
            "affected_count": len(affected),
            "affected_shots": affected,
            "auto_regenerated": False,
            "user_decision_required": True,
            "message": (
                f"This Character DNA change may affect {len(affected)} existing shot(s). "
                "Review them and decide: regenerate selected, or keep existing."
                if affected else "No shots currently reference this character."
            ),
        }
    finally:
        conn.close()
