"""Stage 1 → Stage 2 handoff: the evidence Stage 2 is allowed to interpret (#929).

Stage 1 produces a description with four kinds of material:

* **assets** — what was supplied, and whether it was usable (``available``, ``not_supplied``,
  ``inaccessible``, ``failed``);
* **evidence** — located source units: transcript spans, text, image regions, frame requests;
* **observations** — Stage 1's own descriptions of what is there;
* **readings** — Stage 1's social-semiotic *interpretations*.

Stage 2 may interpret located source evidence and Stage 1's observations. It may **not** treat
Stage 1's readings as source evidence: a reading is already an interpretation, and feeding it back
in as evidence would let one interpretation confirm the next. Readings are therefore counted and
reported, never handed over.

Three rules the tests pin:

1. **No invented text.** An evidence item's Stage 2 text is its Stage 1 ``description`` verbatim.
   The adapter never composes, summarises or repairs a passage.
2. **Missing modalities are recorded, not faked.** An asset whose status is not ``available``
   produces no Stage 2 evidence — there is nothing to cite — and is named in the receipt instead.
   Absence that becomes a fabricated evidence item is the failure mode this module exists to stop.
3. **No source evidence, no handoff.** If nothing usable was supplied, the caller gets an error, not
   an empty record that Stage 2 would then interpret into being.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Mapping

from .schema import InputRecord

_STAGE1 = Path(__file__).resolve().parents[1] / "multimodality" / "stage1_output.py"

#: Evidence ids are namespaced by origin so a Stage 1 observation and a source span can never
#: collide into one id, which would let an interpretation attach to the wrong unit.
SOURCE_PREFIX = "s1e:"
OBSERVATION_PREFIX = "s1o:"

#: Stage 1 evidence kinds that are located source material Stage 2 may cite. ``frame_request`` is
#: excluded: a request is an instruction to take a frame, not an observation of one.
CITABLE_EVIDENCE_KINDS = (
    "metadata",
    "text",
    "speech",
    "sound",
    "video_interval",
    "image_region",
    "frame",
    "audio_anchor",
)


def _stage1():
    name = "stage1_output"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, _STAGE1)
    if spec is None or spec.loader is None:  # pragma: no cover - packaging error
        raise ImportError(f"cannot load {name} from {_STAGE1}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _locator(item: Any) -> str:
    """The Stage 1 locator, with measured times appended so Stage 2 can cite the same span.

    A locator without its times cannot be checked against the asset, so the times travel with it
    rather than being dropped on the way into Stage 2.
    """
    parts = [item.locator]
    if item.start_ms is not None and item.end_ms is not None:
        parts.append(f"{item.start_ms}-{item.end_ms} ms")
    return " · ".join(part for part in parts if part)


def to_stage2_record(
    stage1: Mapping[str, Any] | Any, *, source_id: str
) -> tuple[InputRecord, dict[str, Any]]:
    """Build the Stage 2 input record, and the receipt describing what was and was not handed over.

    Returns ``(record, receipt)``. The receipt is what a reviewer reads to know which modalities
    were absent and which Stage 1 readings were deliberately withheld; it is not part of the
    record, because the locked Stage 2 contract has no field for it and inventing one would be a
    schema change.
    """
    module = _stage1()
    payload = (
        stage1
        if isinstance(stage1, module.Stage1Output)
        else module.Stage1Output.model_validate(stage1)
    )

    assets = {asset.id: asset for asset in payload.assets}
    unavailable = [
        {"asset_id": asset.id, "kind": asset.kind, "status": asset.status, "origin": asset.origin}
        for asset in payload.assets
        if asset.status != "available"
    ]

    evidence: list[dict[str, Any]] = []
    skipped_unavailable: list[str] = []
    skipped_kind: list[str] = []
    for item in payload.evidence:
        asset = assets.get(item.asset_id)
        if asset is None or asset.status != "available":
            # Nothing to cite: an asset that was never supplied has no located content.
            skipped_unavailable.append(item.id)
            continue
        if item.kind not in CITABLE_EVIDENCE_KINDS:
            skipped_kind.append(item.id)
            continue
        entry: dict[str, Any] = {
            "id": f"{SOURCE_PREFIX}{item.id}",
            "source_id": source_id,
            "text": item.description,
            "locator": _locator(item),
            "kind": "source_text",
        }
        evidence.append(entry)

    for observation in payload.observations:
        evidence.append(
            {
                "id": f"{OBSERVATION_PREFIX}{observation.id}",
                "source_id": source_id,
                "text": observation.text,
                "locator": f"stage1 observation {observation.id} ({observation.mode})",
                "kind": "stage1_observation",
            }
        )

    if not any(entry["kind"] == "source_text" for entry in evidence):
        raise ValueError(
            "no citable source evidence: Stage 2 cannot interpret a record whose only material is "
            "absent or interpretive"
        )

    record = InputRecord(source_id=source_id, evidence=evidence)
    receipt = {
        "source_id": source_id,
        "source_evidence_count": sum(1 for entry in evidence if entry["kind"] == "source_text"),
        "observation_count": sum(1 for entry in evidence if entry["kind"] == "stage1_observation"),
        "source_evidence_ids": [e["id"] for e in evidence if e["kind"] == "source_text"],
        "observation_ids": [e["id"] for e in evidence if e["kind"] == "stage1_observation"],
        "withheld_readings": [{"id": r.id, "kind": r.kind} for r in payload.readings],
        "unavailable_assets": unavailable,
        "evidence_dropped_for_unavailable_asset": skipped_unavailable,
        "evidence_dropped_for_kind": skipped_kind,
        "stage1_limitations": list(payload.limitations),
        "stage1_analysis": payload.analysis,
    }
    return record, receipt


def absent_modalities(receipt: Mapping[str, Any]) -> list[str]:
    """The modalities a reader must hold in mind when reading the Stage 2 result.

    Returned as ``kind:status`` strings (``video:not_supplied``) so a coverage claim cannot quietly
    describe a record whose video was never supplied as if it had been read.
    """
    return sorted(
        f"{item['kind']}:{item['status']}" for item in receipt.get("unavailable_assets") or []
    )
