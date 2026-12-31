"""M100 - Subtitle generation from shot dialogue.

Additive. Writes .srt files under storage/subtitles/<shot_id>.srt.
FFmpeg burn path is separate - renderer can consume the .srt path.
"""
from __future__ import annotations
import json
import re
from pathlib import Path
from typing import List

from fastapi import APIRouter, HTTPException

from ..db.connection import get_connection

router = APIRouter(prefix="/api/shots/{shot_id}/subtitles", tags=["subtitles"])

# Project root -> storage/subtitles/
_SUB_DIR = Path(__file__).resolve().parents[4] / "storage" / "subtitles"


def _srt_ts(seconds: float) -> str:
    if seconds < 0:
        seconds = 0
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int(round((seconds - int(seconds)) * 1000))
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _parse_dialogue(raw: str) -> List[dict]:
    """Accepts:
       - JSON array of {character, text, start?, duration?}
       - JSON object with 'lines' key
       - Plain text (each non-empty line = one subtitle, character='')
    """
    if not raw or not raw.strip():
        return []
    txt = raw.strip()
    try:
        parsed = json.loads(txt)
        if isinstance(parsed, dict) and "lines" in parsed:
            parsed = parsed["lines"]
        if isinstance(parsed, list):
            out = []
            for item in parsed:
                if isinstance(item, dict):
                    out.append({
                        "character": str(item.get("character", "")),
                        "text": str(item.get("text", "")).strip(),
                        "start": item.get("start"),
                        "duration": item.get("duration"),
                    })
            return [x for x in out if x["text"]]
    except Exception:
        pass
    lines = [ln.strip() for ln in re.split(r"[\r\n]+", txt) if ln.strip()]
    return [{"character": "", "text": ln, "start": None, "duration": None} for ln in lines]


def _build_srt_entries(lines: List[dict], total_duration: float) -> List[dict]:
    """Distribute timing evenly if not provided."""
    n = len(lines)
    if n == 0:
        return []
    out = []
    cursor = 0.0
    default_slot = (total_duration or (n * 3.0)) / n
    for i, ln in enumerate(lines, 1):
        if ln.get("start") is not None:
            start = float(ln["start"])
            dur = float(ln.get("duration") or default_slot)
        else:
            start = cursor
            dur = float(ln.get("duration") or default_slot)
        end = start + max(0.5, dur)
        text = ln["text"]
        if ln["character"]:
            text = f"{ln['character']}: {text}"
        out.append({"index": i, "start": start, "end": end, "text": text})
        cursor = end
    return out


def _to_srt(entries: List[dict]) -> str:
    blocks = []
    for e in entries:
        blocks.append(
            f"{e['index']}\n{_srt_ts(e['start'])} --> {_srt_ts(e['end'])}\n{e['text']}\n"
        )
    return "\n".join(blocks)


@router.post("/generate")
def generate_subtitles(shot_id: str):
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, dialogue, duration FROM shots WHERE id = ?", (shot_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Shot not found")
        dialogue_raw = row["dialogue"] or ""
        duration = float(row["duration"] or 10.0)
    finally:
        conn.close()

    lines = _parse_dialogue(dialogue_raw)
    if not lines:
        raise HTTPException(status_code=400, detail="Shot has no dialogue to subtitle")

    entries = _build_srt_entries(lines, duration)
    srt = _to_srt(entries)

    _SUB_DIR.mkdir(parents=True, exist_ok=True)
    out_path = _SUB_DIR / f"{shot_id}.srt"
    out_path.write_text(srt, encoding="utf-8")

    return {
        "success": True,
        "shot_id": shot_id,
        "subtitle_path": str(out_path),
        "line_count": len(entries),
        "entries": entries,
        "note": "SRT generated. FFmpeg renderer can burn this via -vf subtitles=<path>.",
    }


@router.get("")
def get_subtitles(shot_id: str):
    out_path = _SUB_DIR / f"{shot_id}.srt"
    if not out_path.exists():
        return {"exists": False, "shot_id": shot_id}
    return {"exists": True, "shot_id": shot_id,
            "subtitle_path": str(out_path),
            "content": out_path.read_text(encoding="utf-8")}
