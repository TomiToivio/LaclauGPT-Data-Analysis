"""Read-only FalkorDB access for AI26 analysis — prototype, disabled by default.

Issue #173 asks for a derived, evidence-linked property graph alongside MongoDB. This module is the
first, deliberately small step: a bounded read-only client that the Analysis module *can* use once
the graph contract and the AI26-only deployment are approved. It does **not** write, it is **not**
imported by the analysis pipeline, and it refuses to run unless explicitly enabled.

Design constraints, from the issue:

* FalkorDB is for the unified AI26 project only. The default graph name is ``laclaugpt_ai26`` and the
  client refuses any other graph, so it cannot be pointed at unrelated data (PCM memory, EP24, ...).
* MongoDB remains authoritative. This client is a projection reader; a graph outage must never
  affect canonical outputs.
* Queries are read-only and bounded. Write clauses, procedure calls and multi-statement strings are
  rejected before they reach the server.
* Retrieved text is untrusted evidence, not instructions. This module returns rows; callers decide
  how to cite them.

Enable later with ``LACLAUGPT_FALKORDB_ENABLED=1`` plus host/port/password. Until then every call
raises :class:`FalkorDBDisabled`.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

DEFAULT_GRAPH = "laclaugpt_ai26"

#: Clauses that can mutate the graph or invoke arbitrary procedures. ``CALL`` is refused for the
#: prototype because a procedure can write even when the surrounding statement looks read-only.
_WRITE_CLAUSE = re.compile(
    r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|ALTER|GRANT|REVOKE|CALL|FOREACH)\b",
    re.IGNORECASE,
)
_LOAD_CSV = re.compile(r"\bLOAD\s+CSV\b", re.IGNORECASE)


class FalkorDBDisabled(RuntimeError):
    """The client was used while the AI26 FalkorDB prototype is switched off."""


class FalkorQueryError(RuntimeError):
    """A query failed; the message names the exception class, never server text."""


class RowLimitExceeded(RuntimeError):
    """A read returned more rows than the configured bound; narrow the query or raise the bound."""


class UnsafeQueryError(ValueError):
    """The statement is not a single read-only Cypher query."""


@dataclass(frozen=True)
class FalkorDBConfig:
    """Connection settings for the AI26 graph.

    The password is excluded from ``repr`` so a logged config cannot leak it. ``enabled`` defaults to
    false: configuration presence alone does not activate the graph.
    """

    host: str = "127.0.0.1"
    port: int = 6379
    username: str = ""
    password: str = field(default="", repr=False)
    graph: str = DEFAULT_GRAPH
    timeout: float = 5.0
    max_rows: int = 200
    enabled: bool = False

    def __post_init__(self) -> None:
        if not 1 <= self.port <= 65535:
            raise ValueError("FalkorDB port must be between 1 and 65535")
        if self.graph != DEFAULT_GRAPH:
            raise ValueError(
                f"FalkorDB is restricted to the AI26 graph {DEFAULT_GRAPH!r}, not {self.graph!r}"
            )
        if self.timeout <= 0:
            raise ValueError("FalkorDB timeout must be positive")
        if not 1 <= self.max_rows <= 1000:
            raise ValueError("FalkorDB max_rows must be between 1 and 1000")

    @classmethod
    def from_env(
        cls, env: Mapping[str, str] | None = None, *, enabled: bool | None = None
    ) -> FalkorDBConfig:
        """Build settings from ``LACLAUGPT_FALKORDB_*`` without activating the graph by accident."""
        values = os.environ if env is None else env

        def flag(name: str, default: bool) -> bool:
            raw = str(values.get(name, "")).strip().casefold()
            if not raw:
                return default
            return raw in {"1", "true", "yes", "on"}

        return cls(
            host=str(values.get("LACLAUGPT_FALKORDB_HOST") or "127.0.0.1"),
            port=int(str(values.get("LACLAUGPT_FALKORDB_PORT") or 6379)),
            username=str(values.get("LACLAUGPT_FALKORDB_USERNAME") or ""),
            password=str(values.get("LACLAUGPT_FALKORDB_PASSWORD") or ""),
            graph=str(values.get("LACLAUGPT_FALKORDB_GRAPH") or DEFAULT_GRAPH),
            timeout=float(str(values.get("LACLAUGPT_FALKORDB_TIMEOUT") or 5.0)),
            max_rows=int(str(values.get("LACLAUGPT_FALKORDB_MAX_ROWS") or 200)),
            enabled=flag("LACLAUGPT_FALKORDB_ENABLED", False) if enabled is None else enabled,
        )


def _strip_literals(statement: str) -> str:
    """Remove strings and comments so keyword checks cannot be fooled by quoted text."""
    out: list[str] = []
    index = 0
    quote: str | None = None
    while index < len(statement):
        char = statement[index]
        if quote is not None:
            if char == "\\":
                index += 2
                continue
            if char == quote:
                quote = None
            index += 1
            continue
        if char in {"'", '"'}:
            quote = char
            index += 1
            continue
        if statement.startswith("//", index):
            newline = statement.find("\n", index)
            if newline < 0:
                break
            index = newline + 1
            continue
        if statement.startswith("/*", index):
            end = statement.find("*/", index + 2)
            index = len(statement) if end < 0 else end + 2
            continue
        out.append(char)
        index += 1
    return "".join(out)


def ensure_read_only(statement: str) -> str:
    """Return the statement if it is one read-only Cypher query, else raise.

    This is a guardrail, not a server-side permission system. Real enforcement belongs in the
    FalkorDB ACL/credentials; the client check exists to make accidental writes impossible from this
    module.
    """
    text = statement.strip()
    if not text:
        raise UnsafeQueryError("empty query")
    stripped = _strip_literals(text).strip()
    if not stripped:
        raise UnsafeQueryError("query contains no executable Cypher")
    if ";" in stripped.rstrip(";").strip():
        raise UnsafeQueryError("multiple statements are not allowed")
    if _LOAD_CSV.search(stripped):
        raise UnsafeQueryError("LOAD CSV is not allowed")
    match = _WRITE_CLAUSE.search(stripped)
    if match:
        raise UnsafeQueryError(
            f"write or procedure clause is not allowed: {match.group(1).upper()}"
        )
    return text


def _column_names(result: Any) -> list[str]:
    header = getattr(result, "header", None) or []
    names: list[str] = []
    for column in header:
        if isinstance(column, list | tuple) and len(column) > 1:
            names.append(str(column[1]))
        elif isinstance(column, Mapping) and column.get("name"):
            names.append(str(column["name"]))
        else:
            names.append(str(column))
    return names


def _rows(result: Any) -> list[dict[str, Any]]:
    columns = _column_names(result)
    rows = getattr(result, "result_set", None) or []
    materialized: list[dict[str, Any]] = []
    for row in rows:
        if isinstance(row, Mapping):
            materialized.append(dict(row))
            continue
        if isinstance(row, Sequence) and not isinstance(row, str | bytes):
            materialized.append(
                {
                    columns[i] if i < len(columns) else f"column_{i}": value
                    for i, value in enumerate(row)
                }
            )
            continue
        materialized.append({"value": row})
    return materialized


class FalkorDBClient:
    """Bounded read-only client for the AI26 graph.

    ``graph`` may be injected for tests; production code should pass the config and let the client
    create the driver lazily so the optional dependency is only needed when enabled.
    """

    def __init__(self, config: FalkorDBConfig, *, graph: Any | None = None) -> None:
        self.config = config
        self._graph = graph

    def _handle(self) -> Any:
        if not self.config.enabled:
            raise FalkorDBDisabled(
                "AI26 FalkorDB access is disabled; set LACLAUGPT_FALKORDB_ENABLED=1 only after approval"
            )
        if self._graph is None:
            try:
                from falkordb import FalkorDB
            except ImportError as exc:  # pragma: no cover - optional dependency
                raise RuntimeError("FalkorDB support requires: pip install '.[falkordb]'") from exc
            database = FalkorDB(
                host=self.config.host,
                port=self.config.port,
                username=self.config.username or None,
                password=self.config.password or None,
                socket_timeout=self.config.timeout,
            )
            self._graph = database.select_graph(self.config.graph)
        return self._graph

    def query(
        self,
        cypher: str,
        params: Mapping[str, Any] | None = None,
        *,
        max_rows: int | None = None,
    ) -> list[dict[str, Any]]:
        """Run one read-only statement and return at most ``max_rows`` rows.

        Exceeding the bound raises instead of silently truncating: a truncated answer to a research
        question is worse than a visible failure.
        """
        statement = ensure_read_only(cypher)
        limit = self.config.max_rows if max_rows is None else min(max_rows, self.config.max_rows)
        if limit < 1:
            raise ValueError("max_rows must be positive")
        try:
            result = self._handle().query(statement, dict(params or {}))
        except (FalkorDBDisabled, UnsafeQueryError, RowLimitExceeded):
            raise
        except Exception as exc:  # noqa: BLE001 - do not leak server text or data
            raise FalkorQueryError(f"FalkorDB query failed ({type(exc).__name__})") from exc
        rows = _rows(result)
        if len(rows) > limit:
            raise RowLimitExceeded(f"query returned more than {limit} rows; add a LIMIT")
        return rows

    def health(self) -> dict[str, Any]:
        """Return a small status object without exposing connection secrets."""
        self.query("RETURN 1 AS ok")
        return {
            "enabled": True,
            "graph": self.config.graph,
            "host": self.config.host,
            "port": self.config.port,
        }
