"""Readability contract for the postprocess theme filter (#636).

The filter is deliberately small, but it carries a scientific rule: a theme is
kept only when it has a quotation that resolves in the source, and it must not
duplicate a signifier or formation. These tests pin the rule while the helper
stays easy to find and change.
"""

from __future__ import annotations

from laclaugpt_data_analysis.canonical import (
    CanonicalRecord,
    ContentSection,
    DiscourseObject,
)
from laclaugpt_data_analysis.stages.postprocess import (
    _evidence_backed_themes,
    _merged_uncertainty,
    _reserved_theme_labels,
)
from laclaugpt_data_analysis.stages.proposals import (
    DiscourseProposal,
    DiscursiveElement,
    SummaryProposal,
)


def _record(
    text: str = "AI should serve democratic society. Markets need rules.",
) -> CanonicalRecord:
    return CanonicalRecord(
        source_url="https://example.invalid/theme-test",
        content=ContentSection(text=text),
    )


def _theme(label: str, evidence: list[str], confidence: float = 0.7) -> DiscursiveElement:
    return DiscursiveElement(label=label, evidence=evidence, confidence=confidence)


def test_a_theme_with_a_resolving_quote_is_kept() -> None:
    themes = _evidence_backed_themes(
        _record(),
        [_theme("AI governance", ["AI should serve democratic society."])],
        set(),
    )
    assert [theme.label for theme in themes] == ["AI governance"]
    assert themes[0].evidence == ["AI should serve democratic society."]


def test_a_theme_without_a_resolving_quote_is_dropped() -> None:
    themes = _evidence_backed_themes(
        _record(),
        [_theme("AI governance", ["This sentence is not in the source."])],
        set(),
    )
    assert themes == []


def test_a_theme_repeating_a_signifier_or_formation_is_dropped() -> None:
    themes = _evidence_backed_themes(
        _record(),
        [_theme("  AI GOVERNANCE ", ["AI should serve democratic society."])],
        {"ai governance"},
    )
    assert themes == []


def test_the_first_theme_wins_and_later_case_variants_are_dropped() -> None:
    themes = _evidence_backed_themes(
        _record(),
        [
            _theme("AI governance", ["AI should serve democratic society."]),
            _theme("ai GOVERNANCE", ["Markets need rules."]),
        ],
        set(),
    )
    assert [theme.label for theme in themes] == ["AI governance"]


def test_only_quotes_that_resolve_are_retained() -> None:
    themes = _evidence_backed_themes(
        _record(),
        [
            _theme(
                "AI governance",
                ["AI should serve democratic society.", "A fabricated quotation."],
            )
        ],
        set(),
    )
    assert themes[0].evidence == ["AI should serve democratic society."]


def test_reserved_labels_cover_canonical_and_raw_formation_labels() -> None:
    record = _record()
    record.analysis.signifiers = [
        DiscourseObject(
            object_id="signifier:1",
            label="  AI Governance ",
            kind="signifier",
        )
    ]
    record.analysis.formations = [
        DiscourseObject(
            object_id="formation:1",
            label="Green Deal",
            kind="formation",
        )
    ]
    discourse = DiscourseProposal(
        formation_candidates=[DiscursiveElement(label="  Digital Sovereignty  ")]
    )

    reserved = _reserved_theme_labels(record, discourse)

    assert reserved == {"ai governance", "green deal", "digital sovereignty"}


def test_merged_uncertainty_keeps_first_stage_order_and_removes_duplicates() -> None:
    summary = SummaryProposal(
        summary="A synthetic description.",
        uncertainty=["shared limitation", "summary-only limitation"],
    )
    discourse = DiscourseProposal(uncertainty=["shared limitation", "discourse-only limitation"])

    assert _merged_uncertainty(summary, discourse) == [
        "shared limitation",
        "summary-only limitation",
        "discourse-only limitation",
    ]
