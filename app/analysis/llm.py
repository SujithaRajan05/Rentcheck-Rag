"""Provider-agnostic LLM JSON client configured through environment variables."""

from __future__ import annotations

import json
import os
import re
from typing import Any, Callable

import httpx
from dotenv import load_dotenv


LLMCallable = Callable[[str, str], dict[str, Any] | str]


def parse_json_response(raw: str | dict[str, Any]) -> dict[str, Any]:
    """Parse a JSON object from raw LLM text (stripping optional markdown code fences)."""
    if isinstance(raw, dict):
        return raw
    text = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence_match:
        text = fence_match.group(1).strip()
    else:
        brace_match = re.search(r"(\{.*\})", text, re.DOTALL)
        if brace_match:
            text = brace_match.group(1).strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("LLM response JSON must be an object.")
    return data


def call_llm_json(
    system_prompt: str,
    user_prompt: str,
    *,
    llm_fn: LLMCallable | None = None,
    temperature: float = 0.0,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """Call configured LLM provider (or injected llm_fn) and return parsed JSON."""
    if llm_fn is not None:
        return parse_json_response(llm_fn(system_prompt, user_prompt))

    load_dotenv()
    provider = os.getenv("LLM_PROVIDER", "openai").strip().lower()
    model = os.getenv("LLM_MODEL", "gpt-4o-mini").strip()
    api_key = os.getenv("LLM_API_KEY", "").strip()
    base_url = os.getenv("LLM_BASE_URL", "").strip()

    if not api_key:
        raise RuntimeError(
            "LLM_API_KEY is not configured. Set LLM_API_KEY in .env before calling the LLM API."
        )

    if provider == "gemini":
        endpoint = (
            base_url
            or f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }
        resp = httpx.post(
            endpoint,
            params={"key": api_key},
            json=payload,
            timeout=timeout,
        )
        resp.raise_for_status()
        body = resp.json()
        text = body["candidates"][0]["content"]["parts"][0]["text"]
        return parse_json_response(text)

    if provider == "anthropic":
        endpoint = base_url or "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": model,
            "max_tokens": 1200,
            "temperature": temperature,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        resp = httpx.post(endpoint, headers=headers, json=payload, timeout=timeout)
        resp.raise_for_status()
        body = resp.json()
        text = body["content"][0]["text"]
        return parse_json_response(text)

    # Default: OpenAI-compatible Chat Completions (OpenAI, Groq, OpenRouter, etc.)
    endpoint = (base_url.rstrip("/") if base_url else "https://api.openai.com/v1") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    resp = httpx.post(endpoint, headers=headers, json=payload, timeout=timeout)
    resp.raise_for_status()
    body = resp.json()
    text = body["choices"][0]["message"]["content"]
    return parse_json_response(text)
