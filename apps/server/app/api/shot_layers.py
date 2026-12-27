from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..db.connection import get_connection

router = APIRouter(tags=["shot-layers"])

VALID_PLANES = {"background", "midground", "character", "foreground", "overlay"}


class ShotLayerCreate(BaseModel):
    asset_id: str
    layer_plane: str
    z_order: int = 0
    x: float = 0
    y: float = 0
    scale: float = 1.0
    rotation: float = 0
    opacity: float = 1.0
    parallax: float = 1.0
    visible: bool = True


class ShotLayerUpdate(BaseModel):
    layer_plane: str | None = None
    z_order: int | None = None
    x: float | None = None
    y: float | None = None
    scale: float | None = None
    rotation: float | None = None
    opacity: float | None = None
    parallax: float | None = None
    visible: bool | None = None


def _walk_to_project(conn, table: str, entity_id: str, depth: int = 0):
    if depth > 10:
        return None
    row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (entity_id,)).fetchone()
    if row is None:
        return None
    keys = row.keys()
    if "project_id" in keys and row["project_id"]:
        return row["project_id"]
    for parent_col, parent_table in (
        ("chapter_id", "chapters"), ("episode_id", "episodes"),
        ("story_id", "stories"), ("universe_id", "universes"),
        ("scene_id", "scenes"),
    ):
        if parent_col in keys and row[parent_col]:
            return _walk_to_project(conn, parent_table, row[parent_col], depth + 1)
    return None


def _shot_project(conn, shot_id: str):
    row = conn.execute("SELECT * FROM shots WHERE id = ?", (shot_id,)).fetchone()
    if row is None:
        return None
    keys = row.keys()
    if "project_id" in keys and row["project_id"]:
        return row["project_id"]
    for parent_col, parent_table in (
        ("scene_id", "scenes"), ("chapter_id", "chapters"),
        ("episode_id", "episodes"), ("story_id", "stories"),
        ("universe_id", "universes"),
    ):
        if parent_col in keys and row[parent_col]:
            return _walk_to_project(conn, parent_table, row[parent_col])
    return None


def _validate_shot_and_asset(conn, shot_id: str, asset_id: str):
    if conn.execute("SELECT id FROM shots WHERE id = ?", (shot_id,)).fetchone() is None:
        raise HTTPException(status_code=404, detail="Shot not found.")
    asset = conn.execute("SELECT id, project_id FROM assets WHERE id = ?", (asset_id,)).fetchone()
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found.")
    shot_project = _shot_project(conn, shot_id)
    if shot_project and asset["project_id"] != shot_project:
        raise HTTPException(
            status_code=400,
            detail="Asset belongs to a different project than the shot.",
        )


@router.get("/api/shots/{shot_id}/layers")
def list_layers(shot_id: str):
    conn = get_connection()
    try:
        if conn.execute("SELECT id FROM shots WHERE id = ?", (shot_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail="Shot not found.")
        rows = conn.execute(
            "SELECT * FROM shot_layers WHERE shot_id = ? ORDER BY layer_plane, z_order",
            (shot_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@router.post("/api/shots/{shot_id}/layers", status_code=201)
def create_layer(shot_id: str, payload: ShotLayerCreate):
    if payload.layer_plane not in VALID_PLANES:
        raise HTTPException(status_code=400, detail=f"Invalid layer_plane: {payload.layer_plane}")
    if payload.opacity < 0 or payload.opacity > 1:
        raise HTTPException(status_code=400, detail="opacity must be between 0 and 1.")
    conn = get_connection()
    try:
        _validate_shot_and_asset(conn, shot_id, payload.asset_id)
        layer_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        try:
            conn.execute(
                """INSERT INTO shot_layers (
                    id, shot_id, asset_id, layer_plane, z_order,
                    x, y, scale, rotation, opacity, parallax, visible,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (layer_id, shot_id, payload.asset_id, payload.layer_plane,
                 payload.z_order, payload.x, payload.y, payload.scale,
                 payload.rotation, payload.opacity, payload.parallax,
                 1 if payload.visible else 0, now, now),
            )
            conn.commit()
        except Exception as exc:
            conn.rollback()
            if "UNIQUE constraint failed" in str(exc):
                raise HTTPException(
                    status_code=409,
                    detail="Asset is already assigned to this shot/layer_plane.",
                )
            raise
        return dict(conn.execute("SELECT * FROM shot_layers WHERE id = ?", (layer_id,)).fetchone())
    finally:
        conn.close()


@router.patch("/api/shot-layers/{layer_id}")
def update_layer(layer_id: str, payload: ShotLayerUpdate):
    conn = get_connection()
    try:
        if conn.execute("SELECT id FROM shot_layers WHERE id = ?", (layer_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail="Shot layer not found.")
        updates, values = [], []
        if payload.layer_plane is not None:
            if payload.layer_plane not in VALID_PLANES:
                raise HTTPException(status_code=400, detail=f"Invalid layer_plane: {payload.layer_plane}")
            updates.append("layer_plane = ?"); values.append(payload.layer_plane)
        if payload.z_order is not None:
            updates.append("z_order = ?"); values.append(payload.z_order)
        if payload.x is not None:
            updates.append("x = ?"); values.append(payload.x)
        if payload.y is not None:
            updates.append("y = ?"); values.append(payload.y)
        if payload.scale is not None:
            updates.append("scale = ?"); values.append(payload.scale)
        if payload.rotation is not None:
            updates.append("rotation = ?"); values.append(payload.rotation)
        if payload.opacity is not None:
            if payload.opacity < 0 or payload.opacity > 1:
                raise HTTPException(status_code=400, detail="opacity must be between 0 and 1.")
            updates.append("opacity = ?"); values.append(payload.opacity)
        if payload.parallax is not None:
            updates.append("parallax = ?"); values.append(payload.parallax)
        if payload.visible is not None:
            updates.append("visible = ?"); values.append(1 if payload.visible else 0)
        if not updates:
            raise HTTPException(status_code=400, detail="No shot layer changes supplied.")
        updates.append("updated_at = ?"); values.append(datetime.now(timezone.utc).isoformat())
        values.append(layer_id)
        try:
            conn.execute(f"UPDATE shot_layers SET {', '.join(updates)} WHERE id = ?", values)
            conn.commit()
        except Exception as exc:
            conn.rollback()
            if "UNIQUE constraint failed" in str(exc):
                raise HTTPException(status_code=409, detail="Duplicate (shot_id, asset_id, layer_plane) combination.")
            raise
        return dict(conn.execute("SELECT * FROM shot_layers WHERE id = ?", (layer_id,)).fetchone())
    finally:
        conn.close()


@router.delete("/api/shot-layers/{layer_id}", status_code=204)
def delete_layer(layer_id: str):
    conn = get_connection()
    try:
        if conn.execute("SELECT id FROM shot_layers WHERE id = ?", (layer_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail="Shot layer not found.")
        conn.execute("DELETE FROM shot_layers WHERE id = ?", (layer_id,))
        conn.commit()
        return None
    finally:
        conn.close()
