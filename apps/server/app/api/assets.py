from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from ..db.connection import get_connection
from ..services import asset_service

router = APIRouter(tags=["assets"])


class AssetImportPayload(BaseModel):
    source_path: str
    name: str | None = None
    purpose: str | None = None
    approval_status: str = "draft"


class AssetUpdatePayload(BaseModel):
    name: str | None = None
    purpose: str | None = None
    approval_status: str | None = None


@router.get("/api/projects/{project_id}/assets")
def list_project_assets(
    project_id: str,
    asset_type: str | None = Query(None),
    purpose: str | None = Query(None),
    technical_status: str | None = Query(None),
    approval_status: str | None = Query(None),
):
    conn = get_connection()
    try:
        if conn.execute("SELECT id FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail="Project not found.")
    finally:
        conn.close()
    return asset_service.list_assets(project_id, {
        "asset_type": asset_type, "purpose": purpose,
        "technical_status": technical_status, "approval_status": approval_status,
    })


@router.post("/api/projects/{project_id}/assets/import", status_code=201)
def import_project_asset(project_id: str, payload: AssetImportPayload):
    if payload.purpose and payload.purpose not in asset_service.VALID_PURPOSES:
        raise HTTPException(status_code=400, detail="Invalid purpose.")
    if payload.approval_status and payload.approval_status not in asset_service.VALID_APPROVAL:
        raise HTTPException(status_code=400, detail="Invalid approval_status.")
    try:
        return asset_service.import_asset(
            project_id=project_id,
            source_path=payload.source_path,
            name=payload.name,
            purpose=payload.purpose,
            approval_status=payload.approval_status,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/assets/{asset_id}")
def get_asset(asset_id: str):
    asset = asset_service.get_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found.")
    return asset


@router.patch("/api/assets/{asset_id}")
def update_asset(asset_id: str, payload: AssetUpdatePayload):
    if payload.purpose is not None and payload.purpose not in asset_service.VALID_PURPOSES:
        raise HTTPException(status_code=400, detail="Invalid purpose.")
    if payload.approval_status is not None and payload.approval_status not in asset_service.VALID_APPROVAL:
        raise HTTPException(status_code=400, detail="Invalid approval_status.")
    if payload.name is not None and not payload.name.strip():
        raise HTTPException(status_code=400, detail="Asset name cannot be empty.")
    changes = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not changes:
        raise HTTPException(status_code=400, detail="No asset changes supplied.")
    asset = asset_service.update_asset(asset_id, changes)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found.")
    return asset
