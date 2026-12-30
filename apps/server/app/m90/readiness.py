"""M90 — Shot readiness / dependency validation."""
import os
from typing import Any, Dict, List
from . import db
from .ffmpeg import detect_ffmpeg

BASE = r'D:\RRAWStudio'


def _resolve_path(p: Any) -> str:
    if not p or not isinstance(p, str):
        return ''
    if os.path.isabs(p):
        return p if os.path.isfile(p) else ''
    cand = os.path.join(BASE, p)
    return cand if os.path.isfile(cand) else ''


def _asset_path(a: Dict[str, Any]) -> str:
    for k in ('image_path', 'file_path', 'path', 'asset_path', 'local_path'):
        v = a.get(k)
        if v:
            r = _resolve_path(v)
            if r: return r
    return ''


def compute_readiness(shot_id: str) -> Dict[str, Any]:
    conn = db.connect()
    blockers: List[Dict[str, str]] = []
    warnings: List[Dict[str, str]] = []
    deps: Dict[str, Any] = {}
    try:
        db.ensure_m90_tables(conn)
        shot_tbl = db.find_shot_table(conn)
        if not shot_tbl:
            blockers.append({"code": "NO_SHOT_TABLE", "message": "Shot table missing in DB"})
            return _finish(shot_id, blockers, warnings, deps, "unknown")

        shot = None
        for col in ('id', 'shot_id'):
            try:
                r = conn.execute(f"SELECT * FROM {shot_tbl} WHERE {col} = ?", (shot_id,)).fetchone()
                if r: shot = dict(r); break
            except Exception: pass
        if shot is None:
            blockers.append({"code": "SHOT_NOT_FOUND", "message": f"Shot {shot_id} not found"})
            return _finish(shot_id, blockers, warnings, deps, "not_found")

        deps['shot'] = {"table": shot_tbl}

        duration = None
        for k in ('duration', 'duration_seconds', 'duration_sec'):
            if k in shot and shot[k] is not None:
                try: duration = float(shot[k]); break
                except Exception: pass
        deps['duration'] = duration
        if duration is None or duration <= 0:
            blockers.append({"code": "DURATION_INVALID", "message": "Shot duration must be > 0"})

        scene_tbl = db.find_scene_table(conn)
        scene_id = shot.get('scene_id') or shot.get('scene')
        if scene_id and scene_tbl:
            try:
                r = conn.execute(f"SELECT * FROM {scene_tbl} WHERE id = ?", (scene_id,)).fetchone()
                deps['scene'] = {"id": scene_id, "found": bool(r)}
                if not r: warnings.append({"code": "SCENE_MISSING", "message": "Referenced scene not found"})
            except Exception as e:
                deps['scene'] = {"id": scene_id, "error": str(e)}
        else:
            deps['scene'] = {"id": scene_id, "found": bool(scene_tbl)}

        layer_tbl = db.find_layer_table(conn)
        layers = []
        if layer_tbl:
            try:
                layers = [dict(r) for r in conn.execute(f"SELECT * FROM {layer_tbl} WHERE shot_id = ?", (shot_id,)).fetchall()]
            except Exception: pass
        deps['layers'] = {"table": layer_tbl, "count": len(layers)}

        at=db.find_asset_table(conn); assets=[]; seen_asset_ids=set()
        if at:
            # 1) Legacy direct shot_id link (harmless if column absent)
            try:
                for _r in conn.execute(f"SELECT * FROM {at} WHERE shot_id=?",(shot_id,)).fetchall():
                    _d=dict(_r); _aid=_d.get('id')
                    if _aid not in seen_asset_ids:
                        seen_asset_ids.add(_aid); assets.append(_d)
            except Exception: pass
            # 2) Canonical: shot_layers.asset_id -> assets.id
            _lids=[_l.get('asset_id') for _l in layers if _l.get('asset_id')]
            if _lids:
                try:
                    _ph=','.join('?' for _ in _lids)
                    for _r in conn.execute(f"SELECT * FROM {at} WHERE id IN ({_ph})", tuple(_lids)).fetchall():
                        _d=dict(_r); _aid=_d.get('id')
                        if _aid not in seen_asset_ids:
                            seen_asset_ids.add(_aid); assets.append(_d)
                except Exception: pass
            # 3) Fallback: project-scoped (preserved)
            if not assets and shot.get('project_id'):
                try:
                    for _r in conn.execute(f"SELECT * FROM {at} WHERE project_id=?",(shot.get('project_id'),)).fetchall():
                        _d=dict(_r); _aid=_d.get('id')
                        if _aid not in seen_asset_ids:
                            seen_asset_ids.add(_aid); assets.append(_d)
                except Exception: pass
        deps["assets"]={"table":at,"count":len(assets)}

        # Count real visual files present
        visual_ok = 0
        for l in layers:
            if _asset_path(l): visual_ok += 1
        for a in assets:
            if _asset_path(a): visual_ok += 1
        deps['visual_files_present'] = visual_ok
        if visual_ok == 0:
            blockers.append({"code": "NO_VISUAL_ASSET",
                             "message": "No visual asset file exists on disk for this shot"})

        audio_tbl = db.find_audio_table(conn)
        audio = []
        if audio_tbl:
            try:
                audio = [dict(r) for r in conn.execute(f"SELECT * FROM {audio_tbl} WHERE shot_id = ?", (shot_id,)).fetchall()]
            except Exception: pass
        deps['audio'] = {"table": audio_tbl, "count": len(audio)}

        status = shot.get('status') or shot.get('approval_status') or shot.get('state')
        deps['approval_status'] = status
        if status in (None, '', 'draft', 'ai_suggested'):
            warnings.append({"code": "NOT_APPROVED",
                             "message": "Shot not marked as approved yet (warning only)"})

        ff = detect_ffmpeg()
        deps['ffmpeg'] = ff
        if not ff.get('available'):
            blockers.append({"code": "FFMPEG_ENVIRONMENT_BLOCKED",
                             "message": ff.get('message', 'FFmpeg unavailable')})

        return _finish(shot_id, blockers, warnings, deps, status or "unknown")
    finally:
        conn.close()


def _finish(shot_id, blockers, warnings, deps, stage):
    return {
        "ready": len(blockers) == 0,
        "blockers": blockers,
        "warnings": warnings,
        "shot_id": shot_id,
        "pipeline_stage": stage,
        "dependencies": deps,
    }