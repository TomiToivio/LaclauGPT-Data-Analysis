"""Run the minimal Multimodality stage over one record or a JSONL batch (#905).

    python -m multimodality.minimal_pipeline.run --input records.jsonl --host noopunk --limit 5

Five steps, one directory per record, one record per artefact:

    step_1_preprocess.md   transcript, keyframe identity, mode ledger
    step_2_video.md        whole-video description (keyframe + transcript)
    step_3_frame.md        single-frame description
    step_4_semiotics.md    the analysis, ending with the structured record
    step_5_record.json     the validated record (also written to MongoDB/SQLite)
    run.json               what ran, on which model, and what was skipped

Resume is per record: a record whose ``step_5_record.json`` exists is not sent to a model
again, so a batch that fails at item 40 keeps items 1–39. ``--dry-run`` resolves the
provider, checks the media and writes nothing; it contacts no endpoint and no database.

EP24 is local-only by policy. A record whose ``project_id`` is ``ep24`` is refused on a
cloud provider rather than quietly sent.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from multimodality.minimal_pipeline import (
    providers,
    shared,
    step_1_extract,
    step_2_video,
    step_3_frame,
    step_4_semiotics,
    step_5_store,
)

LOCAL_ONLY_PROJECTS = {"ep24"}
CLOUD_PROVIDERS = {"qwen_cloud", "ollama_cloud"}
MEDIA_TYPES = {"video", "audio", "image"}


@dataclass
class ItemResult:
    """What happened to one record."""

    source_url: str
    status: str
    reason: str = ""
    folder: str = ""
    steps: dict[str, str] = field(default_factory=dict)


def _paths(folder: Path) -> dict[str, Path]:
    return {
        "payload": folder / "step_1_payload.json",
        "step_1": folder / "step_1_preprocess.md",
        "step_2": folder / "step_2_video.md",
        "step_3": folder / "step_3_frame.md",
        "step_4": folder / "step_4_semiotics.md",
        "record": folder / "step_5_record.json",
        "run": folder / "run.json",
    }


def _context_block(
    path: str | None,
    *,
    metadata: dict[str, Any] | None = None,
    terms: list[str] | None = None,
    fixture_path: str | None = None,
    rag: bool = False,
) -> str:
    """Optional context for Step 4, either supplied or retrieved.

    Three cases, all off by default: a block the caller already retrieved (``--context``),
    an offline fixture (``--rag-fixture``), and the live read-only graph (``--rag``), which
    reuses ``multimodality.rag_context`` and therefore the same opt-in switches (#797).
    Retrieval is a supporting operation: it never fails the step, and the Step 4 prompt is
    told this is background, not evidence of what the artefact says.
    """
    if path:
        return shared.read_text(path)
    if not (rag or fixture_path):
        return ""
    from multimodality import rag_context

    try:
        fixture = rag_context.load_fixture(fixture_path) if fixture_path else None
        client = rag_context.client_from_env() if fixture is None else None
        selected = rag_context.terms_from_metadata(metadata or {}, terms or ())
        return rag_context.context_block(terms=selected, client=client, fixture=fixture)
    except Exception as exc:  # noqa: BLE001 - optional context must not end a run
        print(f"context retrieval unavailable ({type(exc).__name__}); continuing without it")
        return ""


def process(
    material: shared.Material,
    config: providers.ProviderConfig,
    out_root: Path,
    *,
    keyframe_at: float = 1.0,
    context_block: str = "",
    with_video_context: bool = False,
    store_results: bool = True,
    allow_cloud_asr: bool = True,
    complete=providers.complete,
    transcribe=None,
    extract_frame=step_1_extract.extract_keyframe,
) -> ItemResult:
    """Run the five steps for one record and return what happened."""
    if material.project_id.lower() in LOCAL_ONLY_PROJECTS and config.name in CLOUD_PROVIDERS:
        return ItemResult(
            material.source_url,
            "skipped",
            reason="local-only study: cloud providers are not authorised",
        )
    if config.skip_media and material.media_type in MEDIA_TYPES:
        return ItemResult(
            material.source_url,
            "skipped",
            reason="this host does not process multimedia posts",
        )
    folder = Path(out_root) / material.key
    folder.mkdir(parents=True, exist_ok=True)
    paths = _paths(folder)

    payload = step_1_extract.preprocess(
        material,
        folder,
        keyframe_at=keyframe_at,
        transcribe=transcribe,
        extract_frame=extract_frame,
        allow_cloud_asr=allow_cloud_asr,
    )
    shared.write_json(paths["payload"], payload)
    shared.write_text(paths["step_1"], step_1_extract.render_readable(payload))

    video_text, video_meta = step_2_video.describe(payload, config, complete=complete)
    if video_text:
        shared.write_text(paths["step_2"], video_text)

    frame_text, frame_meta = step_3_frame.describe(
        payload,
        config,
        video_context=(video_text or "") if with_video_context else "",
        complete=complete,
    )
    if frame_text:
        shared.write_text(paths["step_3"], frame_text)

    analysis, analysis_meta = step_4_semiotics.analyse(
        payload,
        config,
        video_description=video_text or "",
        frame_description=frame_text or "",
        context_block=context_block,
        complete=complete,
    )
    shared.write_text(paths["step_4"], analysis)

    parsed, structure_meta = step_5_store.to_record(
        analysis, payload, analysis_meta, config, complete=complete
    )
    merges = step_5_store.normalise_labels(parsed, known=step_5_store.known_labels())
    shared.write_json(paths["record"], parsed.model_dump())
    stored = step_5_store.store(parsed, analysis, enabled=store_results)

    run_record = {
        "source_url": material.source_url,
        "folder": str(folder),
        "provider": config.name,
        "text_model": config.text_model,
        "vision_model": config.vision_model,
        "keyframe_at_s": keyframe_at,
        "steps": {
            "step_1": "ok",
            "step_2": video_meta,
            "step_3": frame_meta,
            "step_4": analysis_meta,
            "step_5": {**structure_meta, "merges": len(merges), "stored": stored},
        },
        "created_at": shared.now_iso(),
    }
    shared.write_json(paths["run"], run_record)
    return ItemResult(
        material.source_url,
        "completed",
        folder=str(folder),
        steps={"step_1": str(paths["step_1"]), "record": str(paths["record"])},
    )


def load_records(args: argparse.Namespace) -> list[shared.Material]:
    """Read the batch from JSONL, or build the single record from the flags."""
    if args.input:
        materials: list[shared.Material] = []
        for number, line in enumerate(Path(args.input).read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                materials.append(shared.Material.from_dict(json.loads(line)))
            except (ValueError, json.JSONDecodeError) as exc:
                raise SystemExit(f"{args.input}:{number}: {exc}") from exc
        return materials
    if not args.source_url:
        raise SystemExit("either --input or --source-url is required")
    metadata: dict[str, Any] = {}
    if args.metadata:
        metadata = json.loads(Path(args.metadata).read_text(encoding="utf-8"))
    return [
        shared.Material.from_dict(
            {
                "source_url": args.source_url,
                "project_id": args.project_id or "",
                "platform": args.platform or "",
                "captured_at": args.captured_at or "",
                "language": args.language or "",
                "title": args.title or "",
                "text": args.text or "",
                "media_path": args.media or "",
                "media_type": args.media_type or "",
                "record_id": args.record_id or "",
                "metadata": metadata,
                "transcript_path": args.transcript or "",
            }
        )
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Minimal Multimodality stage (#905)")
    parser.add_argument("--input", help="JSONL file, one record per line")
    parser.add_argument("--source-url")
    parser.add_argument("--project-id")
    parser.add_argument("--platform")
    parser.add_argument("--captured-at")
    parser.add_argument("--language")
    parser.add_argument("--record-id")
    parser.add_argument("--title")
    parser.add_argument("--text", help="The post's main text or caption")
    parser.add_argument("--media", help="Authorised local video/image/audio file")
    parser.add_argument("--media-type", choices=("video", "image", "audio", "text_only"))
    parser.add_argument("--metadata", help="JSON metadata file")
    parser.add_argument("--transcript", help="Existing transcript file (local-only studies)")
    parser.add_argument("--context", help="Optional retrieved context block")
    parser.add_argument(
        "--rag", action="store_true", help="Retrieve background context (opt-in graph)"
    )
    parser.add_argument(
        "--rag-fixture", help="Recorded context facts (JSON array) for an offline run"
    )
    parser.add_argument(
        "--rag-term", action="append", default=[], help="Extra context term; repeatable"
    )
    parser.add_argument("--provider", help="ollama_local | vllm | ollama_cloud | qwen_cloud")
    parser.add_argument("--host", help="laskin | noopunk | roihu | localhost")
    parser.add_argument("--text-model")
    parser.add_argument("--vision-model")
    parser.add_argument("--model", help="Set both models")
    parser.add_argument("--keyframe-at", type=float, default=1.0)
    parser.add_argument("--with-video-context", action="store_true")
    parser.add_argument("--out", help="Artifact root (default data/multimodality/minimal)")
    parser.add_argument("--no-store", action="store_true", help="Do not write MongoDB/SQLite")
    parser.add_argument("--no-cloud-asr", action="store_true", help="Refuse cloud ASR")
    parser.add_argument("--resume", action="store_true", help="Skip records already completed")
    parser.add_argument("--limit", type=int, default=0, help="Process at most N records")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    config = providers.resolve(
        args.provider,
        host=args.host,
        text_model=args.model or args.text_model,
        vision_model=args.model or args.vision_model,
    )
    materials = load_records(args)
    if args.limit:
        materials = materials[: args.limit]
    out_root = Path(args.out) if args.out else shared.out_root()
    transcribe = step_1_extract.qwen_cloud_transcriber if config.name == "qwen_cloud" else None

    if args.dry_run:
        selected = 0
        for material in materials:
            media = Path(material.media_path) if material.media_path else None
            exists = bool(media and media.is_file())
            blocked = (
                material.project_id.lower() in LOCAL_ONLY_PROJECTS
                and config.name in CLOUD_PROVIDERS
            )
            print(
                json.dumps(
                    {
                        "source_url": material.source_url,
                        "media_present": exists,
                        "media_type": material.media_type,
                        "provider": config.name,
                        "skip_media": config.skip_media,
                        "blocked": blocked,
                    },
                    ensure_ascii=False,
                )
            )
            selected += 0 if blocked else 1
        print(f"dry-run: {selected} of {len(materials)} records would run; nothing was written")
        return 0

    os.umask(0o077)
    results: list[ItemResult] = []
    for material in materials:
        folder = out_root / material.key
        if args.resume and (folder / "step_5_record.json").is_file():
            results.append(
                ItemResult(material.source_url, "skipped", "already completed", str(folder))
            )
            continue
        context_block = _context_block(
            args.context,
            metadata=material.metadata,
            terms=args.rag_term,
            fixture_path=args.rag_fixture,
            rag=args.rag,
        )
        try:
            results.append(
                process(
                    material,
                    config,
                    out_root,
                    keyframe_at=args.keyframe_at,
                    context_block=context_block,
                    with_video_context=args.with_video_context,
                    store_results=not args.no_store,
                    allow_cloud_asr=not args.no_cloud_asr,
                    transcribe=transcribe,
                )
            )
        except Exception as exc:  # noqa: BLE001 - one bad record must not end the batch
            results.append(
                ItemResult(material.source_url, "failed", f"{type(exc).__name__}: {exc}")
            )

    summary = {
        "provider": config.name,
        "text_model": config.text_model,
        "vision_model": config.vision_model,
        "completed": sum(r.status == "completed" for r in results),
        "skipped": sum(r.status == "skipped" for r in results),
        "failed": sum(r.status == "failed" for r in results),
        "items": [r.__dict__ for r in results],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if not summary["failed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
