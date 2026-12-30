"""M90 — Character DNA / Universe context assembler (scoped, provider-agnostic)."""
import json
from . import db


def _fetch_characters(conn, shot_id, shot, max_chars=5):
    tbl = db.find_character_table(conn)
    if not tbl: return []
    ids = []
    for k in ('character_ids', 'characters', 'character_refs'):
        if k in shot and shot[k]:
            raw = shot[k]
            try:
                if isinstance(raw, str) and raw.strip().startswith('['):
                    ids = json.loads(raw)
                elif isinstance(raw, str):
                    ids = [x.strip() for x in raw.split(',') if x.strip()]
                else:
                    ids = list(raw) if raw else []
            except Exception:
                ids = []
            break
    results = []
    for cid in ids[:max_chars]:
        try:
            r = conn.execute(f"SELECT * FROM {tbl} WHERE id = ?", (cid,)).fetchone()
            if r: results.append(dict(r))
        except Exception:
            continue
    return results


def _fetch_universe(conn, project_id):
    tbl = db.find_universe_table(conn)
    if not tbl or not project_id: return None
    try:
        r = conn.execute(f"SELECT * FROM {tbl} WHERE project_id = ?", (project_id,)).fetchone()
        return dict(r) if r else None
    except Exception:
        return None


def assemble_shot_context(shot_id: str, max_chars: int = 5):
    conn = db.connect()
    try:
        shot_tbl = db.find_shot_table(conn)
        if not shot_tbl: return {"error": "NO_SHOT_TABLE"}
        shot = None
        for col in ('id', 'shot_id'):
            try:
                r = conn.execute(f"SELECT * FROM {shot_tbl} WHERE {col} = ?", (shot_id,)).fetchone()
                if r: shot = dict(r); break
            except Exception: pass
        if not shot: return {"error": "SHOT_NOT_FOUND"}

        chars = _fetch_characters(conn, shot_id, shot, max_chars)
        universe = _fetch_universe(conn, shot.get('project_id'))

        # Scoped prompt payload (avoid giant dumps)
        summaries = []
        for c in chars:
            summaries.append({
                "id": c.get('id'),
                "name": c.get('name') or c.get('character_name'),
                "identity": c.get('identity') or c.get('description'),
                "appearance": c.get('appearance'),
                "clothing": c.get('clothing') or c.get('outfit'),
                "colors": c.get('colors') or c.get('color_palette'),
                "style": c.get('visual_style') or c.get('style'),
                "references": c.get('references') or c.get('reference_images'),
            })

        return {
            "shot_id": shot_id,
            "shot_summary": {
                "id": shot.get('id') or shot.get('shot_id'),
                "duration": shot.get('duration') or shot.get('duration_seconds'),
                "description": shot.get('description') or shot.get('prompt'),
            },
            "characters": summaries,
            "universe": universe,
            "character_lock": bool(summaries),
            "scope": "shot",
            "max_characters": max_chars,
        }
    finally:
        conn.close()