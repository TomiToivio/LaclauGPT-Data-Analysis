"""Small explicit text-only endpoint adapter for the independent analysis packages."""

import json
from urllib.request import Request, urlopen


def text_model(base_url, model, api_key="", max_tokens=8192):
    """Return analyze(system_prompt, evidence); never fall back to another endpoint."""

    def analyze(prompt, evidence):
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": evidence},
            ],
            "max_tokens": max_tokens,
            "temperature": 0.1,
        }
        request = Request(
            base_url.rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        )
        with urlopen(request, timeout=300) as response:  # noqa: S310 - configured endpoint
            choice = json.load(response)["choices"][0]
        if choice.get("finish_reason") == "length":
            raise ValueError("Model response truncated; increase the token budget")
        answer = choice["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Empty model response")
        return answer

    return analyze
