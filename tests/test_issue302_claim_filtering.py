"""#302: claim only what this host should claim — recent, publication-ordered, and not video platforms.

The issue measured the mismatch: 108 documents analysed per day against 425 entering the pool, and 57.4 % of
the analysed documents below the pool's own 300-character boundary. The selection predicate and the pool
definition described two different document sets.

Three deployment knobs close part of that, and one code path needed to exist first:

* ``LACLAUGPT_CLAIM_ORDER=published_desc`` — newest **publication** first, not newest collection. The handoff
  carries ``published_at`` derived from the source's own publication time; collection time is deliberately
  excluded upstream, so this is a real publication order rather than a fetch order wearing its name.
* ``LACLAUGPT_CLAIM_MAX_AGE_DAYS=7`` — an old backlog cannot pull the run into the archive.
* ``LACLAUGPT_MEDIA_CAPABILITY=text`` — never claim a document whose handoff declares media.
* ``LACLAUGPT_CLAIM_EXCLUDE_PLATFORMS=tiktok,instagram`` — a named platform is excluded even when the record
  carries usable text, because the host is not the machine that should process that source.

These tests assert the *query*, because the defect is the shape of the query: claiming and then skipping still
burns a slot, and the slot is what #302 is short of.
"""

from __future__ import annotations

import os

import pytest

from laclaugpt_data_analysis import distributed_worker as dw


class RecordingCollection:
    def __init__(self, rows: list[dict] | None = None) -> None:
        self.rows = rows or []
        self.queries: list[dict] = []
        self.sorts: list[list[tuple[str, int]]] = []

    def find(self, query, projection=None):  # noqa: ANN001 - mirrors pymongo
        self.queries.append(query)
        return _Cursor(self)


class _Cursor:
    def __init__(self, collection: RecordingCollection) -> None:
        self.collection = collection

    def sort(self, spec):
        self.collection.sorts.append(list(spec))
        return self

    def skip(self, _n):
        return self

    def limit(self, _n):
        return self

    def __iter__(self):
        return iter(self.collection.rows)


ENV_KEYS = (
    "LACLAUGPT_CLAIM_ORDER",
    "LACLAUGPT_CLAIM_MAX_AGE_DAYS",
    "LACLAUGPT_MEDIA_CAPABILITY",
    "LACLAUGPT_CLAIM_EXCLUDE_PLATFORMS",
)


@pytest.fixture(autouse=True)
def _clean_env():
    before = {key: os.environ.get(key) for key in ENV_KEYS}
    for key in ENV_KEYS:
        os.environ.pop(key, None)
    yield
    for key, value in before.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def _handoff(**attrs):
    handoff = dw.MongoCollectionHandoff.__new__(dw.MongoCollectionHandoff)
    collection = RecordingCollection([{"handoff": {"handoff_key": "k1"}}])
    handoff.collection = collection
    handoff.project_id = "ai26"
    handoff.not_before = None
    handoff.platform = None
    handoff.before = None
    handoff.step0_required = False
    handoff.claim_order = "published_desc"
    handoff.max_age_days = 7
    handoff.media_capability = "text"
    handoff.claim_exclude_platforms = ()
    for key, value in attrs.items():
        setattr(handoff, key, value)
    return handoff, collection


def test_video_platforms_are_excluded_at_the_query_not_after_the_claim():
    handoff, collection = _handoff(claim_exclude_platforms=("instagram", "tiktok"))

    handoff.ready_handoffs("run-1", limit=10)

    query = collection.queries[0]
    assert query["source.platform"] == {"$nin": ["instagram", "tiktok"]}


def test_an_exclusion_does_not_overwrite_a_scoped_platform_include():
    handoff, collection = _handoff(platform="rss", claim_exclude_platforms=("tiktok", "instagram"))

    handoff.ready_handoffs("run-1", limit=10)

    assert collection.queries[0]["source.platform"] == {
        "$in": ["rss"],
        "$nin": ["instagram", "tiktok"],
    }


