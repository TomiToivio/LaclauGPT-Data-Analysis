"""A standalone deployment must be refused by the guard, not by the server, and before anything is written.

Measured on an isolated mongod 8.0.4 (2026-12-17, #394): the previous check asked whether the client exposed
`start_session`. Every pymongo client does, even against a standalone, so `_supports_transactions` answered
True, the replacement was entered, and the refusal arrived from the server as
`OperationFailure: Transaction numbers are only allowed on a replica set member or mongos`.

The write was still not performed and the prior current row survived — so this was a defect in *which* error
the operator sees and in where the decision is made, not in data safety. That distinction is the reason the
test asserts three things separately: the exception type, that no session was ever opened, and that the
collection was not touched.

The fake mirrors the shape `write_documents` uses (`find_one`, `insert_one`, `update_one`, `database.client`)
and is deliberately not the richer fixture in the generation-identity suite, whose client is `None` when
transactions are unavailable — which is exactly why the old check passed.
"""

from __future__ import annotations

import pytest
from tools.export_noopunk_results import PROJECT_ID, write_documents

SOURCE = "https://example.invalid/standalone-guard/1"


class _TopologyType:
    def __init__(self, name: str) -> None:
        self.name = name


class _Topology:
    def __init__(self, name: str) -> None:
        self.topology_type = _TopologyType(name)


class _Session:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def start_transaction(self):
        return self


class _Client:
    """A pymongo-shaped client whose topology says what it is connected to."""

    def __init__(self, topology_name: str) -> None:
        self.topology_description = _Topology(topology_name)
        self.topology_name = topology_name
        self.sessions_opened = 0

    def start_session(self):
        self.sessions_opened += 1
        if self.topology_name == "Standalone":
            raise AssertionError("a standalone deployment must never open a transaction session")
        return _Session()


class _Database:
    def __init__(self, client: _Client) -> None:
        self.client = client


class _Collection:
    def __init__(self, topology_name: str) -> None:
        self.database = _Database(_Client(topology_name))
        self.docs: list[dict] = []
        self.inserts = 0
        self.updates = 0

    def find_one(self, query, projection=None, **_kwargs):
        for doc in self.docs:
            if "superseded_by" in doc:
                continue
            if doc.get("project_id") == query.get("project_id") and doc.get("run_id") == query.get(
                "run_id"
            ):
                return {key: doc.get(key) for key in (projection or doc)}
        return None

    def insert_one(self, doc, **_kwargs):
        self.inserts += 1
        self.docs.append(dict(doc))

    def update_one(self, *_args, **_kwargs):
        self.updates += 1
        raise AssertionError("the fake stops here to prove the transaction path was entered")


def _doc(fingerprint: str) -> dict:
    return {
        "project_id": PROJECT_ID,
        "run_id": "standalone-run-1",
        "idempotency_key": "noopunk-source:source-1",
        "logical_idempotency_key": "noopunk-source:source-1",
        "source_url": SOURCE,
        "generation_fingerprint": fingerprint,
        "created_at": "2026-12-17T00:00:00Z",
    }


def test_a_standalone_topology_is_refused_by_the_guard_not_by_the_server():
    collection = _Collection("Standalone")
    write_documents(collection, [_doc("fp-A")])  # first insert needs no transaction, by design
    assert collection.inserts == 1

    with pytest.raises(RuntimeError, match="transactions are required"):
        write_documents(collection, [_doc("fp-B")])

    assert collection.database.client.sessions_opened == 0, (
        "no session may be opened on a standalone"
    )
    assert collection.inserts == 1, "a refused supersede must not write a successor row"
    assert collection.updates == 0


def test_a_standalone_topology_still_allows_the_first_insert():
    """The single-writer first insert is unchanged: no transaction is required to store a new source."""
    collection = _Collection("Standalone")
    counts = write_documents(collection, [_doc("fp-A")])
    assert counts["current"] == 1
    assert collection.docs[0]["idempotency_key"] == "noopunk-source:source-1"


def test_a_replica_set_topology_is_accepted_and_proceeds_to_the_transaction():
    """Positive control: the same fake, told it is a replica set, must not be refused by the guard."""
    collection = _Collection("ReplicaSetWithPrimary")
    write_documents(collection, [_doc("fp-A")])
    with pytest.raises(AssertionError, match="the transaction path was entered"):
        # The fake stops at the first update; reaching it proves the guard let the supersede through.
        write_documents(collection, [_doc("fp-B")])
    assert collection.database.client.sessions_opened == 1
