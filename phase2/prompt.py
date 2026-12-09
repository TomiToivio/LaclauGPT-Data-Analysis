"""Assemble the Stage 2 prompt a run would actually send (issue #782).

``phase2/contract_v2.render_system_prompt`` renders the reviewed template and
``phase2.glossary.attach_glossary`` appends the reviewed glossary, but until now nothing joined them:
both were reachable only from tests, so a run would have used the template without the glossary it
promises to apply.

This module is that join, and it returns the *versions* alongside the text, because a stored
interpretation has to say which prompt and which glossary produced it. A memo coded against glossary
2026-12-09 and a memo coded against a later one are not the same object, and an audit that cannot tell
them apart cannot re-code either.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .contract_v2 import render_system_prompt
from .glossary import attach_glossary, load_glossary
from .schema import PROMPT_VERSION


@dataclass(frozen=True)
class Stage2Prompt:
    """The rendered prompt and the versions needed to reproduce it."""

    text: str
    prompt_version: str
    glossary_version: str

    def provenance(self) -> dict[str, str]:
        return {
            "prompt_version": self.prompt_version,
            "glossary_version": self.glossary_version,
        }


def build_stage2_prompt(
    project_description: str,
    additional_context: str = "",
    *,
    glossary: dict | None = None,
    glossary_path: Path | None = None,
    include_extensions: bool = False,
) -> Stage2Prompt:
    """Render the template and attach the glossary, returning text and versions.

    ``project_description`` stays the caller's, because the template is project-neutral by design; an
    empty description is refused there rather than silently producing an instruction-less prompt.
    """
    document = glossary or load_glossary(glossary_path)
    base = render_system_prompt(project_description, additional_context)
    text = attach_glossary(base, glossary=document, include_extensions=include_extensions)
    return Stage2Prompt(
        text=text,
        prompt_version=PROMPT_VERSION,
        glossary_version=str(document["version"]),
    )
