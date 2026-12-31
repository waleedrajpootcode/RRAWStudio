"""M100 - AI Partner router.

Conversational creative partner - NOT autonomous agent.
Human approval is always required. Provider-agnostic.
All external AI calls go through LLMProvider abstraction.
"""
from __future__ import annotations
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..db.connection import get_connection
from ..services.llm_provider import get_llm_provider
from ..services.memory_service import (
    store_story_memory, retrieve_relevant_memory, check_similarity,
)

router = APIRouter(prefix="/api/ai", tags=["ai-partner"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ChatRequest(BaseModel):
    project_id: Optional[str] = None
    message: str
    role: str = "user"
    provider: Optional[str] = None


class StoryProposeRequest(BaseModel):
    project_id: str
    idea: str
    target_duration_minutes: Optional[float] = None
    genre: Optional[str] = None
    mood: Optional[str] = None


class LengthAnalyzeRequest(BaseModel):
    idea: str = ""
    target_duration_minutes: float
    estimated_scene_count: Optional[int] = None
    project_id: Optional[str] = None
    episode_id: Optional[str] = None
    story_text: Optional[str] = None
    scene_summaries: Optional[List[str]] = None
    dialogue_lines: Optional[List[str]] = None
    action_beats: Optional[List[str]] = None
    current_estimated_minutes: Optional[float] = None
    provider: Optional[str] = None
    use_ai: bool = True


def _build_partner_context(project_id: str) -> Dict[str, Any]:
    """Scoped context: universe + characters + recent memory. Never giant dumps."""
    if not project_id:
        return {}
    conn = get_connection()
    try:
        ctx: Dict[str, Any] = {}
        u = conn.execute(
            "SELECT premise, genre, tone, visual_style, world_rules, lore FROM universes WHERE project_id = ?",
            (project_id,),
        ).fetchone()
        if u:
            ctx["universe"] = dict(u)
        chars = conn.execute(
            "SELECT * FROM characters WHERE project_id = ? LIMIT 10",
            (project_id,),
        ).fetchall()
        ctx["characters"] = [dict(c) for c in chars]
        mem = retrieve_relevant_memory(project_id, query_text="", limit=5)
        ctx["recent_memory"] = [{"summary": m.get("summary"),
                                  "themes": m.get("themes")} for m in mem]
        return ctx
    finally:
        conn.close()


@router.post("/chat")
def ai_chat(req: ChatRequest):
    """One conversational turn. Stores both user + assistant messages."""
    if not req.message or not req.message.strip():
        raise HTTPException(status_code=400, detail="message is required")

    context = _build_partner_context(req.project_id) if req.project_id else {}
    system_msg = (
        "You are RRAW AI Partner - a professional creative partner for animation production. "
        "You suggest, analyze, and explain - but NEVER silently make major creative decisions. "
        "Always wait for user approval. Be concise and structured. "
        "If the user asks about production length, reason explicitly about whether the material "
        "is enough or too short/long, and recommend options - do not silently change the user's request."
    )
    messages = [
        {"role": "system", "content": system_msg},
        {"role": "system", "content": "PROJECT_CONTEXT: " + json.dumps(context)},
        {"role": "user", "content": req.message},
    ]

    provider = get_llm_provider(req.provider)
    result = provider.chat(messages, context=context)

    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO ai_conversations (id, project_id, role, content, context_json, created_at) VALUES (?,?,?,?,?,?)",
            (str(uuid.uuid4()), req.project_id, "user", req.message,
             json.dumps(context), _now()),
        )
        assistant_content = result.get("content") or result.get("prompt") or ""
        conn.execute(
            "INSERT INTO ai_conversations (id, project_id, role, content, context_json, created_at) VALUES (?,?,?,?,?,?)",
            (str(uuid.uuid4()), req.project_id, "assistant", assistant_content,
             json.dumps({"provider": result.get("provider"), "status": result.get("status")}), _now()),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "success": True,
        "provider": result.get("provider"),
        "status": result.get("status"),
        "content": result.get("content"),
        "prompt": result.get("prompt"),
        "message": result.get("message"),
        "context_used": {
            "universe": bool(context.get("universe")),
            "characters": len(context.get("characters", [])),
            "recent_memory": len(context.get("recent_memory", [])),
        },
    }


@router.get("/conversations/{project_id}")
def list_conversations(project_id: str, limit: int = 50):
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM ai_conversations WHERE project_id = ? ORDER BY created_at DESC LIMIT ?",
            (project_id, limit),
        ).fetchall()
        return {"conversations": [dict(r) for r in rows]}
    finally:
        conn.close()


