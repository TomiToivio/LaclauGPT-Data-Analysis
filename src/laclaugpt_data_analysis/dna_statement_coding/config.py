"""Project-config readers for the optional DNA statement coding stage."""

from __future__ import annotations

from typing import Any

from .models import DNAStatementCodingConfig


def dna_statement_coding_config(
    project_config: dict[str, Any] | None,
) -> DNAStatementCodingConfig:
    """Read DNA statement-coding configuration from a project config, accepting both ``analysis.dna_statement_coding`` and the older top-level key."""
    root = project_config or {}
    analysis = root.get("analysis") if isinstance(root.get("analysis"), dict) else {}
    raw = (
        analysis.get("dna_statement_coding")
        if isinstance(analysis.get("dna_statement_coding"), dict)
        else None
    )
    if raw is None and isinstance(root.get("dna_statement_coding"), dict):
        raw = root["dna_statement_coding"]
    return DNAStatementCodingConfig.model_validate(raw or {})


def dna_statement_coding_enabled(project_config: dict[str, Any] | None) -> bool:
    """Whether the project config enables DNA statement coding. Absent configuration means disabled."""
    return dna_statement_coding_config(project_config).enabled
