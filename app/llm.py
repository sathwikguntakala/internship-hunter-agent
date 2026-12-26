"""Small client for any OpenAI-compatible chat API."""
import time

import httpx

from . import config


class LLMError(Exception):
    pass


def enabled():
    return bool(config.LLM_API_KEY)


def chat(messages, tools=None, temperature=0.3):
    body = {"model": config.LLM_MODEL, "messages": messages, "temperature": temperature}
    if tools:
        body.update(tools=tools, tool_choice="auto")
    error = "no response"
    for attempt in range(3):
        try:
            r = httpx.post(f"{config.LLM_BASE_URL}/chat/completions", json=body, timeout=60,
                           headers={"Authorization": f"Bearer {config.LLM_API_KEY}"})
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]
            error = f"HTTP {r.status_code}"
            if r.status_code != 429 and r.status_code < 500:
                break  # a bad key or model name will not fix itself
            try:
                wait = float(r.headers.get("retry-after", 2 ** attempt))
            except ValueError:
                wait = 2 ** attempt
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            error, wait = type(exc).__name__, 2 ** attempt
        if attempt < 2:
            time.sleep(min(wait, 20))
    raise LLMError(error)