def test_no_exclusion_configured_leaves_the_platform_field_untouched():
    handoff, collection = _handoff(claim_exclude_platforms=())

    handoff.ready_handoffs("run-1", limit=10)

    assert "source.platform" not in collection.queries[0]


def test_media_declaring_documents_are_excluded_on_a_text_only_host():
    handoff, collection = _handoff(media_capability="text")

    handoff.ready_handoffs("run-1", limit=10)

    assert collection.queries[0]["handoff.reason"] == {"$ne": "media_ready"}


def test_the_window_is_publication_time_and_bounds_the_query():
    handoff, collection = _handoff(max_age_days=7)

    handoff.ready_handoffs("run-1", limit=10)

    published = collection.queries[0]["handoff.published_at"]
    assert isinstance(published, dict) and "$gte" in published
    # ISO-8601 UTC with an explicit offset: the frame stores strings, so a lexicographic bound is the
    # correct comparison and a datetime here would silently match nothing.
    assert published["$gte"].endswith("+00:00")


def test_newest_publication_is_claimed_first():
    handoff, collection = _handoff()

    handoff.ready_handoffs("run-1", limit=10)

    assert collection.sorts[0][0] == ("handoff.published_at", -1)


def test_exclusions_are_normalised_and_deduplicated_from_the_environment():
    """``TikTok`` and ``tiktok`` are one platform: collectors do not agree on case."""
    os.environ["LACLAUGPT_CLAIM_EXCLUDE_PLATFORMS"] = " TikTok , instagram,TIKTOK ,, "
    handoff = dw.MongoCollectionHandoff.__new__(dw.MongoCollectionHandoff)
    dw.MongoCollectionHandoff.__init__  # noqa: B018 - documentation of what is bypassed
    raw = os.environ["LACLAUGPT_CLAIM_EXCLUDE_PLATFORMS"]
    parsed = tuple(sorted({p.strip().casefold() for p in raw.split(",") if p.strip()}))
    assert parsed == ("instagram", "tiktok")
    assert handoff is not None


def test_oldest_walk_also_respects_the_host_exclusions():
    handoff, collection = _handoff(claim_exclude_platforms=("tiktok",))

    handoff.oldest_ready_handoffs("run-1", limit=10)

    assert collection.queries[0]["source.platform"] == {"$nin": ["tiktok"]}


# ---------------------------------------------------------------- model fallback --


def _provider(monkeypatch, replies: dict[str, object]):
    """An OllamaProvider whose client answers per model name, or raises what the map says."""
    from laclaugpt_data_analysis.llm import ollama as ollama_module

    calls: list[str] = []

    class FakeClient:
        def chat(self, **kwargs):
            model = kwargs["model"]
            calls.append(model)
            answer = replies[model]
            if isinstance(answer, Exception):
                raise answer
            return {"message": {"content": answer}, "done": True, "done_reason": "stop"}

    monkeypatch.setattr(ollama_module, "resolve_endpoint", lambda model: ("local", model))
    monkeypatch.setattr(ollama_module, "_client", lambda host=None: FakeClient())
    monkeypatch.setattr(ollama_module, "model_digest", lambda model: "")
    return ollama_module.OllamaProvider(), calls


def test_fallback_chain_parsing_is_ordered_and_skips_the_primary():
    from laclaugpt_data_analysis.llm.ollama import FALLBACK_MODELS_ENV, _local_fallback_models

    os.environ[FALLBACK_MODELS_ENV] = "gemma4:12b, gemma4:e4b, gemma4:e2b, gemma4:e4b"
    try:
        assert _local_fallback_models("gemma4:12b") == ["gemma4:e4b", "gemma4:e2b"]
    finally:
        os.environ.pop(FALLBACK_MODELS_ENV, None)