@router.post("/story/propose")
def story_propose(req: StoryProposeRequest):
    """Propose a structured story - NOT auto-applied. User must approve."""
    context = _build_partner_context(req.project_id)
    sim = check_similarity(req.project_id, req.idea)

    instructions = (
        "Propose a structured story based on the user's idea. Return JSON with keys: "
        "title, logline, chapters (array of {title, summary, estimated_scenes}), "
        "estimated_total_scenes, estimated_runtime_minutes, characters_needed (array), "
        "visual_requirements (array), pacing_note, complexity_note. "
        "If target_duration_minutes is provided, reason explicitly about whether the "
        "current material fits, is too short, or too long - and explain."
    )
    user_payload = {
        "idea": req.idea,
        "target_duration_minutes": req.target_duration_minutes,
        "genre": req.genre,
        "mood": req.mood,
        "similarity_check": sim,
    }
    messages = [
        {"role": "system", "content": instructions},
        {"role": "system", "content": "PROJECT_CONTEXT: " + json.dumps(context)},
        {"role": "user", "content": json.dumps(user_payload)},
    ]

    provider = get_llm_provider()
    result = provider.chat(messages, context=context)

    return {
        "success": True,
        "status": result.get("status"),
        "provider": result.get("provider"),
        "proposal": result.get("content"),
        "prompt": result.get("prompt"),
        "similarity": sim,
        "approval_required": True,
        "message": result.get("message") or "Proposal ready. Review, then approve via /api/ai/story/approve or edit manually.",
    }


