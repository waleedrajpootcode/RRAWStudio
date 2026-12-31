"""G1 — AI Provider Onboarding.

Exposes provider status + step-by-step guides so users understand:
- Manual Web AI mode (default, zero-cost, works today)
- Optional provider configuration (env-var based, replaceable)
- Copy-paste workflow (manual mode)
- Provider is replaceable, user is final authority

No API key is required for the default workflow.
"""
import os
from fastapi import APIRouter, HTTPException, Query
from typing import Optional, Dict, Any

router = APIRouter()


def _read_env():
    return {
        "RRAW_LLM_PROVIDER": os.environ.get("RRAW_LLM_PROVIDER", ""),
        "OPENAI_BASE_URL": os.environ.get("OPENAI_BASE_URL", ""),
        "OPENAI_API_KEY_set": bool(os.environ.get("OPENAI_API_KEY")),
        "RRAW_LLM_MODEL": os.environ.get("RRAW_LLM_MODEL", ""),
    }


def _status_payload():
    env = _read_env()
    provider_val = (env["RRAW_LLM_PROVIDER"] or "manual").strip().lower()
    api_key_set = env["OPENAI_API_KEY_set"]
    base_url_set = bool(env["OPENAI_BASE_URL"])
    model_set = bool(env["RRAW_LLM_MODEL"])

    if provider_val in ("", "manual", "none"):
        mode = "manual"
        configured = False
    else:
        mode = provider_val
        configured = api_key_set and (base_url_set or provider_val == "openai")

    return {
        "mode": mode,
        "configured": configured,
        "manual_mode_available": True,
        "env": {
            "RRAW_LLM_PROVIDER": provider_val,
            "OPENAI_BASE_URL_set": base_url_set,
            "OPENAI_API_KEY_set": api_key_set,
            "RRAW_LLM_MODEL_set": model_set,
        },
        "requires_api_key_for_default_workflow": False,
        "provider_is_replaceable": True,
        "user_is_final_authority": True,
    }


MANUAL_GUIDE = {
    "mode": "manual",
    "title": "Manual Web AI Mode",
    "cost": "zero",
    "requires_api_key": False,
    "subscription_required": False,
    "summary": (
        "Use free web AI tools (DeepSeek Web, Gemini Web, Google AI Studio, "
        "ChatGPT Web, Claude Web) with copy/paste. RRAW AI is a creative "
        "partner, not an autonomous agent. No API key, no subscription."
    ),
    "providers_supported": [
        "DeepSeek Web", "Gemini Web", "Google AI Studio",
        "ChatGPT Web", "Claude Web", "any web AI interface"
    ],
    "workflow_steps": [
        {"step": 1, "title": "Pick a role",
         "action": "GET /api/ai/roles — choose one of the 10 role templates"},
        {"step": 2, "title": "Prepare prompt",
         "action": "POST /api/ai/roles/{role_id}/prepare with {context, question}"},
        {"step": 3, "title": "Copy prompt",
         "action": "Copy the 'prompt' field from the response"},
        {"step": 4, "title": "Paste in web AI",
         "action": "Open DeepSeek Web / Gemini Web / AI Studio and paste"},
        {"step": 5, "title": "Copy response",
         "action": "Copy the AI reply from the web tool"},
        {"step": 6, "title": "Submit for approval",
         "action": "POST /api/ai/chat with the response — user reviews and approves"}
    ],
    "principles": [
        "AI NEVER silently makes major creative decisions",
        "AI may flag weak pacing, continuity problems, weak motivation",
        "User remains final authority in every decision",
        "Manual mode is always available, even after provider is configured"
    ],
    "why_manual": (
        "Zero cost. No API key. No subscription. No credit card. "
        "Works today. Fully local. User controls every step."
    ),
}

