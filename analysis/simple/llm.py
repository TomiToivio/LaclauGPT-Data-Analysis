"""
One job: send two strings to a language model and get one string back.

No client library, no retries, no configuration objects. If you want a different
provider, change ``BASE_URL``/``MODEL`` in your environment. Everything else in
this package passes ``ask`` around explicitly, so tests can hand in a fake.
"""

import json
import os
import urllib.request

BASE_URL = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
MODEL = os.environ.get("LLM_MODEL", "qwen3.8-flash")


def ask(system, user, model=None, timeout=180):
    """Send a system prompt and a user message. Return the reply as plain text."""
    url = BASE_URL.rstrip("/") + "/chat/completions"
    body = {
        "model": model or MODEL,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + os.environ.get("LLM_API_KEY", ""),
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        reply = json.load(response)
    return reply["choices"][0]["message"]["content"]


def parse_json(text):
    """Read the JSON object a model returned, tolerating ``` fences and chatter."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object in the reply: " + text[:200])
    return json.loads(text[start : end + 1])


def fake(reply):
    """Build a stand-in ``ask`` that always returns the same reply. Used by tests."""

    def _ask(system, user, model=None, timeout=180):
        return reply if isinstance(reply, str) else json.dumps(reply)

    return _ask
