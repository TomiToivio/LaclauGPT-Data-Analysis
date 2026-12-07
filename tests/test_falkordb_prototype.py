from __future__ import annotations

import pytest

from laclaugpt_data_analysis.falkordb_graph import (
    DEFAULT_GRAPH,
    FalkorDBClient,
    FalkorDBConfig,
    FalkorDBDisabled,
    FalkorQueryError,
    RowLimitExceeded,
    UnsafeQueryError,
    ensure_read_only,
)


class FakeResult:
    def __init__(self, columns, rows):
        self.header = [[type_name, name] for type_name, name in columns]
        self.result_set = rows


class FakeGraph:
    def __init__(self, result=None, error=None):
        self.result = result or FakeResult([("String", "ok")], [["1"]])
        self.error = error
        self.calls = []

    def query(self, statement, params):
        self.calls.append((statement, params))
        if self.error is not None:
            raise self.error
        return self.result


def test_disabled_by_default_never_connects():
    config = FalkorDBConfig()
    assert config.enabled is False
    with pytest.raises(FalkorDBDisabled):
        FalkorDBClient(config, graph=FakeGraph()).query("RETURN 1 AS ok")


def test_from_env_requires_explicit_enable_and_the_ai26_graph():
    config = FalkorDBConfig.from_env(
        {
            "LACLAUGPT_FALKORDB_ENABLED": "1",
            "LACLAUGPT_FALKORDB_HOST": "db.internal",
            "LACLAUGPT_FALKORDB_PORT": "6380",
            "LACLAUGPT_FALKORDB_GRAPH": DEFAULT_GRAPH,
        }
    )
    assert config.enabled is True
    assert (config.host, config.port, config.graph) == ("db.internal", 6380, DEFAULT_GRAPH)
    with pytest.raises(ValueError, match="restricted to the AI26 graph"):
        FalkorDBConfig(graph="pcm")


def test_read_only_guard_refuses_writes_procedures_and_multiple_statements():
    for statement in (
        "CREATE (n:Source {id: $id})",
        "MATCH (n) SET n.reviewed = true",
        "MATCH (n) DETACH DELETE n",
        "MERGE (n:Source {id: $id})",
        "CALL db.idx.fulltext.queryNodes('x', 'y')",
        "LOAD CSV FROM 'file:///etc/passwd' AS row RETURN row",
        "RETURN 1; MATCH (n) DELETE n",
    ):
        with pytest.raises(UnsafeQueryError):
            ensure_read_only(statement)


def test_read_only_guard_ignores_keywords_inside_strings_and_comments():
    assert ensure_read_only("RETURN 'CREATE MERGE DELETE' AS phrase")
    assert ensure_read_only("// CREATE is only a comment\nRETURN 1 AS ok")
    assert ensure_read_only("MATCH (n) RETURN n.name AS name LIMIT 5")


def test_query_maps_columns_and_applies_the_row_bound():
    graph = FakeGraph(
        FakeResult(
            [("String", "id"), ("String", "kind")],
            [["a", "Source"], ["b", "Actor"]],
        )
    )
    client = FalkorDBClient(FalkorDBConfig(enabled=True, max_rows=5), graph=graph)
    rows = client.query("MATCH (n) RETURN n.id AS id, n.kind AS kind")
    assert rows == [{"id": "a", "kind": "Source"}, {"id": "b", "kind": "Actor"}]
    with pytest.raises(RowLimitExceeded):
        client.query("MATCH (n) RETURN n.id AS id, n.kind AS kind", max_rows=1)


def test_query_errors_name_the_exception_but_not_the_server_text():
    graph = FakeGraph(error=ValueError("password=hunter2 and a private source URL"))
    client = FalkorDBClient(FalkorDBConfig(enabled=True), graph=graph)
    with pytest.raises(FalkorQueryError) as excinfo:
        client.query("RETURN 1 AS ok")
    message = str(excinfo.value)
    assert "ValueError" in message
    assert "hunter2" not in message


def test_config_repr_and_health_do_not_expose_the_password():
    config = FalkorDBConfig(enabled=True, password="top-secret")
    assert "top-secret" not in repr(config)
    client = FalkorDBClient(config, graph=FakeGraph())
    status = client.health()
    assert status["graph"] == DEFAULT_GRAPH
    assert "password" not in status
    assert "top-secret" not in str(status)


def test_health_rejects_rows_that_exceed_the_bound_before_returning():
    graph = FakeGraph(FakeResult([("String", "ok")], [["1"], ["2"]]))
    client = FalkorDBClient(FalkorDBConfig(enabled=True, max_rows=1), graph=graph)
    with pytest.raises(RowLimitExceeded):
        client.health()
