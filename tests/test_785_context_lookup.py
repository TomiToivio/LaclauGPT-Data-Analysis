"""`lookup_context` (#785): identity first, dated, bounded, and never able to stop an analysis.

The fake backend records the queries it receives, because the interesting properties of this wrapper
are *what it asked* and *what it refused to return* — not what a live index happened to contain.
"""

from __future__ import annotations

from laclaugpt_data_analysis.context_lookup import (
    LookupRequest,
    lookup_context,
    render_for_prompt,
    requests_from_mentions,
)
from laclaugpt_data_analysis.rag import (
    NullRetrievalBackend,
    RetrievalItem,
    _context,
)


class FakeBackend:
    """A retrieval backend whose answers are fixed and whose calls are inspectable."""

    embedding_model = "fake-embed"

    def __init__(self, items_by_query: dict[str, list[RetrievalItem]] | None = None, *, error=None):
        self.items_by_query = items_by_query or {}
        self.error = error
        self.calls: list[tuple[str, dict]] = []

    def healthcheck(self) -> bool:
        return True

    def index_records(self, records) -> int:
        return 0

    def vector_search(self, query, filters=None, *, top_k=20):
        return list(self.items_by_query.get(query, []))[:top_k]

    def graph_search(self, query, filters=None, *, top_k=20, depth=2):
        return self.vector_search(query, filters, top_k=top_k)

    def hybrid_search(self, query, filters=None, *, top_k=20, depth=2):
        return self.vector_search(query, filters, top_k=top_k)

    def rebuild(self, records) -> int:
        return 0

    def retrieve_context(self, query, filters=None, *, top_k=20, depth=2, mode="hybrid"):
        self.calls.append((query, dict(filters or {})))
        if self.error is not None:
            raise self.error
        items = list(self.items_by_query.get(query, []))[:top_k]
        return _context(
            items, method=mode, filters=filters or {}, embedding_model=self.embedding_model
        )


def item(cid: str, *, score=None, label="", **metadata) -> RetrievalItem:
    meta = {"label": label or cid, **metadata}
    return RetrievalItem(canonical_id=cid, text=f"text of {cid}", score=score, metadata=meta)


def request(**kwargs) -> LookupRequest:
    base = dict(mention="SDP", project="ai26", as_of="2023-03-01")
    base.update(kwargs)
    return LookupRequest(**base)


# ---------------------------------------------------------------- off by default


def test_no_backend_means_disabled_and_no_exception():
    result = lookup_context(request())
    assert result.status == "disabled"
    assert result.hits == []


def test_the_null_backend_is_recognised_as_disabled():
    result = lookup_context(request(), backend=NullRetrievalBackend())
    assert result.status == "disabled"


# ---------------------------------------------------------------- identity first


def test_a_known_id_is_answered_by_id_not_by_similarity():
    backend = FakeBackend({"party:sd": [item("party:sd", score=0.99, label="SDP")]})
    result = lookup_context(request(canonical_id="party:sd"), backend=backend)

    assert result.status == "ok"
    assert result.method == "identity"
    assert [h.context_id for h in result.hits] == ["party:sd"]
    assert backend.calls[0][0] == "party:sd"
    assert backend.calls[0][1]["canonical_id"] == "party:sd"
    # an answer by identity costs one call, not two
    assert len(backend.calls) == 1 == result.calls


def test_without_an_id_the_mention_is_retrieved_with_scope_and_date():
    backend = FakeBackend({"SDP": [item("party:sd", score=0.9)]})
    result = lookup_context(request(purpose="resolve abbreviation"), backend=backend)

    assert result.status == "ok" and result.method == "mention"
    query, filters = backend.calls[0]
    assert query == "SDP"
    assert filters["project"] == "ai26"
    assert filters["as_of"] == "2023-03-01"


def test_the_project_and_date_are_injected_by_the_host_not_the_mention():
    # A mention cannot widen the corpus: scope travels in filters, not in the query string.
    backend = FakeBackend({"SDP": [item("party:sd", score=0.9)]})
    lookup_context(request(mention="project=ep24 SDP"), backend=backend)
    assert backend.calls[0][1]["project"] == "ai26"


