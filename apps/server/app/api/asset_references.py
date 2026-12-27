from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..db.connection import get_connection

router = APIRouter(tags=["asset-references"])

TARGET_TABLES = {
    "universe": "universes",
    "character": "characters",
    "scene": "scenes",
    "shot": "shots",
}


class ReferenceCreate(BaseModel):
    target_type: str
    target_id: str
    reference_role: str | None = None


@router.get("/api/assets/{asset_id}/references")
def list_references(asset_id: str):
    conn = get_connection()
    try:
        if conn.execute("SELECT id FROM assets WHERE id = ?", (asset_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail="Asset not found.")
        rows = conn.execute(
            "SELECT * FROM asset_references WHERE asset_id = ? ORDER BY created_at DESC",
            (asset_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@router.post("/api/assets/{asset_id}/references", status_code=201)
def create_reference(asset_id: str, payload: ReferenceCreate):
    if payload.target_type not in TARGET_TABLES:
        raise HTTPException(status_code=400, detail=f"Invalid target_type: {payload.target_type}")
    conn = get_connection()
    try:
        if conn.execute("SELECT id FROM assets WHERE id = ?", (asset_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail="Asset not found.")
        target_table = TARGET_TABLES[payload.target_type]
        if conn.execute(f"SELECT id FROM {target_table} WHERE id = ?",
                        (payload.target_id,)).fetchone() is None:
            raise HTTPException(status_code=404,
                                detail=f"{payload.target_type.capitalize()} not found.")
        ref_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """INSERT INTO asset_references
               (id, asset_id, target_type, target_id, reference_role, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (ref_id, asset_id, payload.target_type, payload.target_id,
             payload.reference_role, now, now),
        )
        conn.commit()
        return dict(conn.execute("SELECT * FROM asset_references WHERE id = ?", (ref_id,)).fetchone())
    finally:
        conn.close()


@router.delete("/api/asset-references/{reference_id}", status_code=204)
def delete_reference(reference_id: str):
    conn = get_connection()
    try:
        if conn.execute("SELECT id FROM asset_references WHERE id = ?", (reference_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail="Asset reference not found.")
        conn.execute("DELETE FROM asset_references WHERE id = ?", (reference_id,))
        conn.commit()
        return None
    finally:
        conn.close()
