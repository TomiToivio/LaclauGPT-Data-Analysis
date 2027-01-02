"""Pre-analysis boundary guard: reject downstream discourse/political fields before discourse analysis runs."""

from __future__ import annotations

PROHIBITED_PREANALYSIS_KEYS = frozenset(
    {
        "empty_signifiers",
        "floating_signifiers",
        "nodal_points",
        "chains_of_equivalence",
        "chains_of_difference",
        "antagonisms",
        "frontiers",
        "populism",
        "ideology",
        "ideological_formation",
        "party_alignment",
        "political_alignment",
        "hegemony",
        "political_subjects",
        "political_demands",
        "sentiment",
        "sentiment_observations",
    }
)


def assert_preanalysis_boundary(payload: dict) -> None:
    """Fail closed if a caller tries to persist downstream classifications."""
    stack: list[object] = [payload]
    while stack:
        value = stack.pop()
        if isinstance(value, dict):
            for key, child in value.items():
                if key.casefold() in PROHIBITED_PREANALYSIS_KEYS:
                    raise ValueError(
                        f"downstream analytical field is not allowed in pre-analysis: {key}"
                    )
                stack.append(child)
        elif isinstance(value, list):
            stack.extend(value)
