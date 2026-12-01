"""Opt-in Roihu batch profile, based on the EP24 GH200 deployment."""

from __future__ import annotations

import os

PROFILE = "roihu-ep24-models"
FRAME = "qwen3-vl:8b"
VIDEO = "Qwen/Qwen3-VL-8B-Instruct"
SUMMARY = "qwen3:8b"
DISCOURSE = "qwen3.8:27b"
POSTPROCESS = "qwen3:4b"
DNA = "qwen3:8b"
SNA = "qwen3:8b"


def enabled() -> bool:
    return os.environ.get("LACLAUGPT_PROFILE") == PROFILE


def validate_run(run_id: str) -> None:
    if enabled() and not run_id.startswith("roihu-test-"):
        raise ValueError("Roihu model profile requires an isolated roihu-test-* run")


def model_for(stage: str, default: str) -> str:
    if not enabled():
        return default
    return {
        "frame": FRAME,
        "video": VIDEO,
        "summary": SUMMARY,
        "discourse": DISCOURSE,
        "dna": DNA,
        "sna": SNA,
    }.get(stage, default)