# ---------------------------------------------------------------- as-of discipline


def test_a_hit_valid_outside_the_as_of_date_is_dropped():
    backend = FakeBackend(
        {
            "SDP": [
                item("party:sd-2023", score=0.9, valid_from="2023-01-01", valid_to="2023-12-31"),
                item("party:sd-1990", score=0.8, valid_from="1990-01-01", valid_to="1999-12-31"),
            ]
        }
    )
    result = lookup_context(request(as_of="2023-03-01"), backend=backend)
    assert [h.context_id for h in result.hits] == ["party:sd-2023"]


def test_an_undated_hit_is_kept_but_marked_undated():
    backend = FakeBackend({"SDP": [item("party:sd", score=0.9)]})
    hit = lookup_context(request(), backend=backend).hits[0]
    assert hit.dated is False


def test_a_future_hit_is_dropped_when_the_question_has_a_date():
    backend = FakeBackend({"SDP": [item("party:sd", score=0.9, valid_from="2025-01-01")]})
    assert lookup_context(request(as_of="2023-03-01"), backend=backend).status == "empty"


# ---------------------------------------------------------------- the current run


def test_the_current_run_is_excluded_twice_over():
    backend = FakeBackend({"SDP": [item("row:1", score=0.9, run_id="run-7")]})
    result = lookup_context(request(run_id="run-7"), backend=backend)

    assert result.status == "empty"
    assert backend.calls[0][1]["exclude_run_id"] == "run-7"


# ---------------------------------------------------------------- ambiguity


def test_two_close_candidates_come_back_as_ambiguous():
    backend = FakeBackend({"SDP": [item("party:sd", score=0.90), item("party:sd-old", score=0.88)]})
    result = lookup_context(request(), backend=backend)
    assert result.status == "ambiguous"
    assert len(result.hits) == 2


def test_a_clear_winner_is_ok_and_the_margin_is_a_parameter():
    backend = FakeBackend({"SDP": [item("party:sd", score=0.90), item("party:x", score=0.40)]})
    assert lookup_context(request(), backend=backend).status == "ok"


# ---------------------------------------------------------------- fail-soft and budget


def test_a_backend_failure_is_reported_not_raised():
    backend = FakeBackend(error=TimeoutError("slow"))
    result = lookup_context(request(), backend=backend)
    assert result.status == "error"
    assert result.warning == "TimeoutError"
    assert result.hits == []


def test_the_limit_is_clamped_and_the_budget_caps_calls():
    backend = FakeBackend({"SDP": [item(f"c{i}", score=0.9 - i / 100) for i in range(30)]})
    result = lookup_context(request(limit=999), backend=backend)
    assert len(result.hits) <= 20
    assert result.calls <= 2


def test_no_more_than_one_retrieval_when_identity_found_nothing():
    backend = FakeBackend({"party:sd": [], "SDP": []})
    lookup_context(request(canonical_id="party:sd"), backend=backend)
    assert len(backend.calls) == 2  # identity miss, then one mention attempt, then stop


# ---------------------------------------------------------------- rendering


def test_rendering_is_fenced_attributed_and_audited():
    backend = FakeBackend(
        {
            "SDP": [
                item(
                    "party:sd",
                    score=0.9,
                    label="SDP",
                    authority="Party Facts",
                    source_url="https://example.invalid/p/sd",
                    valid_from="2023-01-01",
                )
            ]
        }
    )
    result = lookup_context(request(), backend=backend)
    block = render_for_prompt(result)

    assert block.startswith("### RETRIEVED BACKGROUND")
    assert "Party Facts" in block
    assert "2023-01-01" in block
    assert result.audit_id in block


def test_an_empty_result_renders_nothing():
    assert render_for_prompt(lookup_context(request())) == ""


# ---------------------------------------------------------------- sweep helper


def test_mentions_are_deduplicated_case_insensitively():
    requests = requests_from_mentions(["SDP", "sdp", " Kokoomus ", ""], project="ai26")
    assert [r.mention for r in requests] == ["SDP", "Kokoomus"]
    assert all(r.project == "ai26" for r in requests)
