"""Regression for EP24 #301-class cross-record context mutation (AI26 #382)."""

from types import SimpleNamespace

from laclaugpt_data_analysis import distributed_worker
from laclaugpt_data_analysis.canonical_pipeline import PipelineContext
from laclaugpt_data_analysis.distributed_worker import handler as worker_handler


def test_handler_isolates_mutable_context_between_records(monkeypatch):
    shared = PipelineContext(
        project_context="AI26",
        project_config={"nested": {"sample": "original"}},
        provenance={"source": ["original"]},
    )
    contexts = []

    def analyze(record, *, context, **kwargs):
        contexts.append(context)
        context.provenance["source"].append(record.source_url)
        # A simulated stage mutating nested project configuration should not
        # taint the next source, even if the previous stage succeeds.
        context.project_config["nested"]["sample"] = record.source_url
        return SimpleNamespace(model_dump=lambda **_: {"source_url": record.source_url})

    monkeypatch.setattr(worker_handler, "run_canonical_pipeline", analyze)
    handler = object.__new__(distributed_worker.AI26Handler)
    handler.context = shared
    # The handler reads the record's source metadata to decide the run namespace (#650), so the
    # stand-in record carries the three mappings that decision reads, all empty: an ordinary record.
    handler.handoff = SimpleNamespace(
        resolve=lambda ref: SimpleNamespace(
            source_url=ref,
            source=SimpleNamespace(raw_metadata={}, extensions={}),
            legacy={},
        )
    )
    handler.stager = None
    handler.provider = object()
    handler.codebook = SimpleNamespace(entries=[])

    # The worker routes by run namespace since #650; these records belong to ordinary runs.
    for source in ("https://example.org/1", "https://example.org/2"):
        task = SimpleNamespace(record_ref=source, run_id="ai26-20261201T120000Z")
        assert handler(task) == {"source_url": source}

    assert contexts[0] is not contexts[1]
    assert contexts[0].provenance["source"] == ["original", "https://example.org/1"]
    assert contexts[1].provenance["source"] == ["original", "https://example.org/2"]
    assert contexts[1].project_config["nested"]["sample"] == "https://example.org/2"
    assert shared.provenance == {"source": ["original"]}
    assert shared.project_config == {"nested": {"sample": "original"}}
