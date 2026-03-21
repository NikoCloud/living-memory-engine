"""
LME Summarizer
--------------
Calls an OpenAI-compatible endpoint to summarize a visit.
User-configurable: works with KoboldCPP, OpenRouter, or any local model.
Returns structured data extracted from the summary.
"""

import json
import re
from typing import Optional

import httpx

from .models import LMEConfig


SUMMARIZE_PROMPT = """\
You are analyzing a conversation between a user and an AI character named {name}.
Produce a compact, structured summary of this visit.

Return ONLY valid JSON with these fields:
{{
  "summary": "2-4 sentence natural language summary of what happened",
  "emotional_tone": "positive|negative|mixed|neutral",
  "intensity": 0.5,
  "topics": ["topic1", "topic2", "topic3"],
  "key_expressions": ["notable phrase or callback mentioned"]
}}

- topics: specific subjects discussed (3-8 items, concrete nouns/phrases)
- key_expressions: exact phrases the user said that seem significant
- intensity: 0.0 (flat/boring) to 1.0 (emotionally charged)

Conversation:
{transcript}
"""


async def summarize_visit(
    character_name: str,
    transcript: str,
    config: LMEConfig,
) -> dict:
    """Call the configured LLM to summarize a visit. Returns parsed dict."""
    prompt = SUMMARIZE_PROMPT.format(
        name=character_name,
        transcript=transcript[:8000],  # truncate very long transcripts
    )

    payload = {
        "model": config.summarizer_model,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "max_tokens": 512,
        "temperature": 0.3,
    }

    headers = {
        "Content-Type": "application/json",
    }
    if config.summarizer_api_key and config.summarizer_api_key != "none":
        headers["Authorization"] = f"Bearer {config.summarizer_api_key}"

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(
                f"{config.summarizer_base_url}/chat/completions",
                json=payload,
                headers=headers,
            )
            r.raise_for_status()
            content = r.json()["choices"][0]["message"]["content"].strip()
            return _parse_summary(content)
    except Exception as e:
        # Fallback: return minimal structure so the pipeline doesn't break
        return {
            "summary": f"Visit completed. Summarizer error: {e}",
            "emotional_tone": "neutral",
            "intensity": 0.5,
            "topics": [],
            "key_expressions": [],
        }


def _parse_summary(content: str) -> dict:
    """Extract JSON from LLM response, handling markdown code fences."""
    # Strip markdown fences
    content = re.sub(r"```(?:json)?\s*", "", content).strip().rstrip("```").strip()
    try:
        data = json.loads(content)
        return {
            "summary": str(data.get("summary", "")),
            "emotional_tone": str(data.get("emotional_tone", "neutral")),
            "intensity": float(data.get("intensity", 0.5)),
            "topics": [str(t) for t in data.get("topics", [])],
            "key_expressions": [str(e) for e in data.get("key_expressions", [])],
        }
    except Exception:
        # If JSON parse fails, extract what we can
        return {
            "summary": content[:500],
            "emotional_tone": "neutral",
            "intensity": 0.5,
            "topics": [],
            "key_expressions": [],
        }
