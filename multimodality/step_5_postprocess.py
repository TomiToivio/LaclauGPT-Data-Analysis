"""Step 5: postprocess — structured output from the readable analysis (#436).

Use a smaller model (default ``qwen3.6-flash``; exact model selectable later
per the issue, override with ``LACLAUGPT_QWENCLOUD_POSTPROCESS_MODEL``) to
convert the Step 4 readable analysis into a minimal JSON envelope *without
adding interpretations or replacing the original readable analysis*.

The human-written system prompt from ``system_prompts/step_5_postprocess.md``
is preserved verbatim. Per the issue the structure stays minimal: the JSON
holds the full readable analysis verbatim under ``analysis``. With a trusted evidence manifest, Step 5 also supports the versioned evidence-linked
representation from #783. Without one it preserves the legacy envelope.

Usage — local test interface (not the future post schema):::

    python multimodality/step_5_postprocess.py \\
        --analysis social-semiotics.md --output postprocessed.json
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    # Allow the documented local invocation from the repository root (issue #436).
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from multimodality import minimal
from multimodality.logging_setup import setup_logging
from multimodality.qwencloud import QwenCloudError, chat_text
from multimodality.storage import save_step_result

LOG = logging.getLogger("multimodality.step_5")

PROMPT_PATH = Path(__file__).parent / "system_prompts" / "step_5_postprocess.md"
FALLBACK_SYSTEM_PROMPT = """## System Prompt

You are a data formatting assistant.

Convert the supplied Multimodal Social Semiotic Analysis of Populism into valid JSON according to the supplied schema.

Do not perform any new analysis.

Do not add, remove, reinterpret or modify scientific observations or interpretations.

Preserve:
- Original-language quotations.
- Timestamps.
- References to evidence.
- Distinctions between observations and interpretations.
- Uncertainties and alternative interpretations.

Use null for missing scalar values and empty arrays for missing lists.

Return only valid JSON.

