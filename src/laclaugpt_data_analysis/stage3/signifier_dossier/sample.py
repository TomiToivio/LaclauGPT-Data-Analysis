"""Freezing the pilot sample, so the three views can only ever run over one sample (#297).

The experiment's validity rests on a sample that does not change between views and an annotation recorded
before model output is seen. Both are properties of a *frozen* file, not of good intentions, so this module
does the freezing and refuses the cases that would quietly invalidate the comparison:

* fewer than 30 or more than 50 passages — the comment's bound, not a suggestion to scale up mid-run;
* a passage without a speaker or a URL — an unattributed passage cannot support a claim about who
  articulated a signifier, and an unlinkable one cannot be checked by a reader;
* duplicate passage ids, which would silently merge two passages' evidence;
* a file whose digest no longer matches what was frozen, which means someone edited the sample after
  annotation began.

The digest is computed over a canonical serialisation (sorted keys, UTF-8, no whitespace variance), so two
machines freeze the same rows to the same hash.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .model import Passage

MIN_PASSAGES = 30
MAX_PASSAGES = 50


class SampleError(ValueError):
    """A sample that cannot be frozen as declared."""


@dataclass(frozen=True, slots=True)
class FrozenSample:
    """A sample plus the digest that makes "same sample" checkable."""

    sample_id: str
    frozen_at: str
    sha256: str
    passages: tuple[Passage, ...]

    def as_record(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "frozen_at": self.frozen_at,
            "sha256": self.sha256,
            "passage_count": len(self.passages),
            "passages": [
                {
                    "passage_id": p.passage_id,
                    "text": p.text,
                    "speaker": p.speaker,
                    "published": p.published,
                    "url": p.url,
                    "arena": p.arena,
                    "language": p.language,
                }
                for p in self.passages
            ],
        }


def _canonical(passages: Iterable[Passage]) -> str:
    payload = [
        {
            "passage_id": p.passage_id,
            "text": p.text,
            "speaker": p.speaker,
            "published": p.published,
            "url": p.url,
            "arena": p.arena,
            "language": p.language,
        }
        for p in passages
    ]
    return json.dumps(
        {"passages": payload}, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )


def digest(passages: Iterable[Passage]) -> str:
    """The sample's identity: canonical JSON, UTF-8, SHA-256."""
    return hashlib.sha256(_canonical(passages).encode("utf-8")).hexdigest()


def freeze_sample(
    rows: Iterable[Mapping[str, Any]],
    *,
    sample_id: str,
    min_passages: int = MIN_PASSAGES,
    max_passages: int = MAX_PASSAGES,
    require_url: bool = True,
) -> FrozenSample:
    """Turn raw rows into a frozen sample, refusing anything that would compromise the comparison."""
    if not sample_id.strip():
        raise SampleError("sample_id is required")
    if not 2 <= min_passages <= max_passages:
        raise SampleError("min_passages must be >= 2 and <= max_passages")

    passages: list[Passage] = []
    seen: set[str] = set()
    for index, row in enumerate(rows, start=1):
        try:
            passage = Passage(
                passage_id=str(row["passage_id"]).strip(),
                text=str(row["text"]),
                speaker=str(row["speaker"]).strip(),
                published=str(row.get("published") or "").strip(),
                url=str(row.get("url") or "").strip(),
                arena=str(row.get("arena") or "").strip(),
                language=str(row.get("language") or "").strip(),
            )
        except KeyError as exc:
            raise SampleError(f"row {index}: missing field {exc.args[0]!r}") from exc
        except ValueError as exc:
            raise SampleError(f"row {index}: {exc}") from exc
        if require_url and not passage.url:
            # A passage a reader cannot open is not verifiable evidence, whatever it says.
            raise SampleError(f"row {index} ({passage.passage_id}): url is required")
        if passage.passage_id in seen:
            raise SampleError(f"row {index}: duplicate passage_id {passage.passage_id!r}")
        seen.add(passage.passage_id)
        passages.append(passage)

    if len(passages) < min_passages:
        raise SampleError(
            f"{len(passages)} passage(s) is below the frozen minimum of {min_passages}: the pilot's "
            "comparison is defined on 30-50 passages, and a smaller sample changes the claim"
        )
    if len(passages) > max_passages:
        raise SampleError(
            f"{len(passages)} passage(s) exceeds the frozen maximum of {max_passages}: extend the study "
            "deliberately rather than enlarging the pilot"
        )

    return FrozenSample(
        sample_id=sample_id,
        frozen_at=datetime.now(UTC).isoformat(timespec="seconds"),
        sha256=digest(passages),
        passages=tuple(passages),
    )


def write_sample(sample: FrozenSample, path: str | Path) -> Path:
    """Write the frozen sample as JSON; the caller decides where, and it stays out of canonical records."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(sample.as_record(), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return target


def load_sample(path: str | Path) -> FrozenSample:
    """Read a frozen sample and refuse it if the digest no longer matches its contents."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    passages = tuple(
        Passage(
            passage_id=str(row["passage_id"]),
            text=str(row["text"]),
            speaker=str(row["speaker"]),
            published=str(row.get("published") or ""),
            url=str(row.get("url") or ""),
            arena=str(row.get("arena") or ""),
            language=str(row.get("language") or ""),
        )
        for row in data["passages"]
    )
    actual = digest(passages)
    stored = str(data.get("sha256") or "")
    if actual != stored:
        raise SampleError(
            f"sample digest mismatch for {path}: frozen {stored[:12]}…, contents {actual[:12]}… — the "
            "sample was edited after freezing, which invalidates any comparison recorded against it"
        )
    return FrozenSample(
        sample_id=str(data["sample_id"]),
        frozen_at=str(data.get("frozen_at") or ""),
        sha256=actual,
        passages=passages,
    )
