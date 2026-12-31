"""M100 - LLM Provider abstraction (mirrors VoiceProvider pattern).

Provider-agnostic, zero-money default. Configure via environment:
  RRAW_LLM_PROVIDER = manual | openai_compatible
  OPENAI_BASE_URL   = (for openai_compatible) e.g. https://api.example.com/v1
  OPENAI_API_KEY    = (optional)
  RRAW_LLM_MODEL    = (optional) e.g. gpt-4o-mini

No external call happens unless the user sets env vars.
"""
from __future__ import annotations
import json
import os
import urllib.request
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    def chat(self, messages: List[Dict[str, str]],
             context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        raise NotImplementedError


class ManualProvider(LLMProvider):
    """Zero-money default. Never calls any external API.
    Returns the assembled prompt so the user can copy/paste to any AI manually."""
    name = "manual"

    def chat(self, messages, context=None):
        prompt = "\n".join(
            f"[{m.get('role', 'user')}] {m.get('content', '')}" for m in messages
        )
        return {
            "provider": self.name,
            "status": "manual_required",
            "content": None,
            "prompt": prompt,
            "message": "No AI provider configured. Copy the prompt, get a reply, and paste it back.",
        }


class OpenAICompatibleProvider(LLMProvider):
    """Works with any OpenAI-compatible endpoint (self-hosted, free-tier, commercial).
    User configures via env vars. NOT mandatory - manual provider works without it."""
    name = "openai_compatible"

    def __init__(self, base_url=None, api_key=None, model=None, timeout=30):
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL", "")).rstrip("/")
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.model = model or os.environ.get("RRAW_LLM_MODEL", "gpt-4o-mini")
        self.timeout = timeout

    def chat(self, messages, context=None):
        if not self.base_url:
            return {"provider": self.name, "status": "unavailable",
                    "content": None, "error": "OPENAI_BASE_URL not set"}
        try:
            payload = {"model": self.model, "messages": messages}
            data = json.dumps(payload).encode("utf-8")
            headers = {"Content-Type": "application/json"}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            req = urllib.request.Request(
                f"{self.base_url}/chat/completions",
                data=data, headers=headers, method="POST",
            )
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                content = None
                try:
                    content = body["choices"][0]["message"]["content"]
                except Exception:
                    pass
                return {"provider": self.name, "status": "ok",
                        "content": content, "model": self.model}
        except Exception as exc:
            return {"provider": self.name, "status": "error",
                    "content": None, "error": str(exc)}


def get_llm_provider(name: Optional[str] = None) -> LLMProvider:
    key = (name or os.environ.get("RRAW_LLM_PROVIDER", "manual")).lower().strip()
    if key in ("openai", "openai_compatible", "openai-compatible"):
        return OpenAICompatibleProvider()
    return ManualProvider()
