"""M90 — FastAPI router."""
from typing import Any, Dict, Optional, List
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .ffmpeg import detect_ffmpeg
from .readiness import compute_readiness
from .renderer import execute_render, retry_render, attempt_history
from .export import plan_export, list_exports, approve_export
from .context import assemble_shot_context
from . import db

router = APIRouter(prefix='/api/m90', tags=['M90 Production'])


class ExportRequest(BaseModel):
    project_id: Optional[str] = None
    episode_id: Optional[str] = None
    export_type: str = 'episode'
    aspect_ratio: str = '16:9'
    shot_ids: Optional[List[str]] = None


@router.get('/health')
def m90_health() -> Dict[str, Any]:
    return {"module": "M90 Production Core", "status": "ok",
            "ffmpeg": detect_ffmpeg()}


@router.get('/ffmpeg/status')
def ffmpeg_status() -> Dict[str, Any]:
    return detect_ffmpeg()


@router.get('/readiness/{shot_id}')
def readiness(shot_id: str) -> Dict[str, Any]:
    return compute_readiness(shot_id)


@router.post('/render/{shot_id}')
def render_shot(shot_id: str, force: bool = False) -> Dict[str, Any]:
    r = execute_render(shot_id, force=force)
    if not r.get('success') and r.get('error') == 'SHOT_NOT_FOUND':
        raise HTTPException(status_code=404, detail="Shot not found")
    return r


@router.post('/render/{shot_id}/retry')
def retry(shot_id: str) -> Dict[str, Any]:
    r = retry_render(shot_id)
    if r.get('error') == 'NO_PREVIOUS_ATTEMPT':
        raise HTTPException(status_code=409, detail="No previous render attempt")
    return r


@router.get('/render/{shot_id}/attempts')
def attempts(shot_id: str) -> Dict[str, Any]:
    return {"shot_id": shot_id, "attempts": attempt_history(shot_id)}


@router.get('/context/{shot_id}')
def context(shot_id: str) -> Dict[str, Any]:
    return assemble_shot_context(shot_id)


@router.post('/export/plan')
def create_export_plan(req: ExportRequest) -> Dict[str, Any]:
    return plan_export(req.project_id, req.episode_id, req.export_type,
                       req.aspect_ratio, req.shot_ids)


@router.get('/export/list')
def exports_list(project_id: Optional[str] = None) -> Dict[str, Any]:
    return {"plans": list_exports(project_id)}


@router.post('/export/{plan_id}/approve')
def approve_plan(plan_id: str) -> Dict[str, Any]:
    r = approve_export(plan_id)
    if not r.get('success') and r.get('error') == 'PLAN_NOT_FOUND':
        raise HTTPException(status_code=404, detail="Export plan not found")
    return r


@router.post('/schema/ensure')
def ensure_schema() -> Dict[str, Any]:
    conn = db.connect()
    try:
        db.ensure_m90_tables(conn)
        return {"success": True, "message": "M90 tables ensured"}
    finally:
        conn.close()

@router.post("/export/{plan_id}/execute")
def execute_export(plan_id: str, project_id: Optional[str] = None) -> Dict[str, Any]:
    from .export import execute_export_plan
    return execute_export_plan(project_id or "", plan_id)
