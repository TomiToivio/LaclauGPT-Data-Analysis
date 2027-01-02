"""Explicit review-time access to the owner-approved Stage 1 v2 resources.

Does not change the default runtime or the locked scientific step files.
"""

from __future__ import annotations

import hashlib

from .prompt_library import load_prompt

STEP_IDS = {
    1: "preprocess_transcribe",
    2: "video_in_time",
    3: "image_and_frame",
    4: "semiotics_and_discourse",
    5: "structured_output",
}


def render_stage1_v2(
    step: int, *, project_description: str, additional_context: str = ""
) -> tuple[str, dict]:
    """Render a Stage 1 V2 system prompt with optional additional context injection."""
    if not project_description.strip():
        raise ValueError("project description is required")
    common = load_prompt("stage1.common", version="v2")
    task = load_prompt(f"stage1.{STEP_IDS[step]}", version="v2")
    rendered = common.render(
        project_description=project_description, additional_context=additional_context
    )
    text = rendered.text + "\n" + task.text
    return text, {
        "prompt_resources": [common.provenance(), task.provenance()],
        "rendered_prompt_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
    }
