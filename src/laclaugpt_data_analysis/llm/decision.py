"""Ollama typed decision adapter; local by default, explicit cloud opt-in only."""

from __future__ import annotations

import json
import math
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from .base import TransientProviderError


class OllamaDecisionProvider:
    def __init__(
        self,
        host: str = "",
        *,
        model: str = "d3:4b",
        allow_cloud: bool = False,
        criteria: dict[str, str] | None = None,
    ) -> None:
        self.model = model
        self.cloud = model.endswith("-cloud") or model.endswith(":cloud")
        if self.cloud and not allow_cloud:
            raise ValueError("cloud decision inference requires explicit approval")
        self.criteria = criteria or {
            "relevant": "Meaningful AI discourse or meaningful politics from an AI-associated actor",
            "non_relevant": "No meaningful relevant discourse",
        }
        self.host = (host or "http://127.0.0.1:11434").rstrip("/")
        if "://" not in self.host:
            self.host = "http://" + self.host
        parsed = urlparse(self.host)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("invalid local Ollama endpoint")
        # Compare the parsed hostname by label, never by substring: "notollama.com"
        # and "ollama.com.evil.example" are different hosts from Ollama Cloud, and a
        # substring test answers both questions wrongly (CodeQL py/incomplete-url-substring-sanitization).
        # IDNA form first, so a full-width or punycode spelling of the same name is
        # judged as that name; then case-fold and drop the trailing root dot.
        hostname = (
            (parsed.hostname or "").rstrip(".").encode("idna").decode("ascii").lower().rstrip(".")
        )
        if hostname == "ollama.com" or hostname.endswith(".ollama.com"):
            raise ValueError("cloud decision inference is not allowed")

    def choose(self, state: str, instructions: str) -> dict:
        payload = {
            "model": self.model,
            "state": state,
            "questions": {
                "relevance": {
                    "type": "choice",
                    "instructions": instructions,
                    "criteria": self.criteria,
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
