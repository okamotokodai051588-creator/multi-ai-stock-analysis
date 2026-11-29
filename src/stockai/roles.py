"""AI roles and providers.

Four roles analyze the same data pack independently:
- chatgpt:   comprehensive company analysis and valuation
- claude:    financial risk and the bear case
- gemini:    industry trends and long-term growth
- deepseek:  quantitative analysis and an independent view

Mode A (fully free) assignment:
- gemini role   -> Gemini API free tier (GEMINI_API_KEY, Google AI Studio)
- other roles   -> OpenRouter free models (OPENROUTER_API_KEY)
With no key set, a role falls back to the built-in provider, which produces
a clearly labeled template analysis from the data pack. It never pretends
to be a real external model.
"""

from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass


@dataclass
class Role:
    key: str
    display: str
    mission: str
    provider: str  # "gemini", "openrouter" or "builtin"
    model: str | None = None


ROLES: list[Role] = [
    # OpenRouter's free catalog rotates; these model IDs were live on
    # 2026-11-29. If a role starts failing, pick a current ":free" model
    # from https://openrouter.ai/models and update the ID here.
    Role("chatgpt", "ChatGPT role (comprehensive)",
         "Assess the business as a whole and judge whether the valuation is fair.",
         "openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free"),
    Role("claude", "Claude role (risk)",
         "Attack the bull case. Focus on debt, cash flow quality and downside scenarios.",
         "openrouter", "google/gemma-4-31b-it:free"),
    Role("gemini", "Gemini role (industry and growth)",
         "Judge industry trends, competitive position and 3 to 5 year growth durability.",
         "gemini", "gemini-3.5-flash-lite"),
    Role("deepseek", "DeepSeek role (quantitative)",
         "Ignore the story. Recompute the multiples and scenario targets and flag any number that does not add up.",
         "openrouter", "baidu/ernie-5.5-flash-preview:free"),
]

OUTPUT_INSTRUCTION = (
    "Reply with one JSON object only, no markdown fences: "
    '{"rating": "bullish|neutral|bearish", '
    '"targets": {"bull": number, "base": number, "bear": number}, '
    '"thesis": "2-3 sentences", "risks": ["..."], "confidence": 0.0-1.0}'
)


def _post_json(url: str, payload: dict, headers: dict) -> dict:
    """POST JSON. Prefer requests when available: some providers answer
    with chunked streaming responses that urllib cuts off mid-body
    (IncompleteRead) in restricted networks."""
    try:
        import requests

        resp = requests.post(url, json=payload, headers=headers, timeout=120)
        resp.raise_for_status()
        return resp.json()
    except ImportError:
        pass
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read())


class BuiltinProvider:
    """Deterministic fallback. Labeled as built-in in every report."""

    name = "builtin"

    def analyze(self, role: Role, prompt: str, data_pack: dict) -> dict:
        m = data_pack["metrics"]
        t = data_pack["scenario_targets"]
        per = m.get("per")
        rating = "neutral"
        if per is not None and per < 20:
            rating = "bullish"
        elif per is not None and per > 40:
            rating = "bearish"
        if role.key == "claude":
            rating = "bearish" if rating == "bullish" else rating
        return {
            "rating": rating,
            "targets": {"bull": t.get("bull"), "base": t.get("base"), "bear": t.get("bear")},
            "thesis": (
                f"[built-in template, not an external AI] {role.mission} "
                f"PER is {per}, revenue CAGR is {m.get('revenue_cagr')}, "
                f"FCF margin is {m.get('fcf_margin')}."
            ),
            "risks": ["Template analysis only. Connect a real API key for a model view."],
            "confidence": 0.3,
        }


class GeminiProvider:
    name = "gemini"

    def __init__(self) -> None:
        self.key = os.environ["GEMINI_API_KEY"]

    def analyze(self, role: Role, prompt: str, data_pack: dict) -> dict:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{role.model}:generateContent?key={self.key}"
        )
        out = _post_json(url, {"contents": [{"parts": [{"text": prompt}]}]}, {})
        text = out["candidates"][0]["content"]["parts"][0]["text"]
        return parse_analysis(text)


class OpenRouterProvider:
    name = "openrouter"

    def __init__(self) -> None:
        self.key = os.environ["OPENROUTER_API_KEY"]

    def analyze(self, role: Role, prompt: str, data_pack: dict) -> dict:
        out = _post_json(
            "https://openrouter.ai/api/v1/chat/completions",
            # Reasoning-style free models spend tokens thinking before the
            # JSON answer; 4000 keeps them from being cut off mid-thought.
            {"model": role.model, "messages": [{"role": "user", "content": prompt}], "max_tokens": 4000},
            {"Authorization": f"Bearer {self.key}"},
        )
        return parse_analysis(out["choices"][0]["message"]["content"])


def parse_analysis(text: str) -> dict:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("Model did not return a JSON object")
    try:
        obj = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        obj = _regex_extract(text)
    if "targets" not in obj:
        raise ValueError("Model JSON is missing targets")
    # Free models sometimes omit fields; default them rather than
    # discarding an otherwise usable analysis.
    obj.setdefault("rating", "neutral")
    obj.setdefault("thesis", "")
    obj.setdefault("risks", [])
    obj.setdefault("confidence", 0.5)
    return obj


def _regex_extract(text: str) -> dict:
    """Salvage an analysis when the model returns almost-JSON, for example
    with unescaped quotes inside the thesis string."""
    import re

    def num(key: str):
        m = re.search(rf'"{key}"\s*:\s*([0-9]+(?:\.[0-9]+)?)', text)
        return float(m.group(1)) if m else None

    rating = re.search(r'"rating"\s*:\s*"(bullish|neutral|bearish)"', text)
    thesis = re.search(r'"thesis"\s*:\s*"(.*?)",\s*"risks"', text, re.DOTALL)
    return {
        "rating": rating.group(1) if rating else "neutral",
        "targets": {"bull": num("bull"), "base": num("base"), "bear": num("bear")},
        "thesis": (thesis.group(1).replace('\\"', '"') if thesis else ""),
        "risks": [],
        "confidence": 0.5,
    }


def provider_for(role: Role):
    """Pick the real provider when its key exists, else the built-in one."""
    if role.provider == "gemini" and os.environ.get("GEMINI_API_KEY"):
        return GeminiProvider()
    if role.provider == "openrouter" and os.environ.get("OPENROUTER_API_KEY"):
        return OpenRouterProvider()
    return BuiltinProvider()
