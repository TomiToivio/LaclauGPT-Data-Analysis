"""Explicit OpenAI-compatible endpoint for text, images and native video."""

import base64
import hashlib
import mimetypes
from pathlib import Path

import requests

from laclaugpt_data_analysis.llm.base import ChatRequest, LLMCallProvenance, LLMResponse


class Endpoint:
    def __init__(self, base_url: str, api_key: str = "", video: str | None = None):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.video = video

    def chat(self, request: ChatRequest) -> LLMResponse:
        content = [{"type": "text", "text": request.user}]
        for kind, filenames in (
            ("image", request.images),
            ("video", [self.video] if self.video else []),
        ):
            for filename in filenames:
                mime = mimetypes.guess_type(filename)[0] or f"{kind}/mp4"
                encoded = base64.b64encode(Path(filename).read_bytes()).decode("ascii")
                content.append(
                    {"type": f"{kind}_url", f"{kind}_url": {"url": f"data:{mime};base64,{encoded}"}}
                )
        response = requests.post(
            self.base_url + "/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": request.model,
                "messages": [
                    {"role": "system", "content": request.system},
                    {"role": "user", "content": content},
                ],
                "temperature": 0.1,
                "max_tokens": 2048,
            },
            timeout=300,
        )
        response.raise_for_status()
        answer = response.json()
        choice = answer["choices"][0]
        return LLMResponse(
            content=choice["message"]["content"],
            provenance=LLMCallProvenance(
                requested_mode="external",
                requested_model=request.model,
                resolved_model=answer.get("model", request.model),
                actual_mode="external",
                actual_model=answer.get("model", request.model),
                endpoint=self.base_url,
            ),
            finish_reason=choice.get("finish_reason", ""),
            truncated=choice.get("finish_reason") == "length",
        )


def analyze(provider, model: str, prompt: str, evidence: str = "", images=()) -> dict:
    response = provider.chat(
        ChatRequest(
            model=model,
            system=prompt,
            user=evidence or "Describe the attached evidence.",
            images=tuple(images),
            allow_cloud_fallback=False,
        )
    )
    if response.truncated or not response.content or not response.content.strip():
        raise ValueError("Empty or truncated model response")
    return {
        "text": response.content,
        "provenance": response.provenance.to_dict(),
        "prompt_version": "phase1-v1",
        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "rendered_sha256": hashlib.sha256((prompt + "\n" + evidence).encode()).hexdigest(),
    }
