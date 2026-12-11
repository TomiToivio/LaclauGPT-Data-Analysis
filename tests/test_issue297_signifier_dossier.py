"""The signifier-dossier pilot (#297): windows, refusals and the comparison contract.

The tests use invented Finnish-flavoured passages; nothing here is corpus content, and no model is called
— the LLM view is exercised through a test double, which is also how the harness will be validated before
it meets a real sample.
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.stage3.signifier_dossier import (
    Candidate,
    GoldSpan,
    Passage,
    Span,
    compare_views,
    concordance,
    contrasting_terms,
    propose,
    validate,
)
from laclaugpt_data_analysis.stage3.signifier_dossier.lexical import co_occurring_terms


def passage(
    pid: str = "p1", text: str = "Tekoäly on työkalu, ei toimija.", speaker: str = "MP A"
) -> Passage:
    return Passage(
        passage_id=pid,
        text=text,
        speaker=speaker,
        published="2026-12-01",
        url="https://example.invalid/a",
    )


# --------------------------------------------------------------------------- the model


def test_an_unattributed_passage_is_refused():
    with pytest.raises(ValueError, match="speaker is required"):
        Passage(passage_id="p1", text="text", speaker="  ")


def test_a_span_must_quote_the_signifier_it_claims():
    p = passage()
    start = p.text.index("Tekoäly")
    candidate = Candidate(
        passage_id="p1", signifier="Tekoäly", span=Span(start=start, end=start + 7)
    )
    assert candidate.verify({"p1": p}) == ""


def test_a_span_that_quotes_other_words_is_rejected():
    p = passage()
    start = p.text.index("työkalu")
    candidate = Candidate(
        passage_id="p1", signifier="Tekoäly", span=Span(start=start, end=start + 7)
    )
    assert candidate.verify({"p1": p}) == "signifier_not_in_span"


def test_a_span_past_the_end_of_the_passage_is_rejected():
    p = passage()
    candidate = Candidate(passage_id="p1", signifier="x", span=Span(start=0, end=len(p.text) + 5))
    assert candidate.verify({"p1": p}) == "span_out_of_bounds"


def test_a_candidate_for_an_unknown_passage_is_rejected():
    candidate = Candidate(passage_id="nope", signifier="x", span=Span(start=0, end=1))
    assert candidate.verify({}) == "unknown_passage"


# --------------------------------------------------------------------------- lexical baseline


def test_concordance_points_at_the_original_characters():
    p = passage(text="Tekoäly muuttaa työtä. TEKOÄLY ei ole neutraali.")
    result = concordance([p], ["tekoäly"])
    assert len(result.candidates) == 2
    for candidate in result.candidates:
        assert not candidate.verify({"p1": p}), (
            "every lexical span must be traceable by construction"
        )
    assert result.candidates[1].span.slice(p) == "TEKOÄLY", "the source's own casing is preserved"


def test_concordance_does_not_match_inside_a_word():
    p = passage(text="tekoälyllinen ja tekoälyn")
    assert not concordance([p], ["tekoäly"]).candidates


def test_contrasting_terms_favour_the_corpus_that_uses_the_term():
    a = [passage("a1", "resilienssi ja huoltovarmuus"), passage("a2", "resilienssi")]
    b = [passage("b1", "tehokkuus ja kasvu"), passage("b2", "tehokkuus")]
    scored = dict(
        (term, (odds, ca, cb))
        for term, odds, ca, cb in contrasting_terms(
            a, b, vocabulary=["resilienssi", "tehokkuus", "kasvu"]
        )
    )
    assert scored["resilienssi"][0] > 0 > scored["tehokkuus"][0]
    assert scored["resilienssi"][1] == 2


def test_contrasting_terms_drop_terms_below_the_count_threshold():
    a = [passage("a1", "kerran mainittu")]
    b = [passage("b1", "muuta")]
    assert contrasting_terms(a, b, vocabulary=["kerran"], min_count=2) == []


def test_co_occurrence_is_offered_only_when_the_anchor_is_present():
    p = passage(text="Tekoäly on infrastruktuuri ja työkalu.")
    assert co_occurring_terms(p, vocabulary=["infrastruktuuri", "työkalu"], anchor="Tekoäly") == [
        "infrastruktuuri",
        "työkalu",
    ]
    assert co_occurring_terms(p, vocabulary=["infrastruktuuri"], anchor="puuttuu") == []


# --------------------------------------------------------------------------- symbolic view


def _candidate(
    p: Passage, signifier: str, kind: str = "context", counterpart: str = ""
) -> Candidate:
    start = p.text.index(signifier)
    return Candidate(
        passage_id=p.passage_id,
        signifier=signifier,
        span=Span(start=start, end=start + len(signifier)),
        kind=kind,  # type: ignore[arg-type]
        counterpart=counterpart,
    )


def test_the_symbolic_view_accepts_a_traceable_candidate():
    p = passage()
    result = validate([_candidate(p, "Tekoäly")], [p])
    assert len(result.candidates) == 1
    assert not result.rejected and not result.abstained


def test_the_symbolic_view_rejects_rather_than_repairs_an_untraceable_candidate():
    p = passage()
    bad = Candidate(passage_id="p1", signifier="toimija", span=Span(start=0, end=7))
    result = validate([bad], [p])
    assert not result.candidates
    assert dict(result.rejected)["p1:toimija"] == "signifier_not_in_span"


def test_a_self_relation_abstains():
    p = passage()
    result = validate([_candidate(p, "Tekoäly", "contrast", counterpart="tekoäly")], [p])
    assert not result.candidates
    assert dict(result.abstained)["p1:Tekoäly"] == "self_relation"


def test_two_counterparts_for_one_signifier_in_one_passage_abstain():
    """Choosing one of two readings would be the interpretation this view exists to avoid."""
    p = passage(text="Tekoäly on sekä työkalu että toimija.")
    candidates = [
        _candidate(p, "työkalu", "contrast", counterpart="toimija"),
        _candidate(p, "työkalu", "contrast", counterpart="vastuu"),
    ]
    result = validate(candidates, [p])
    assert not result.candidates
    assert dict(result.abstained)["p1:työkalu"] == "conflicting_counterpart"


# --------------------------------------------------------------------------- the LLM view


def test_the_llm_view_keeps_only_candidates_that_point_at_real_text():
    p = passage()
    start = p.text.index("Tekoäly")

    def provider(_prompt: str):
        return [
            {
                "passage_id": "p1",
                "signifier": "Tekoäly",
                "start": start,
                "end": start + 7,
                "kind": "context",
            },
            {"passage_id": "p1", "signifier": "Tekoäly", "start": 0, "end": 3, "kind": "context"},
            {
                "passage_id": "p1",
                "signifier": "Tekoäly",
                "start": 0,
                "end": 9_999,
                "kind": "context",
            },
        ]

    result = propose([p], provider, sample_id="s1")
    assert len(result.candidates) == 1
    reasons = sorted(reason for _ref, reason in result.rejected)
    assert reasons == ["signifier_not_in_span", "span_out_of_bounds"]


def test_an_unparseable_model_answer_is_counted_not_crashed():
    def provider(_prompt: str):
        return [{"signifier": "x"}]  # no passage, no offsets

    result = propose([passage()], provider)
    assert not result.candidates
    assert any(reason.startswith("unparseable:") for _ref, reason in result.rejected)


# --------------------------------------------------------------------------- the comparison


def test_the_comparison_separates_precision_recall_and_abstention():
    p = passage(text="Tekoäly on työkalu ja toimija.")
    gold = [GoldSpan(passage_id="p1", signifier="Tekoäly", kind="context")]
    lexical = concordance([p], ["Tekoäly", "työkalu"])
    symbolic = validate(list(lexical.candidates), [p])

    record = compare_views("s1", [p], gold, [(lexical, True), (symbolic, False)])
    by_view = {row["view"]: row for row in record["views"]}

    lex = by_view["lexical:concordance"]
    assert lex["candidates"] == 2
    assert lex["matched_gold"] == 1
    assert lex["attributable_precision"] == 0.5
    assert lex["span_traceability"] == 1.0
    assert lex["novel_candidates"] == 1

    sym = by_view["symbolic:constraints"]
    assert sym["matched_gold"] == 1
    assert sym["abstention_rate"] == 0.0


def test_a_human_negative_is_a_contradiction_not_an_unmatched_candidate():
    p = passage()
    gold = [GoldSpan(passage_id="p1", signifier="Tekoäly", kind="context", negative=True)]
    view = concordance([p], ["Tekoäly"])
    record = compare_views("s1", [p], gold, [(view, True)])
    row = record["views"][0]
    assert row["contradicting_candidates"] == 1
    assert row["matched_gold"] == 0
    assert row["attributable_precision"] == 0.0


def test_the_record_carries_no_passage_text_and_no_writeback():
    p = passage()
    record = compare_views("s1", [p], [], [(concordance([p], ["Tekoäly"]), True)])
    assert record["writeback"] == "none"
    assert "Tekoäly on työkalu" not in str(record)


def test_an_empty_sample_scores_zero_without_dividing_by_zero():
    record = compare_views("empty", [], [], [(concordance([], ["x"]), True)])
    assert record["passage_count"] == 0
    assert record["views"][0]["attributable_precision"] == 0.0