OPTIONAL_PROVIDER_GUIDE = {
    "mode": "optional_provider",
    "title": "Optional Provider Mode",
    "cost": "provider-dependent (may be paid)",
    "requires_api_key": True,
    "subscription_required": "depends on provider",
    "summary": (
        "Configure an OpenAI-compatible LLM provider via environment variables. "
        "The provider is fully replaceable. Manual mode remains available."
    ),
    "providers_supported": [
        "OpenAI (api.openai.com)",
        "DeepSeek API (api.deepseek.com)",
        "Moonshot / Kimi",
        "Groq",
        "Any OpenAI-compatible endpoint"
    ],
    "env_vars": {
        "RRAW_LLM_PROVIDER": "openai (or 'manual' to return to default)",
        "OPENAI_BASE_URL": "e.g. https://api.openai.com/v1 or https://api.deepseek.com/v1",
        "OPENAI_API_KEY": "your API key (kept in env, never logged)",
        "RRAW_LLM_MODEL": "e.g. gpt-4o-mini, deepseek-chat"
    },
    "workflow_steps": [
        {"step": 1, "title": "Set env vars",
         "action": "Add the 4 env vars above to your shell, .env, or system environment"},
        {"step": 2, "title": "Restart backend",
         "action": "uvicorn picks up new env vars on restart"},
        {"step": 3, "title": "Verify",
         "action": "GET /api/ai/provider/status — confirm configured: true"}
    ],
    "notes": [
        "Manual mode remains fully available",
        "Provider can be swapped at any time — change env vars and restart",
        "No provider is hard-coded into the architecture",
        "Provider choice never overrides user authority"
    ],
    "provider_is_replaceable": True,
    "user_is_final_authority": True,
}


@router.get("/api/ai/provider/status")
def provider_status() -> Dict[str, Any]:
    """Report the current provider mode and configuration state (no secrets exposed)."""
    return _status_payload()


@router.get("/api/ai/provider/guide")
def provider_guide(mode: Optional[str] = Query(None, description="'manual' or 'provider' or 'both'")) -> Dict[str, Any]:
    """Return onboarding guide(s). Defaults to both manual + optional provider."""
    m = (mode or "both").strip().lower()
    if m in ("manual", "web", "default"):
        return {"mode": "manual", "guide": MANUAL_GUIDE}
    if m in ("provider", "openai", "optional", "api"):
        return {"mode": "optional_provider", "guide": OPTIONAL_PROVIDER_GUIDE}
    if m in ("both", "all", ""):
        return {
            "mode": "both",
            "manual": MANUAL_GUIDE,
            "optional_provider": OPTIONAL_PROVIDER_GUIDE,
            "recommendation": (
                "Start in manual mode. Configure a provider only if you have "
                "API access. Provider is optional — manual mode is fully functional."
            ),
        }
    raise HTTPException(400, "INVALID_MODE: " + str(m))


@router.get("/api/ai/provider/onboard")
def provider_onboard() -> Dict[str, Any]:
    """Full onboarding payload: current status + both guides + quick-start."""
    status = _status_payload()
    return {
        "status": status,
        "quick_start": (
            "Default mode is MANUAL (zero-cost, no API key). "
            "Pick a role from GET /api/ai/roles, then POST /api/ai/roles/{id}/prepare "
            "and copy the prompt into DeepSeek Web / Gemini Web / AI Studio. "
            "Paste the response back into RRAW for user approval. "
            "To upgrade to a provider, set the 4 env vars and restart — manual mode stays available."
        ),
        "guides": {
            "manual": MANUAL_GUIDE,
            "optional_provider": OPTIONAL_PROVIDER_GUIDE,
        },
        "principles": [
            "Zero-money friendly: default workflow requires no paid API",
            "AI is a creative partner, not an autonomous agent",
            "User is final authority — every change awaits explicit approval",
            "Provider is replaceable — no vendor lock-in",
            "Manual copy/paste workflow always works"
        ],
        "user_is_final_authority": True,
    }