@router.post("/story/approve")
def story_approve(project_id: str, story_json: Dict[str, Any], episode_id: Optional[str] = None):
    import json, sqlite3, uuid
    from datetime import datetime, timezone
    payload = story_json.get("story") if isinstance(story_json.get("story"), dict) else story_json
    cols = ("concept","logline","theme","summary","genre","tone","narrative_direction")
    vals = {c: ("" if payload.get(c) is None else (payload.get(c) if isinstance(payload.get(c), str) else json.dumps(payload.get(c)))) for c in cols}
    if not vals["summary"]:
        alt = payload.get("synopsis") or payload.get("description")
        if alt is not None:
            vals["summary"] = alt if isinstance(alt, str) else json.dumps(alt)
    now = datetime.now(timezone.utc).isoformat()
    status = str(payload.get("status") or "approved")
    conn = sqlite3.connect(r"D:\RRAWStudio\storage\rraw.sqlite3")
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute("SELECT id FROM stories WHERE project_id = ? ORDER BY rowid ASC LIMIT 1", (project_id,)).fetchone()
        if row:
            story_id = row["id"]
            conn.execute("UPDATE stories SET concept=?, logline=?, theme=?, summary=?, genre=?, tone=?, narrative_direction=?, status=?, updated_at=? WHERE id=? AND project_id=?", (vals["concept"],vals["logline"],vals["theme"],vals["summary"],vals["genre"],vals["tone"],vals["narrative_direction"],status,now,story_id,project_id))
        else:
            story_id = str(uuid.uuid4())
            conn.execute("INSERT INTO stories (id,project_id,concept,logline,theme,summary,genre,tone,narrative_direction,status,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (story_id,project_id,vals["concept"],vals["logline"],vals["theme"],vals["summary"],vals["genre"],vals["tone"],vals["narrative_direction"],status,now,now))
        conn.commit()
    finally:
        conn.close()
    mem = store_story_memory(
        project_id, episode_id=episode_id, kind="approved_story",
        summary=story_json.get("logline", ""),
        key_events=json.dumps(story_json.get("chapters", [])),
        themes=json.dumps(story_json.get("themes", [])),
    )
    memory_id = mem.get("id") if isinstance(mem, dict) else getattr(mem, "id", mem)
    return {"success": True, "story_id": story_id, "memory_id": memory_id}

def _gather_length_context(
    project_id: Optional[str],
    episode_id: Optional[str],
) -> Dict[str, Any]:
    """Read-only, scoped production context for length reasoning."""
    if not project_id:
        return {}

    conn = get_connection()
    try:
        ctx: Dict[str, Any] = {}

        story = conn.execute(
            """SELECT concept, logline, theme, summary, genre, tone, narrative_direction
               FROM stories WHERE project_id = ? LIMIT 1""",
            (project_id,),
        ).fetchone()
        if story:
            ctx["story"] = dict(story)

        episode = None
        if episode_id:
            episode = conn.execute(
                """SELECT id, episode_number, title, summary
                   FROM episodes WHERE id = ? LIMIT 1""",
                (episode_id,),
            ).fetchone()
        else:
            episode = conn.execute(
                """SELECT id, episode_number, title, summary
                   FROM episodes WHERE project_id = ?
                   ORDER BY episode_number LIMIT 1""",
                (project_id,),
            ).fetchone()
        if episode:
            ctx["episode"] = dict(episode)

        episode_ref = episode["id"] if episode else episode_id

        if episode_ref:
            chapters = conn.execute(
                """SELECT id, chapter_number, title, summary
                   FROM chapters WHERE episode_id = ?
                   ORDER BY chapter_number""",
                (episode_ref,),
            ).fetchall()
        else:
            chapters = conn.execute(
                """SELECT id, chapter_number, title, summary
                   FROM chapters WHERE project_id = ?
                   ORDER BY chapter_number""",
                (project_id,),
            ).fetchall()

        ctx["chapters"] = [dict(row) for row in chapters]

        chapter_ids = [row["id"] for row in chapters]
        scenes: List[Dict[str, Any]] = []
        if chapter_ids:
            placeholders = ",".join("?" for _ in chapter_ids)
            rows = conn.execute(
                f"""SELECT id, scene_number, title, location, actions, dialogue, emotion
                    FROM scenes
                    WHERE chapter_id IN ({placeholders})
                    ORDER BY scene_number""",
                tuple(chapter_ids),
            ).fetchall()
            scenes = [dict(row) for row in rows]
        else:
            rows = conn.execute(
                """SELECT id, scene_number, title, location, actions, dialogue, emotion
                   FROM scenes WHERE project_id = ?
                   ORDER BY scene_number""",
                (project_id,),
            ).fetchall()
            scenes = [dict(row) for row in rows]

        ctx["scenes"] = scenes

        scene_ids = [scene["id"] for scene in scenes]
        shots: List[Dict[str, Any]] = []
        if scene_ids:
            placeholders = ",".join("?" for _ in scene_ids)
            rows = conn.execute(
                f"""SELECT id, title, duration, dialogue
                    FROM shots
                    WHERE scene_id IN ({placeholders})
                    ORDER BY id""",
                tuple(scene_ids),
            ).fetchall()
            shots = [dict(row) for row in rows]
        else:
            rows = conn.execute(
                """SELECT id, title, duration, dialogue
                   FROM shots WHERE project_id = ?
                   ORDER BY id""",
                (project_id,),
            ).fetchall()
            shots = [dict(row) for row in rows]

        ctx["shots"] = shots

        try:
            partner = _build_partner_context(project_id)
            if partner:
                ctx["universe_characters"] = partner
        except Exception:
            ctx["universe_characters"] = {}

        return ctx
    except Exception:
        # Length analysis must remain usable even if optional DB context is unavailable.
        return {}
    finally:
        conn.close()


def _length_words(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, (list, tuple)):
        return sum(_length_words(item) for item in value)
    return len(str(value).split())


@router.post("/length/analyze")
def length_analyze(req: LengthAnalyzeRequest):
    """AI-assisted length reasoning with deterministic zero-cost fallback."""
    if req.target_duration_minutes <= 0:
        raise HTTPException(status_code=400, detail="target_duration_minutes must be > 0")

    db_context = _gather_length_context(req.project_id, req.episode_id)

    story = db_context.get("story", {})
    db_scenes = db_context.get("scenes", [])
    db_shots = db_context.get("shots", [])

    story_text_parts = [
        req.idea or "",
        req.story_text or "",
        story.get("concept", ""),
        story.get("logline", ""),
        story.get("summary", ""),
    ]
    story_word_count = sum(_length_words(x) for x in story_text_parts)

    if req.estimated_scene_count is not None and req.estimated_scene_count > 0:
        scene_count = req.estimated_scene_count
    elif req.scene_summaries:
        scene_count = len(req.scene_summaries)
    else:
        scene_count = len(db_scenes)

    scene_texts = list(req.scene_summaries or [])
    if not scene_texts:
        scene_texts = [
            " ".join(
                str(scene.get(key) or "")
                for key in ("title", "actions", "dialogue", "emotion")
            )
            for scene in db_scenes
        ]

    dialogue_words = _length_words(req.dialogue_lines or [])
    if not dialogue_words:
        dialogue_words = sum(_length_words(scene.get("dialogue")) for scene in db_scenes)
    if not dialogue_words:
        dialogue_words = sum(_length_words(shot.get("dialogue")) for shot in db_shots)

    action_words = _length_words(req.action_beats or [])
    if not action_words:
        action_words = sum(_length_words(scene.get("actions")) for scene in db_scenes)

    shot_count = len(db_shots)
    measured_shot_minutes = sum(
        max(0.0, float(shot.get("duration") or 0)) / 60.0
        for shot in db_shots
    )

    if scene_count > 0:
        scene_density = (dialogue_words + action_words) / scene_count
    else:
        scene_density = 0.0

    dialogue_volume = (
        "heavy" if dialogue_words >= max(1, scene_count * 180)
        else "moderate" if dialogue_words >= max(1, scene_count * 60)
        else "low"
    )

    action_density = (
        "heavy" if action_words >= max(1, scene_count * 180)
        else "moderate" if action_words >= max(1, scene_count * 60)
        else "low"
    )

    if req.current_estimated_minutes is not None and req.current_estimated_minutes >= 0:
        current_estimated_minutes = float(req.current_estimated_minutes)
    elif measured_shot_minutes > 0:
        current_estimated_minutes = measured_shot_minutes
    elif scene_count > 0:
        current_estimated_minutes = scene_count * 1.5
    else:
        current_estimated_minutes = story_word_count / 180.0

    target = float(req.target_duration_minutes)
    recommended_min_scenes = max(1, int(round(target / 1.5)))

    ratio = current_estimated_minutes / target if target > 0 else 0.0

    if ratio < 0.70:
        verdict = "too_short"
    elif ratio > 1.50:
        verdict = "too_long"
    else:
        verdict = "balanced"

    if scene_count == 0 and story_word_count < max(120, int(target * 180)):
        verdict = "too_short"

    if verdict == "too_short":
        pacing_assessment = "sparse" if scene_density < 120 else "rushed"
    elif verdict == "too_long":
        pacing_assessment = "padded" if scene_density < 120 else "balanced"
    else:
        pacing_assessment = (
            "rushed" if scene_density > 360
            else "sparse" if scene_density < 60
            else "balanced"
        )

    additional_scenes_justified = (
        verdict == "too_short"
        and target >= 3
        and scene_count < recommended_min_scenes
    )

    if verdict == "too_short":
        if additional_scenes_justified:
            recommended_action = "add_scene"
        else:
            recommended_action = "expand"
    elif verdict == "too_long":
        recommended_action = "remove_scene" if scene_count > recommended_min_scenes else "shorten"
    elif pacing_assessment == "rushed":
        recommended_action = "redistribute_content"
    elif pacing_assessment == "padded":
        recommended_action = "shorten"
    else:
        recommended_action = "keep_current_length"

    recommendations: List[str] = []

    if verdict == "too_short":
        recommendations.append(
            f"Expand the material toward approximately {target:g} minutes before approval."
        )
        if additional_scenes_justified:
            recommendations.append(
                f"Consider adding {max(1, recommended_min_scenes - scene_count)} scene(s) to support the target length."
            )
        if dialogue_volume == "low":
            recommendations.append("Consider adding purposeful dialogue where character or story development benefits from it.")
        if action_density == "low":
            recommendations.append("Consider adding meaningful action beats rather than padding scenes.")
    elif verdict == "too_long":
        recommendations.append(
            f"Consider reducing material toward approximately {target:g} minutes before approval."
        )
        recommendations.append("Look for repeated beats, low-value transitions, or scenes that can be compressed.")
        if scene_count > recommended_min_scenes:
            recommendations.append("Review whether every scene is necessary for the intended narrative arc.")
    else:
        recommendations.append("Current material is broadly compatible with the requested target length.")
        if pacing_assessment == "rushed":
            recommendations.append("Redistribute dense dialogue/action across scenes before approval.")
        elif pacing_assessment == "padded":
            recommendations.append("Trim low-value pauses or repeated beats before approval.")
        else:
            recommendations.append("Keep the current length unless creative review identifies a pacing issue.")

    deterministic = {
        "success": True,
        "verdict": verdict,
        "target_duration_minutes": target,
        "estimated_scenes": scene_count,
        "recommended_min_scenes": recommended_min_scenes,
        "note": (
            f"Estimated {current_estimated_minutes:.2f} min against {target:.2f} min target; "
            f"{scene_count} scene(s), {shot_count} shot(s)."
        ),
        "user_decision_required": True,
        "approval_required": True,
        "auto_applied": False,
        "pacing_assessment": pacing_assessment,
        "recommended_action": recommended_action,
        "additional_scenes_justified": additional_scenes_justified,
        "recommendations": recommendations,
        "metrics": {
            "story_word_count": story_word_count,
            "scene_count": scene_count,
            "shot_count": shot_count,
            "measured_shot_minutes": round(measured_shot_minutes, 4),
            "dialogue_word_count": dialogue_words,
            "action_word_count": action_words,
            "scene_density": round(scene_density, 2),
            "dialogue_volume": dialogue_volume,
            "action_density": action_density,
            "current_estimated_minutes": round(current_estimated_minutes, 4),
        },
    }

    deterministic["ai_status"] = "disabled"
    deterministic["ai_provider"] = None
    deterministic["manual_prompt"] = None
    deterministic["ai_reasoning"] = None

    if req.use_ai:
        ai_context = {
            "deterministic_analysis": deterministic,
            "production_context": db_context,
        }

        messages = [
            {
                "role": "system",
                "content": (
                    "You are RRAW AI Partner, a professional creative length-reasoning assistant. "
                    "Analyze only; never silently rewrite, add, remove, or modify story data. "
                    "Always wait for user approval. Return JSON when possible with keys: "
                    "pacing_assessment, recommended_action, additional_scenes_justified, "
                    "reasoning, recommendations. recommended_action MUST be exactly one of: "
                    "shorten, expand, add_scene, remove_scene, redistribute_content, "
                    "keep_current_length. End your reasoning by explicitly awaiting user approval."
                ),
            },
            {
                "role": "user",
                "content": (
                    "Analyze story length, scene count, scene density, dialogue volume, action density, "
                    "expected pacing, target versus estimated duration, rushed versus padded feel, "
                    "whether extra scenes are justified, and recommend one action only. "
                    "Do not rewrite silently.\n\n"
                    + json.dumps(ai_context, ensure_ascii=False, default=str)
                ),
            },
        ]

        try:
            provider = get_llm_provider(req.provider)
            result = provider.chat(messages, context=ai_context)
            status = result.get("status") if isinstance(result, dict) else None

            if status == "manual_required":
                deterministic["ai_status"] = "manual_required"
                deterministic["ai_provider"] = "manual"
                deterministic["manual_prompt"] = result.get("prompt")
            elif status == "ok":
                raw = result.get("content", result.get("response", result.get("text", "")))
                parsed: Any = raw
                if isinstance(raw, str):
                    try:
                        parsed = json.loads(raw)
                    except Exception:
                        parsed = raw
                deterministic["ai_status"] = "ok"
                deterministic["ai_provider"] = result.get("provider")
                deterministic["ai_reasoning"] = parsed
            else:
                deterministic["ai_status"] = "fallback"
                deterministic["ai_error"] = (
                    result.get("error", "AI provider unavailable")
                    if isinstance(result, dict)
                    else "AI provider unavailable"
                )
        except Exception as exc:
            deterministic["ai_status"] = "fallback"
            deterministic["ai_error"] = str(exc)

    return deterministic

