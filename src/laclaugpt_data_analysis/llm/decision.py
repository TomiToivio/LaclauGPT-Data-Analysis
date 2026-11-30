"""Local Ollama typed decision adapter; no cloud fallback."""

from __future__ import annotations

import json
import math
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from .base import TransientProviderError


class OllamaDecisionProvider:
    def __init__(self, host: str = "") -> None:
        self.host = (host or "http://127.0.0.1:11434").rstrip("/")
        if "://" not in self.host:
            self.host = "http://" + self.host
        parsed = urlparse(self.host)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("invalid local Ollama endpoint")
        if parsed.hostname.endswith("ollama.com"):
            raise ValueError("cloud decision inference is not allowed")

    def choose(self, state: str, instructions: str) -> dict:
        payload = {
            "model": "d3:4b",
            "state": state,
            "questions": {
                "relevance": {
                    "type": "choice",
                    "instructions": instructions,
                    "criteria": {
                        "relevant": "Meaningful AI discourse or meaningful politics from an AI-associated actor",
                        "non_relevant": "No meaningful relevant discourse",
                    },
                }
            },
        }
        request = Request(
            self.host + "/v1/systemone",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=120) as response:
                result = json.load(response)["answers"]["relevance"]
            choice = result["choice"]
            probabilities = result["probabilities"]
            if choice not in ("relevant", "non_relevant") or set(probabilities) != {
                "relevant",
                "non_relevant",
            }:
                raise ValueError("invalid relevance choice")
            if any(
                isinstance(p, bool)
                or not isinstance(p, (int, float))
                or not math.isfinite(p)
                or not 0 <= p <= 1
                for p in probabilities.values()
            ) or not math.isclose(sum(probabilities.values()), 1, abs_tol=0.02):
                raise ValueError("invalid relevance probabilities")
            return {"label": choice, "probabilities": probabilities}
        except Exception as exc:
            raise TransientProviderError("Step 0 decision unavailable or malformed") from exc
