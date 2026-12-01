"""Small text-only OpenAI-compatible client for independent phases 2 and 3."""

import os

import requests


def text_model(phase: int, model: str):
    """Use only the explicitly configured endpoint; no external fallback."""
    prefix = f"PHASE{phase}"
    base_url = os.environ[f"{prefix}_BASE_URL"]
    api_key = os.environ.get(f"{prefix}_API_KEY", "")
    max_tokens = int(os.environ.get(f"{prefix}_MAX_TOKENS", "8192"))

    def analyze(prompt: str, evidence: str) -> str:
        response = requests.post(
            base_url.rstrip("/") + "/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": evidence},
                ],
                "temperature": 0.1,
                "max_tokens": max_tokens,
            },
            timeout=300,
        )
        response.raise_for_status()
        choice = response.json()["choices"][0]
        if choice.get("finish_reason") == "length":
            raise ValueError("Model response truncated; increase the token limit")
        answer = choice["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Empty model response")
        return answer

    return analyze