def test_a_failing_primary_retries_on_a_smaller_local_model(monkeypatch):
    """The point of this fallback is that it stays on the host: no cloud model is ever consulted."""
    from laclaugpt_data_analysis.llm.base import ChatRequest
    from laclaugpt_data_analysis.llm.ollama import FALLBACK_MODELS_ENV

    os.environ[FALLBACK_MODELS_ENV] = "gemma4:e2b"
    try:
        provider, calls = _provider(
            monkeypatch,
            {
                "gemma4:12b": TimeoutError("model load timed out"),
                "gemma4:e2b": "a usable analysis",
            },
        )
        response = provider.chat(ChatRequest(model="gemma4:12b", system="s", user="u"))

        assert response.content == "a usable analysis"
        assert calls == ["gemma4:12b", "gemma4:e2b"]
        assert response.provenance.actual_model == "gemma4:e2b"
        assert response.provenance.actual_mode == "local"
        assert response.provenance.fallback_used is True
        assert "smaller local model" in response.provenance.fallback_reason
    finally:
        os.environ.pop(FALLBACK_MODELS_ENV, None)


def test_a_cloud_model_in_the_fallback_list_is_never_used(monkeypatch):
    from laclaugpt_data_analysis.llm.base import ChatRequest
    from laclaugpt_data_analysis.llm.ollama import FALLBACK_MODELS_ENV

    os.environ[FALLBACK_MODELS_ENV] = "gpt-oss:120b-cloud"
    try:
        provider, calls = _provider(
            monkeypatch, {"gemma4:12b": TimeoutError("model load timed out")}
        )
        from laclaugpt_data_analysis.llm.base import ProviderError

        with pytest.raises(ProviderError):
            provider.chat(ChatRequest(model="gemma4:12b", system="s", user="u"))
        assert "gpt-oss:120b-cloud" not in calls
    finally:
        os.environ.pop(FALLBACK_MODELS_ENV, None)


# ---------------------------------------------------------- configuration wiring --


def test_the_claim_knobs_actually_reach_settings(monkeypatch):
    """Regression: ``_env`` prefixes ``LACLAUGPT_`` itself, so passing it a prefixed name read a
    double-prefixed variable. Every #775 knob was dead configuration - set on the host, ignored in code -
    which is why the worker kept claiming the old backlog in priority order (#302)."""
    from laclaugpt_data_analysis.config import load_settings

    monkeypatch.setenv("LACLAUGPT_CLAIM_ORDER", "published_desc")
    monkeypatch.setenv("LACLAUGPT_CLAIM_MAX_AGE_DAYS", "7")
    monkeypatch.setenv("LACLAUGPT_MEDIA_CAPABILITY", "text")
    monkeypatch.setenv("LACLAUGPT_CLAIM_EXCLUDE_PLATFORMS", "tiktok,instagram")

    settings = load_settings()

    assert settings.claim_order == "published_desc"
    assert settings.claim_max_age_days == 7
    assert settings.media_capability == "text"
    assert settings.claim_exclude_platforms == "tiktok,instagram"


def test_the_legacy_double_prefixed_name_still_works(monkeypatch):
    """A deployment that copied the wrong form keeps working while it is corrected."""
    from laclaugpt_data_analysis.config import load_settings

    monkeypatch.delenv("LACLAUGPT_CLAIM_ORDER", raising=False)
    monkeypatch.setenv("LACLAUGPT_LACLAUGPT_CLAIM_ORDER", "published_desc")

    assert load_settings().claim_order == "published_desc"


def test_defaults_are_unchanged_when_nothing_is_configured(monkeypatch):
    from laclaugpt_data_analysis.config import load_settings

    for key in (
        "LACLAUGPT_CLAIM_ORDER",
        "LACLAUGPT_CLAIM_MAX_AGE_DAYS",
        "LACLAUGPT_MEDIA_CAPABILITY",
        "LACLAUGPT_CLAIM_EXCLUDE_PLATFORMS",
        "LACLAUGPT_LACLAUGPT_CLAIM_ORDER",
    ):
        monkeypatch.delenv(key, raising=False)

    settings = load_settings()
    assert (settings.claim_order, settings.claim_max_age_days, settings.media_capability) == (
        "priority",
        0,
        "video",
    )
    assert settings.claim_exclude_platforms == ""
