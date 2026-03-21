"""
LME v0.2 — Summarizer client
Calls a configured OpenAI-compatible endpoint to summarize a session and suggest trait changes.
"""

import json
import os
import requests
from typing import Dict, Any, Optional


class Summarizer:
    def __init__(self, endpoint: str, model: str, timeout: int = 15, api_key: Optional[str] = None):
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.api_key = api_key

    def summarize(self, messages, session_meta: Dict[str, Any]) -> Dict[str, Any]:
        """
        Send conversation to LLM and get structured summary.
        Expected JSON response format:
        {
          "topics": ["topic1", "topic2"],
          "emotional_tone": "excited",
          "key_phrases": ["phrase1", "phrase2"],
          "delta": {"warmth": 0.02, "confidence": -0.01},
          "suppress": {"formality": 0.5}
        }
        """
        system_prompt = """You are a memory summarizer for an AI companion system.
Given a conversation session, produce a JSON summary with the following keys:
- topics: list of main topics discussed (2-5 items)
- emotional_tone: one-word emotional tone of the conversation
- key_phrases: notable repeated phrases or expressions (up to 3)
- delta: an object mapping trait names to small numeric changes (typical range: -0.05 to +0.05)
- suppress: an object mapping trait names to dampening factors (0.0 to 1.0) if the trait should be temporarily muted

Traits are: warmth, confidence, formality, curiosity, enthusiasm, caution, imagination, empathy.
Return ONLY valid JSON, no additional text."""

        payload_messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps({
                "session_meta": session_meta,
                "messages": messages
            }, indent=2)}
        ]

        payload = {
            "model": self.model,
            "messages": payload_messages,
            "temperature": 0.3,
            "max_tokens": 512
        }

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        # OpenRouter optional but helpful headers
        if "openrouter.ai" in self.endpoint:
            headers["HTTP-Referer"] = "https://niyadev.com"  # or your site
            headers["X-Title"] = "LME"

        # Build URL: if endpoint already ends with /v1, use as-is; otherwise append /v1/chat/completions
        if self.endpoint.rstrip("/").endswith("/v1"):
            url = f"{self.endpoint.rstrip('/')}/chat/completions"
        else:
            url = f"{self.endpoint.rstrip('/')}/v1/chat/completions"

        resp = requests.post(
            url,
            json=payload,
            headers=headers,
            timeout=self.timeout
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]

        # Try to extract JSON from the response (some models add extra text)
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            # Find first { and last } and parse that substring
            start = content.find('{')
            end = content.rfind('}') + 1
            if start != -1 and end != -1:
                return json.loads(content[start:end])
            raise


def get_summarizer_from_env():
    """Factory using environment variables."""
    endpoint = os.getenv("LME_SUMMARIZER_ENDPOINT")
    model = os.getenv("LME_SUMMARIZER_MODEL")
    if not endpoint or not model:
        raise RuntimeError("LME_SUMMARIZER_ENDPOINT and LME_SUMMARIZER_MODEL must be set")
    # If using OpenRouter, include API key header if available
    api_key = os.getenv("OPENROUTER_API_KEY") if "openrouter.ai" in endpoint else None
    return Summarizer(endpoint, model, api_key=api_key)
