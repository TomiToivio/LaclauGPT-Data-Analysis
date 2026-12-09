"""Read completed core records and build the bounded prompt input a strategy sees.

A strategy does not re-analyse raw collection payloads and does not re-run the core. It reads records
the core has already finished with, and it shows the model exactly two things: the canonical source
text and the core's own summary of it. Nothing else is invented, and nothing else can be cited.

Three rules follow from that, and each one is enforced here rather than trusted to callers:

* **Project scope is a query, not a filter after the fact.** The collection name and the ``project_id``
  predicate are derived from the settings, so a strategy configured for ``ai26`` cannot reach another
  project's results by accident.
* **The input is a pure function of the record.** The rendered prompt and its SHA-256 decide whether a
  re-run is the same result or a new one, so the rendering has to be stable — no timestamps, no set
  iteration order, no reformatting that changes with the locale.
* **Truncation is visible.** A record longer than the input budget is cut at a stated character
  boundary and marked, because a model that was shown half an article must not be read as having
  interpreted the whole of it.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

#: Section names, in prompt order. They double as the citation vocabulary in ``contract.EVIDENCE_STAGES``.
STAGE_TEXT = "content.text"
STAGE_TITLE = "content.title"
STAGE_SUMMARY = "core.analysis.summary"


class SourceError(RuntimeError):
    """The corpus could not be read in the configured scope."""


@dataclass(frozen=True)
class StrategyInput:
    """One ready-to-prompt unit: the source record, its core annotation and the exact text shown."""

    source_id: str
    project_id: str
    platform: str = ""
    language: str = ""
    core_status: str = ""
    stages: Mapping[str, str] = field(default_factory=dict)
    input_digest: str = ""
    truncated: bool = False

    def render(self) -> str:
        """The exact user message the model receives, and the only text it may quote."""
        sections = [
            (
                "SOURCE",
                "\n".join(
                    line
                    for line in (
                        f"identity: {self.source_id}",
                        f"platform: {self.platform}" if self.platform else "",
                        f"language: {self.language}" if self.language else "",
                        f"core_status: {self.core_status}" if self.core_status else "",
                    )
                    if line
                ),
            )
        ]
        for stage in (STAGE_TITLE, STAGE_TEXT, STAGE_SUMMARY):
            value = self.stages.get(stage, "").strip()
            if value:
                sections.append((stage.upper(), value))
        body = "\n\n".join(f"[{name}]\n{value}" for name, value in sections)
        if self.truncated:
            body += (
                "\n\n[NOTE]\nThe source text was truncated at the configured input limit. "
                "Cite only what is shown."
            )
        return body


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _content(record: Mapping[str, Any]) -> Mapping[str, Any]:
    value = record.get("content")
    return value if isinstance(value, Mapping) else {}


def _source(record: Mapping[str, Any]) -> Mapping[str, Any]:
    value = record.get("source")
    return value if isinstance(value, Mapping) else {}


def _analysis(record: Mapping[str, Any]) -> Mapping[str, Any]:
    value = record.get("analysis")
    return value if isinstance(value, Mapping) else {}


def build_input(
    record: Mapping[str, Any],
    *,
    project_id: str,
    max_input_chars: int = 12_000,
) -> StrategyInput | None:
    """Turn one stored result/record into a prompt input, or ``None`` when it has nothing to read.

    ``record`` may be either a stored core result document (``result`` holds the canonical record) or
    a bare canonical record; the difference is only where the nested sections are found.
    """
    canonical = record.get("result")
    body = canonical if isinstance(canonical, Mapping) else record
    source_id = str(body.get("source_url") or record.get("source_url") or "").strip()
    if not source_id:
        return None
    content = _content(body)
    text = str(content.get("text") or "").strip()
    if not text:
        return None
    title = str(content.get("title") or "").strip()
    summary = str(_analysis(body).get("summary") or "").strip()
    source = _source(body)

    stages: dict[str, str] = {}
    if title:
        stages[STAGE_TITLE] = title
    truncated = len(text) > max_input_chars
    stages[STAGE_TEXT] = text[:max_input_chars]
    if summary:
        stages[STAGE_SUMMARY] = summary

    candidate = StrategyInput(
        source_id=source_id,
        project_id=project_id,
        platform=str(source.get("platform") or ""),
        language=str(source.get("language") or content.get("language") or ""),
        core_status=str(_analysis(body).get("status") or ""),
        stages=stages,
        truncated=truncated,
    )
    rendered = candidate.render()
    return replace(candidate, input_digest=_sha256(rendered))


def eligible(record: Mapping[str, Any], *, statuses: Iterable[str]) -> bool:
    """Does the core consider this record finished, and is there text to interpret?

    An unanalysed record is not a strategy input: re-running an interpretation over a record the core
    has not finished would let an optional extension substitute for the core.
    """
    canonical = record.get("result")
    body = canonical if isinstance(canonical, Mapping) else record
    if str(body.get("source_url") or "").strip() == "":
        return False
    status = str(_analysis(body).get("status") or "")
    if statuses and status not in set(statuses):
        return False
    return bool(str(_content(body).get("text") or "").strip())


def read_from_mongo(
    *,
    uri: str,
    database: str,
    project_id: str,
    statuses: Iterable[str],
    scan_limit: int,
    collection: str = "",
    max_time_ms: int = 60_000,
) -> list[dict[str, Any]]:
    """Read up to ``scan_limit`` eligible core results for one project, newest first."""
    from pymongo import MongoClient

    client = MongoClient(uri, serverSelectionTimeoutMS=10_000)
    try:
        names = collection or f"{project_id}__analysis_results"
        cursor = (
            client[database][names]
            .find({"project_id": project_id}, {"_id": 0})
            .sort("created_at", -1)
            .limit(max(scan_limit, 1))
            .max_time_ms(max_time_ms)
        )
        return [dict(document) for document in cursor if eligible(document, statuses=statuses)]
    except Exception as exc:  # noqa: BLE001 - name the class, never the server text
        raise SourceError(f"core results could not be read ({type(exc).__name__})") from exc
    finally:
        client.close()


def read_from_jsonl(path: str | Path) -> list[dict[str, Any]]:
    """Read a local fixture/export of canonical records (the offline profile)."""
    documents: list[dict[str, Any]] = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SourceError(f"{Path(path).name} line {number} is not JSON") from exc
        if not isinstance(value, Mapping):
            raise SourceError(f"{Path(path).name} line {number} is not an object")
        documents.append(dict(value))
    return documents


def iter_inputs(
    documents: Iterable[Mapping[str, Any]],
    *,
    project_id: str,
    statuses: Iterable[str],
    min_text_chars: int,
    max_input_chars: int,
) -> Iterator[StrategyInput]:
    """Yield the usable inputs, skipping records that are ineligible or too thin to interpret."""
    seen: set[str] = set()
    for document in documents:
        if not eligible(document, statuses=statuses):
            continue
        item = build_input(document, project_id=project_id, max_input_chars=max_input_chars)
        if item is None or item.source_id in seen:
            continue
        if len(item.stages.get(STAGE_TEXT, "")) < min_text_chars:
            continue
        seen.add(item.source_id)
        yield item
