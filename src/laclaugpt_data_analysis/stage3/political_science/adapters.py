"""Read-only external reference adapters (#833).

The rule this module exists to enforce is short: **reference data flows in, corpus content never flows out.**

An external service may be asked "what do you know about the name *Sanna Marin*?" It may never be sent a
post, a transcript, a researcher note, an alias list from a restricted study, or anything that would allow the
service operator to reconstruct an EP24 or Hungary26 corpus. The adapter therefore accepts *names and type
hints* only, and refuses to be constructed for a restricted project.

Three further properties, all of which are about being able to trust a link six months later:

* **Snapshots are versioned.** A response is cached under a snapshot id and the id is recorded with every
  identifier derived from it. Re-verification needs the snapshot, not the network.
* **Responses are cached and rate-limited.** A research corpus is not a denial-of-service tool.
* **No adapter is a default.** With no adapter configured, linking works from the local registry alone.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

#: Projects whose material may never be sent to an external service, by name.
RESTRICTED_PROJECTS: frozenset[str] = frozenset({"ep24", "hungary26", "brazil26"})


class AdapterRefused(RuntimeError):
    """Raised when an adapter is asked to do something the data-protection boundary forbids."""


@dataclass(frozen=True)
class ReferenceCandidate:
    """One candidate returned by a reference service."""

    scheme: str
    value: str
    label: str
    entity_type: str = ""
    jurisdiction: str = ""
    score: float = 0.0
    source_url: str = ""


class ReferenceAdapter(Protocol):
    name: str
    snapshot: str

    def lookup(
        self, name: str, *, entity_type: str = "", jurisdiction: str = ""
    ) -> Sequence[ReferenceCandidate]: ...


@dataclass
class FixtureAdapter:
    """An offline adapter over a fixed table. The only adapter used in tests, and the one that documents the
    shape a real ParliamentSampo/Party Facts/Wikidata adapter must fill."""

    name: str = "fixture"
    snapshot: str = "fixture-1"
    rows: dict[str, list[ReferenceCandidate]] = field(default_factory=dict)

    def lookup(
        self, name: str, *, entity_type: str = "", jurisdiction: str = ""
    ) -> Sequence[ReferenceCandidate]:
        found = self.rows.get(name.strip().casefold(), [])
        return [
            c
            for c in found
            if (not entity_type or c.entity_type == entity_type)
            and (not jurisdiction or c.jurisdiction == jurisdiction)
        ]


class CachedAdapter:
    """Wraps an adapter with an on-disk snapshot cache and a minimum interval between calls."""

    def __init__(
        self, inner: ReferenceAdapter, cache_dir: str | Path, *, min_interval_s: float = 0.5
    ) -> None:
        self.inner = inner
        self.name = inner.name
        self.snapshot = inner.snapshot
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.min_interval_s = min_interval_s
        self._last_call = 0.0

    def _path(self, key: str) -> Path:
        safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in key)[:120]
        return self.cache_dir / f"{self.name}-{self.snapshot}-{safe}.json"

    def lookup(
        self, name: str, *, entity_type: str = "", jurisdiction: str = ""
    ) -> Sequence[ReferenceCandidate]:
        key = f"{name.casefold()}|{entity_type}|{jurisdiction}"
        path = self._path(key)
        if path.is_file():
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                return [ReferenceCandidate(**row) for row in payload["candidates"]]
            except (OSError, json.JSONDecodeError, KeyError, TypeError):
                # A corrupt cache entry is a cache miss, not a reason to guess.
                path.unlink(missing_ok=True)
        wait = self.min_interval_s - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()
        found = list(self.inner.lookup(name, entity_type=entity_type, jurisdiction=jurisdiction))
        path.write_text(
            json.dumps(
                {
                    "snapshot": self.snapshot,
                    "query": {
                        "name": name,
                        "entity_type": entity_type,
                        "jurisdiction": jurisdiction,
                    },
                    "candidates": [c.__dict__ for c in found],
                },
                ensure_ascii=False,
                sort_keys=True,
            ),
            encoding="utf-8",
        )
        return found


def assert_project_may_use_external_adapters(project_id: str) -> None:
    """Fail closed for restricted projects.

    Parliamentary speech is public; the *corpus* an EP24 study assembled from it is not, and neither are the
    researcher's notes or the alias list built while coding it.
    """
    if project_id.strip().casefold() in RESTRICTED_PROJECTS:
        raise AdapterRefused(
            f"project '{project_id}' may not use external reference adapters: its material must stay inside "
            "approved infrastructure. Resolve entities against a private snapshot instead"
        )


def assert_only_names(payload: Iterable[str]) -> None:
    """Guard for callers that assemble a payload themselves: names only, never document text."""
    for item in payload:
        if len(item) > 200 or "\n" in item:
            raise AdapterRefused(
                "an external lookup may carry a name, not a passage: refusing a payload that looks like text"
            )
