import asyncio
from types import SimpleNamespace

import pytest
from analytical_strategies.graph_rag.graph_rag import local_retrieve, sdk_retrieve


def test_disabled_does_not_open_database(tmp_path):
    result = local_retrieve(project_id="", path=tmp_path / "missing", question="AI")
    assert result == {"status": "disabled", "hits": []}


def test_missing_snapshot_is_not_created(tmp_path):
    path = tmp_path / "missing"
    with pytest.raises(FileNotFoundError):
        local_retrieve(enabled=True, project_id="synthetic", path=path, question="AI")
    assert not path.exists()


def test_sdk_manifest_rejects_unknown_documents():
    class Session:
        async def retrieve(self, question, **kwargs):
            return SimpleNamespace(
                chunks=[SimpleNamespace(document_id="unknown", chunk_id="c", text="example")]
            )

    with pytest.raises(ValueError, match="outside"):
        asyncio.run(
            sdk_retrieve(
                enabled=True,
                project_id="synthetic",
                session=Session(),
                document_sources={},
                question="AI",
            )
        )


def test_sdk_maps_known_source():
    class Session:
        async def retrieve(self, question, **kwargs):
            return SimpleNamespace(
                chunks=[SimpleNamespace(document_id="d", chunk_id="c", text="example")]
            )

    result = asyncio.run(
        sdk_retrieve(
            enabled=True,
            project_id="synthetic",
            session=Session(),
            document_sources={"d": "https://example.invalid/d"},
            question="AI",
        )
    )
    assert result["hits"][0]["source_url"] == "https://example.invalid/d"
    assert result["review_status"] == "provisional"
