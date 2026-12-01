"""Job-local vLLM native video bridge; isolates CSC's vLLM Python environment."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from ..roihu_profile import VIDEO
from .base import ChatRequest, LLMCallProvenance, LLMResponse, ProviderError


class RoihuVideoProvider:
    def __init__(self, path: Path):
        self.path = path.resolve()

    def chat(self, request: ChatRequest) -> LLMResponse:
        if request.model != VIDEO:
            raise ProviderError("unexpected Roihu video model")
        launcher = os.environ.get("LACLAUGPT_ROIHU_VIDEO_LAUNCHER")
        if not launcher:
            raise ProviderError("Roihu vLLM launcher not configured")
        with TemporaryDirectory(prefix="roihu-video-") as directory:
            input_path = Path(directory) / "request.json"
            output_path = Path(directory) / "answer.json"
            payload = {
                "video": str(self.path),
                "model": request.model,
                "system": request.system,
                "user": request.user,
                "schema": request.schema,
                "max_tokens": request.options.get("num_predict", 2048),
            }
            input_path.write_text(json.dumps(payload), encoding="utf-8")
            try:
                subprocess.run(
                    [launcher, str(input_path), str(output_path)],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=1800,
                )
                answer = json.loads(output_path.read_text(encoding="utf-8"))
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                raise ProviderError(f"Roihu vLLM video failed: {type(exc).__name__}") from exc
        return LLMResponse(
            content=answer["text"],
            provenance=LLMCallProvenance(
                requested_mode="local",
                requested_model=VIDEO,
                resolved_model=VIDEO,
                actual_mode="local",
                actual_model=VIDEO,
                endpoint="job-local-vllm",
            ),
            finish_reason=answer["finish_reason"],
            truncated=answer["finish_reason"] == "length",
        )