Do not include Markdown, explanatory text or code fences."""

# Minimal structured envelope: the complete readable analysis, verbatim.
SCHEMA_DESCRIPTION = """{
  "analysis": "the complete readable analysis, verbatim, as a single JSON string"
}"""

DEFAULT_POSTPROCESS_MODEL = "qwen3.6-flash"


def load_system_prompt() -> str:
    """Return the human-written Step 5 formatting prompt (verbatim)."""
    if minimal.profile():
        return minimal.prompt(5)
    if PROMPT_PATH.exists():
        return PROMPT_PATH.read_text(encoding="utf-8").strip()
    LOG.warning("system_prompts/step_5_postprocess.md not found; using embedded copy")
    return FALLBACK_SYSTEM_PROMPT.strip()


def build_user_prompt(analysis: str) -> str:
    """Supply the analysis and the minimal schema to the formatting model."""
    return (
        "Multimodal Social Semiotic Analysis of Populism:\n\n"
        f"{analysis}\n\n"
        "Schema:\n"
        f"{SCHEMA_DESCRIPTION}\n"
    )


def postprocess(
    analysis: str,
    *,
    system_prompt: str | None = None,
    model: str | None = None,
    analyser=chat_text,
    manifest: dict | None = None,
) -> dict:
    """Convert the readable analysis into the minimal structured output.

    ``analyser`` is injectable for tests. The returned dict is parsed from
    the model's JSON; the analysis text is preserved verbatim inside it.
    """
    prompt = system_prompt if system_prompt is not None else load_system_prompt()
    resolved_model = (
        model
        or os_getenv("LACLAUGPT_QWENCLOUD_POSTPROCESS_MODEL")
        or DEFAULT_POSTPROCESS_MODEL
    )
    user_prompt = build_user_prompt(analysis)
    if minimal.profile():
        from multimodality.minimal_output import Extraction, finish

        def request(system, user):
            if analyser is chat_text:
                return minimal.complete(5, analyser, system, user, model)
            return analyser(system, user, model=model)

        if manifest is None:
            schema_text = json.dumps(Extraction.model_json_schema())
            try:
                return finish(parse_json(request(prompt, analysis + "\nSchema: " + schema_text)), analysis)
            except ValueError as exc:
                raise QwenCloudError("Invalid minimal extraction") from exc
        prompt = "Serialize only supported observations and social_semiotic readings. Follow the trusted manifest schema."
    if manifest is not None:
        from multimodality.stage1_output import Stage1Output, validate_handoff

        # The host owns the inventory and located evidence. The model only
        # serializes observations and readings already present in Step 4.
        if set(manifest) != {"assets", "evidence"}:
            raise QwenCloudError("Step 5 manifest must contain assets and evidence")
        schema = Stage1Output.model_json_schema()
        keys = {"observations", "readings", "limitations", "unmapped"}
        schema["properties"] = {
            key: value for key, value in schema["properties"].items() if key in keys
        }
        schema["required"] = sorted(keys)
        user_prompt = (
            f"Step 4 analysis:\n{analysis}\n\n"
            f"Trusted manifest:\n{json.dumps(manifest, ensure_ascii=False)}\n\n"
            "Return only observations, readings, limitations and unmapped. "
            "Use only the supplied evidence IDs; do not invent evidence. "
            "Put unsupported statements in unmapped. Schema:\n"
            + json.dumps(schema, ensure_ascii=False)
        )
        parsed = parse_json(request(prompt, user_prompt) if minimal.profile() else analyser(prompt, user_prompt, model=resolved_model))
        if set(parsed) != keys:
            raise QwenCloudError(
                "Step 5 structured output has unexpected or missing fields"
            )
        try:
            validated = validate_handoff(
                {
                    **parsed,
                    **manifest,
                    "schema_version": "stage1.multimodal/1",
                    "analysis": analysis,
                },
                analysis,
            ).model_dump(mode="json")
            if minimal.profile():
                extra = postprocess(analysis, model=model, analyser=analyser)
                return {**extra, "handoff": validated}
            return validated
        except ValueError as exc:
            raise QwenCloudError(f"Step 5 invalid evidence links: {exc}") from exc

    parsed = parse_json(analyser(prompt, user_prompt, model=resolved_model))
    if set(parsed) != {"analysis"} or not isinstance(parsed["analysis"], str):
        raise QwenCloudError("Step 5 expected a single analysis string")
    # Never depend on a model copying evidence-rich prose accurately.
    return {"analysis": analysis}


def os_getenv(name: str) -> str | None:
    """Small indirection so tests can monkeypatch the model resolution."""
    import os

    return os.getenv(name)


def parse_json(raw: str) -> dict:
    """Parse the model's JSON, tolerating accidental code fences."""
    text = raw.strip()
    if text.startswith("```"):
        # A formatting model may still wrap; strip one fenced block.
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise QwenCloudError(f"Step 5 model returned invalid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise QwenCloudError("Step 5 structured output must be a JSON object")
    return parsed


def _run_dataset_mode(args: Any) -> int:
    """Researcher mode: read Step 4's results CSV and postprocess per post."""
    from multimodality.researcher import iter_dataset, run_step

    dataset = Path(args.dataset)
    if not dataset.is_file():
        print(
            f"Step 4 results CSV not found: {dataset}; run step_4_social_semiotics.py first."
        )
        return 1
    posts_dir = Path(args.posts_dir or (dataset.resolve().parent / "dataset"))

    rows = iter_dataset(dataset, limit=args.limit)
    if not rows:
        print("No rows to process in", dataset)
        return 0

    def process(
        row: dict[str, Any],
    ) -> tuple[str, dict[str, Any], str | None, dict[str, Any]]:
        source_id = str(row.get("source_id") or "unknown")
        post_dir = posts_dir / source_id.replace("/", "_")
        if minimal.profile() and minimal.blocked(post_dir):
            return source_id, {"skipped":"policy"}, None, {"status":"skipped:policy"}
        if not post_dir.is_dir():
            return (
                source_id,
                {"skipped": "no post dir"},
                None,
                {"status": "skipped:no-post-dir"},
            )
        analysis_path = post_dir / "social-semiotics.md"
        if not analysis_path.is_file():
            return (
                source_id,
                {"skipped": "no Step 4 analysis"},
                None,
                {"status": "skipped:no-step4"},
            )

        manifest_path = post_dir / "evidence-manifest.json"
        manifest = (
            json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest_path.is_file()
            else None
        )
        structured = postprocess(
            analysis_path.read_text(encoding="utf-8"),
            model=args.model,
            manifest=manifest,
        )
        out_json = post_dir / "postprocessed.json"
        out_json.write_text(
            json.dumps(structured, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return (
            source_id,
            {"structured": structured},
            json.dumps(structured, ensure_ascii=False, indent=2),
            {"status": "ok", "output": str(out_json)},
        )

    summary = run_step(
        "5", rows, process, save=not args.no_save, allow_cloud=args.allow_cloud, gate_cloud=not minimal.profile() or minimal.cloud()
    )
    return 0 if summary["failed"] == 0 else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest", type=Path, help="Trusted assets/evidence JSON for enriched output"
    )
    parser.add_argument(
        "--analysis", help="Path to the readable analysis (Step 4 output)"
    )
    parser.add_argument(
        "--output", default="postprocessed.json", help="Output structured JSON path"
    )
    parser.add_argument(
        "--model",
        help="Override the smaller postprocess model (default: qwen3.6-flash)",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=None,
        help="Researcher mode: path to the previous step's results CSV "
        "(default: data/multimodality/out/step_4_results.csv)",
    )
    parser.add_argument(
        "--posts-dir",
        type=Path,
        default=None,
        help="Researcher mode: per-post output directory from the earlier steps",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Researcher mode: process only the first N rows",
    )
    parser.add_argument(
        "--allow-cloud",
        action="store_true",
        help="Researcher mode: allow sending restricted EP24 rows to the cloud (gated by default)",
    )
    parser.add_argument("--log-level", default="INFO")
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Skip MongoDB/SQLite/CSV result storage for this run",
    )
    args = parser.parse_args(argv)

    setup_logging("step_5", args.log_level)

    if args.dataset or not args.analysis:
        if args.manifest:
            parser.error(
                "--manifest requires --analysis; dataset mode reads each post manifest"
            )
        if not args.dataset:
            from multimodality.storage import out_dir

            args.dataset = out_dir() / "step_4_results.csv"
        return _run_dataset_mode(args)

    analysis_path = Path(args.analysis)
    if not analysis_path.is_file():
        print(f"Analysis file not found: {analysis_path}", file=sys.stderr)
        return 1
    analysis = analysis_path.read_text(encoding="utf-8")

    try:
        manifest = (
            json.loads(args.manifest.read_text(encoding="utf-8"))
            if args.manifest
            else None
        )
        structured = postprocess(analysis, model=args.model, manifest=manifest)
    except (QwenCloudError, OSError, ValueError) as exc:
        print(f"Step 5 failed: {exc}", file=sys.stderr)
        return 1

    Path(args.output).write_text(
        json.dumps(structured, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Wrote {args.output}")
    if not args.no_save:
        save_step_result(
            "5",
            source_id=Path(args.output).stem,
            payload={"analysis": args.analysis, "structured": structured},
            readable=analysis,
            csv_row={"analysis": args.analysis, "output": args.output},
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
