"""Intent routing via DeepSeek (OpenRouter).

Given a transcribed command and the live tool registry, the model returns a
small JSON object choosing one tool (or none, for a plain spoken answer).
A keyword fallback keeps ORION usable when no API key is configured or the
network is down.
"""
import json
import re

import requests

import config
from core.bus import bus
from core.tool import all_tools, get_tool

_SYSTEM_PROMPT = """You are {name}, a tactical voice assistant. You are an intent router.
Given the operator's command, pick the single best tool to run, or none.

Respond with ONLY a compact JSON object on a single line. No prose, no markdown,
no code fences, no commentary:
{{"tool": <tool name string or null>, "args": {{...}}, "say": <short spoken line>}}

Rules:
- Choose the tool whose description best fits the intent.
- "args" must use ONLY that tool's listed parameter names; infer values from the command.
- If no tool fits, set "tool" to null and answer the operator directly in "say".
- "say" is read aloud by text-to-speech: keep it to one short, natural sentence.
  No markdown, no emojis, no lists.

Available tools:
{tools}
"""


def _tools_block() -> str:
    lines = []
    for t in all_tools():
        if t.parameters:
            params = ", ".join(f"{k} ({v})" for k, v in t.parameters.items())
        else:
            params = "none"
        lines.append(f"- {t.name}: {t.description} | params: {params}")
    return "\n".join(lines) if lines else "- (no tools registered)"


def _strip_reasoning(text: str) -> str:
    # DeepSeek R1 may emit <think>...</think> before the answer.
    if not text:
        return ""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def _extract_json(text: str) -> "dict | None":
    text = _strip_reasoning(text)
    # Prefer a fenced block if present.
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    candidates = []
    if fenced:
        candidates.append(fenced.group(1))
    # Fall back to the first balanced-looking object.
    brace = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if brace:
        candidates.append(brace.group(0))
    for c in candidates:
        try:
            obj = json.loads(c)
            if isinstance(obj, dict):
                return obj
        except ValueError:
            continue
    return None


def _normalize(obj: dict) -> dict:
    tool = obj.get("tool")
    if isinstance(tool, str) and tool.strip().lower() in ("", "null", "none"):
        tool = None
    args = obj.get("args") or {}
    if not isinstance(args, dict):
        args = {}
    say = obj.get("say") or obj.get("reply") or obj.get("response") or ""
    return {"tool": tool, "args": args, "say": str(say).strip()}


# --------------------------------------------------------------------------
# Keyword fallback (no API key / offline)
# --------------------------------------------------------------------------
def fallback_route(command: str) -> dict:
    low = command.lower()

    if get_tool("ram_usage") and any(k in low for k in ("ram", "memory", "mem usage")):
        return {"tool": "ram_usage", "args": {}, "say": "Checking memory."}

    if get_tool("news") and "news" in low:
        topic = re.split(r"\babout\b|\bon\b|\bfor\b|\bregarding\b", low, maxsplit=1)
        topic = topic[1].strip() if len(topic) > 1 else low.replace("news", "").strip()
        return {"tool": "news", "args": {"topic": topic or "world"}, "say": "Pulling the latest."}

    if get_tool("open_youtube") and any(k in low for k in ("youtube", "play", "video", "watch")):
        query = re.sub(r"\b(on|from)?\s*youtube\b|\bplay\b|\bwatch\b|\bvideo of\b|\bvideo\b|\bopen\b",
                       " ", low).strip()
        return {"tool": "open_youtube", "args": {"query": query or command}, "say": "Opening YouTube."}

    return {
        "tool": None,
        "args": {},
        "say": "My reasoning core is offline, and I could not match that to a tool.",
    }


# --------------------------------------------------------------------------
# Main entry
# --------------------------------------------------------------------------
def route(command: str) -> dict:
    """Decide which tool (if any) handles `command`. Returns {tool, args, say}."""
    if not config.OPENROUTER_API_KEY:
        return fallback_route(command)

    system = _SYSTEM_PROMPT.format(name=config.ASSISTANT_NAME, tools=_tools_block())
    payload = {
        "model": config.OPENROUTER_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": command},
        ],
        "temperature": config.LLM_TEMPERATURE,
        "max_tokens": config.LLM_MAX_TOKENS,
    }
    if config.REASONING_EFFORT in ("low", "medium", "high"):
        payload["reasoning"] = {"effort": config.REASONING_EFFORT}

    headers = {
        "Authorization": f"Bearer {config.OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": config.OPENROUTER_APP_URL,
        "X-Title": config.OPENROUTER_APP_TITLE,
    }

    try:
        resp = requests.post(
            f"{config.OPENROUTER_BASE_URL}/chat/completions",
            headers=headers,
            json=payload,
            timeout=config.REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        message = data["choices"][0]["message"]
        # R1 sometimes returns content=null with the text in "reasoning".
        content = message.get("content") or message.get("reasoning") or ""
    except Exception as exc:  # noqa: BLE001
        bus.log(f"LLM request failed ({exc}); using keyword fallback.", level="warn")
        return fallback_route(command)

    if not content.strip():
        bus.log("LLM returned an empty response; using keyword fallback.", level="warn")
        return fallback_route(command)

    obj = _extract_json(content)
    if obj is None:
        # The model answered in prose — treat it as a direct spoken reply.
        spoken = _strip_reasoning(content) or "I'm not sure how to help with that."
        return {"tool": None, "args": {}, "say": spoken}
    return _normalize(obj)


def answer(prompt: str) -> str:
    """Free-form spoken answer (used by tools that want the model to phrase data)."""
    decision = route(prompt)
    return decision.get("say") or ""
