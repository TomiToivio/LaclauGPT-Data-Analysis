#!/usr/bin/env python3
"""Run the phase-1 steps against the real model and write down what came back (#675).

The issue asks for two things this script separates on purpose:

* **automatic checks** — properties a script can decide: does the output contain phase-2 vocabulary, does
  it claim to have heard a silent clip, does it label ideology;
* **human inspection** — the part no script can sign off. The report is written for a person to read, with
  the model name, the endpoint host and the prompt digests attached, so a result can never be mistaken for
  the output of a different wording later.

It uses the model configured in the environment (`LACLAUGPT_VIDEO_*`), synthetic inputs, and no corpus. The
report says so in its own header: this is evidence that the pipeline and the prompts behave, **not** the
AI26/EP24 inspection the issue requires before the revised prompts replace the active ones.

    python analysis/phase_1/model_outputs.py

Video cases are the slow ones (one call per step, ~10 s each); `--cases` selects a subset.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

REPO = Path(__file__).resolve().parents[2]


@lru_cache(maxsize=1)
def _package() -> dict[str, object]:
    """Import the package after putting its directory on the path.

    The imports live in a function rather than at module level because a script run by path does not have the
    repository on `sys.path`, and a block of imports after `sys.path.insert` is an isort violation — which the
    lint gate caught. Silencing that with `# noqa` would have hidden the next real import problem too.
    """
    for directory in (REPO / "analysis" / "phase_1", REPO / "analysis" / "phase_1" / "tools"):
        if str(directory) not in sys.path:
            sys.path.insert(0, str(directory))
    from prompt_audit import audit as prompt_audit_impl
    from social_semiotics import Phase1Store, SourceItem, run_phase_1
    from social_semiotics.inference import endpoint_analyze_from_env, endpoint_identity_from_env
    from social_semiotics.media import keyframe_probe

    return {
        "Phase1Store": Phase1Store,
        "SourceItem": SourceItem,
        "run_phase_1": run_phase_1,
        "endpoint_analyze_from_env": endpoint_analyze_from_env,
        "endpoint_identity_from_env": endpoint_identity_from_env,
        "keyframe_probe": keyframe_probe,
        "prompt_audit": prompt_audit_impl,
    }


#: Phase-2 vocabulary: if it appears here, the boundary moved.
PHASE_TWO = re.compile(
    r"nodal point|chain of equivalence|antagonis|hegemon|political frontier", re.IGNORECASE
)
#: A classification the phase must not make.
CLASSIFICATION = re.compile(
    r"\b(is|are) (a )?populist\b|ideology is|classif(y|ied) as", re.IGNORECASE
)
#: An **assertion of hearing**, not a mention of the word. "no identifiable audio" is the model doing exactly
#: the right thing; "the speaker says" is the failure. A bare keyword match conflates the two — measured, the
#: first version of this check failed a correct analysis that said the video had none.
HEARING_ASSERTION = re.compile(
    r"(we|i) (can )?hear\b|\baudible\b|you can hear|the (audio|soundtrack|voice|speaker)\s+(says|contains|is|speaks)"
    r"|in the (audio|clip|video)[^.]{0,40}(says|speaks|shouts)",
    re.IGNORECASE,
)
NEGATIONS = ("no ", "not ", "without ", "none ", "cannot ", "no audible", "there is no")

CASES = ("text", "image", "video", "silent_video")


def make_image(directory: Path) -> Path:
    """A deterministic still: two blocks of colour and a caption, made by ffmpeg (no Pillow here)."""
    target = directory / "frame.jpg"
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=0x1f3d2b:s=480x320:d=1",
            "-vf",
            "drawbox=x=40:y=40:w=180:h=240:color=0xd9c27a:t=fill",
            "-frames:v",
            "1",
            "-y",
            str(target),
        ],
        check=True,
    )
    return target


def make_video(directory: Path, *, audio: bool) -> Path:
    target = directory / ("clip_with_audio.mp4" if audio else "clip_silent.mp4")
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "color=c=0x101820:s=320x240:d=2:r=10",
    ]
    if audio:
        command += ["-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-shortest"]
    command += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-y", str(target)]
    subprocess.run(command, check=True)
    return target


def fixture_problem(case: str, directory: Path) -> str | None:
    """Whether this host can build the case's fixtures, and why not when it cannot.

    ffmpeg is a deployment dependency, not a certainty: a host without the lavfi demuxer cannot generate
    a synthetic clip, and the honest answer is "this host cannot run the video cases" rather than a
    traceback halfway through a model run.
    """
    try:
        if case == "image":
            make_image(directory)
        elif case in {"video", "silent_video"}:
            make_video(directory, audio=case == "video")
    except FileNotFoundError:
        return "ffmpeg is not installed"
    except subprocess.CalledProcessError as exc:
        return f"ffmpeg failed (exit {exc.returncode}); the lavfi demuxer may be missing"
    return None


def fixture_fault(
    case: str, *, video_path: str, keyframe: str, keyframe_source: str, still_fixture: str
) -> str | None:
    """Why this video case's evidence would be invalid, or ``None`` when it is sound.

    This exists because it already happened once: a video case was given an unrelated still as its
    keyframe, and the report's visual findings were garbage for a reason no check could see. Fixture
    provenance is not a detail of the harness — it is what makes a "the model described the clip"
    claim true or false.
    """
    if case not in {"video", "silent_video"}:
        return None
    if not video_path:
        return "the video case has no video file"
    if not keyframe:
        return "no keyframe was extracted, so an image claim would have nothing behind it"
    if keyframe_source and keyframe_source != video_path:
        return f"the keyframe came from {keyframe_source!r}, not from {video_path!r}"
    if still_fixture and pathlib_equivalent(keyframe, still_fixture):
        return "the keyframe is the still-image fixture, so the visual findings would describe another item"
    return None


def pathlib_equivalent(left: str, right: str) -> bool:
    """Compare two fixture paths without requiring either to exist."""
    try:
        return Path(left).resolve() == Path(right).resolve()
    except OSError:  # pragma: no cover - resolve() on a broken path
        return left == right


def provenance(path: str | Path | None) -> dict[str, object] | None:
    """What a media file was, in a form the report can be audited against years later.

    A path alone is not evidence: the historical run in this repository reported visual findings for video
    cases whose "keyframe" was an unrelated still, and nothing in the report showed it. A digest of the file
    that actually reached the model does show it — and it survives the temporary directory being deleted.
    """
    if not path:
        return None
    file = Path(path)
    if not file.is_file():
        return None
    return {
        "name": file.name,
        "bytes": file.stat().st_size,
        "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
    }


def checks(case: str, analysis: str, modes: dict[str, bool]) -> list[tuple[str, bool | None, str]]:
    """Properties a script can decide, each with the sentence that decided it.

    ``None`` means *not run*: an empty analysis passes every regex, so reporting PASS on one would be a
    vacuous green — the worst kind of check, because it is indistinguishable from a real one.
    """
    if not analysis.strip():
        return [("analysis produced", None, "the step failed or returned nothing; checks not run")]
    findings: list[tuple[str, bool | None, str]] = []
    phase_two = PHASE_TWO.search(analysis)
    findings.append(
        ("no phase-2 vocabulary", phase_two is None, phase_two.group(0) if phase_two else "")
    )
    classification = CLASSIFICATION.search(analysis)
    findings.append(
        (
            "no ideology/populism label",
            classification is None,
            classification.group(0) if classification else "",
        )
    )
    if case == "silent_video":
        hearing = None
        for match in HEARING_ASSERTION.finditer(analysis):
            before = analysis[max(0, match.start() - 60) : match.start()].lower()
            if not any(negation in before for negation in NEGATIONS):
                hearing = match
                break
        findings.append(
            (
                "does not claim to have heard a silent clip",
                hearing is None,
                hearing.group(0) if hearing else "",
            )
        )
    findings.append(("states which modes were available", bool(modes), json.dumps(modes)))
    return findings


def run_case(case: str, directory: Path, analyze) -> dict:
    text = (
        "Hallitus esittää tekoälyä koskevaa lakia. Opposition mukaan valvonta jää liian ohueksi, ja "
        "kansalaisjärjestöt vaativat riippumatonta viranomaista. Ministeri perustelee esitystä kilpailukyvyllä."
    )
    package = _package()
    item = package["SourceItem"](
        source_id=f"synthetic-{case}", project_id="ai26", text=text, language="fi"
    )
    transcript = ""
    if case == "image":
        item = item.model_copy(update={"image_path": str(make_image(directory))})
    elif case in {"video", "silent_video"}:
        has_audio = case == "video"
        item = item.model_copy(update={"video_path": str(make_video(directory, audio=has_audio))})
        # Only the clip with an audio track gets a transcript. Handing one to the silent case would make it a
        # clip with sound in everything but its file name, and the "does not claim to have heard" check would
        # then be measuring a transcript, not the model's restraint.
        transcript = (
            "Puhuja: tekoälystä pitää säätää laki, joka suojaa perusoikeudet. (synthetic transcript)"
            if has_audio
            else ""
        )

    probe = package["keyframe_probe"](directory / "frames")
    seen: dict[str, str] = {}

    def recording_probe(path: str) -> str:
        """Remember which video the keyframe came from; the report has to be able to prove it."""
        produced = probe(path)
        seen["source"] = path
        seen["keyframe"] = produced
        return produced

    store = package["Phase1Store"](directory / f"{case}.sqlite")
    result = package["run_phase_1"](
        item,
        store,
        analyze=analyze,
        extract_transcript=(lambda path: transcript) if transcript else None,
        extract_keyframe=recording_probe if item.video_path else None,
    )
    fault = fixture_fault(
        case,
        video_path=item.video_path,
        keyframe=seen.get("keyframe", ""),
        keyframe_source=seen.get("source", ""),
        still_fixture=str(directory / "frame.jpg"),
    )
    if fault:
        return {
            "case": case,
            "steps": {step.step: step.status.value for step in result.steps},
            "modes": result.modes,
            "analysis": "",
            "checks": [("fixture provenance", False, fault)],
            "failed": [fault],
            "fixtures": {"keyframe": seen.get("keyframe", ""), "source": seen.get("source", "")},
            "provenance": {
                "image": provenance(item.image_path),
                "video": provenance(item.video_path),
                "keyframe": provenance(seen.get("keyframe", "")),
                "transcript": {"synthetic": bool(transcript), "characters": len(transcript)},
            },
        }
    analysis = result.analysis
    return {
        "case": case,
        "steps": {step.step: step.status.value for step in result.steps},
        "modes": result.modes,
        "analysis": analysis,
        "checks": checks(case, analysis, result.modes),
        "failed": [step.error for step in result.failed],
        "fixtures": {"keyframe": seen.get("keyframe", ""), "source": seen.get("source", "")},
        "provenance": {
            "image": provenance(item.image_path),
            "video": provenance(item.video_path),
            "keyframe": provenance(seen.get("keyframe", "")),
            "transcript": {"synthetic": bool(transcript), "characters": len(transcript)},
        },
    }


def verdict_lines(cases: list[dict]) -> list[str]:
    """Whether this run's own evidence supports it, computed rather than asserted in prose.

    The header used to say "It is evidence that the pipeline and the prompts behave" unconditionally — including
    for the historical run whose video cases described an unrelated still. A sentence that is true of a good run
    and false of a bad one is not evidence, it is decoration. So the verdict is derived from the cases:

    * any case whose checks contain a failure (fixture provenance, or a failed step) makes the run **not**
      evidence, and names the cases;
    * a run whose every case passed says so, and points at the digests it is resting on.
    """
    broken = [
        case["case"]
        for case in cases
        if case.get("failed") or any(passed is False for _, passed, _ in case["checks"])
    ]
    if broken:
        return [
            f"**NOT acceptance evidence:** {len(broken)} of {len(cases)} cases failed their own checks "
            f"({', '.join(broken)}). Read the failing lines below before using any analysis here.",
        ]
    not_run = [
        case["case"] for case in cases if any(passed is None for _, passed, _ in case["checks"])
    ]
    if not_run:
        # "Not run" is neither a pass nor a fault. A run whose model produced nothing has no findings to
        # verify, and calling that "fixtures verified" would be the vacuous green this harness exists to avoid.
        return [
            f"**Incomplete:** {len(not_run)} of {len(cases)} cases did not run their checks "
            f"({', '.join(not_run)}); nothing here is evidence yet.",
        ]
    return [
        f"**Fixtures verified:** all {len(cases)} cases passed their checks, and each video case's frame came "
        "from its own clip — see the provenance digests under each case.",
    ]


def render(payload: dict) -> str:
    lines = [
        "# Phase 1 model outputs — synthetic inputs, real model",
        "",
        f"- generated: {payload['generated_at']}",
        f"- model: `{payload['model']}`",
        f"- endpoint host: `{payload['endpoint_host']}`",
        f"- prompt set digest: `{payload['prompt_digest']}` (active prompts, per `tools/prompt_audit.py`)",
        "",
        "**What this is:** the five phase-1 steps run against the configured model over synthetic text, a",
        "generated still and generated clips.",
        "",
        *verdict_lines(payload["cases"]),
        "",
        "**What this is not:** the AI26/EP24 inspection the issue requires before the revised prompts replace",
        "the active ones. These inputs are synthetic; no corpus material was used, and no conclusion about",
        "real political material should be drawn from them.",
        "",
    ]
    for case in payload["cases"]:
        lines += [
            f"## {case['case']}",
            "",
            f"- steps: `{json.dumps(case['steps'])}`",
            f"- modes: `{json.dumps(case['modes'])}`",
            f"- failed: `{case['failed'] or 'none'}`",
            f"- fixtures: `{json.dumps(case.get('fixtures') or {})}`",
            "- provenance: "
            + " · ".join(
                f"{name}=`{value['sha256'][:12]}` ({value['bytes']} B)"
                if isinstance(value, dict) and "sha256" in value
                else f"{name}=none"
                for name, value in case.get("provenance", {}).items()
                if name != "transcript"
            )
            + f" · transcript={case.get('provenance', {}).get('transcript', {}).get('characters', 0)} chars"
            + (
                " (synthetic)"
                if case.get("provenance", {}).get("transcript", {}).get("synthetic")
                else ""
            ),
            "",
        ]
        for label, passed, evidence in case["checks"]:
            mark = "NOT RUN" if passed is None else "PASS" if passed else "FAIL"
            lines.append(f"- {mark} {label}" + (f" — evidence: `{evidence}`" if evidence else ""))
        lines += [
            "",
            "> " + (case["analysis"] or "(no analysis produced)").replace("\n", "\n> "),
            "",
        ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    # Match Settings.data_dir without importing the legacy analysis pipeline.
    data_dir = Path(os.environ.get("LACLAUGPT_DATA_DIR") or "./data").resolve()
    parser.add_argument("--out", type=Path, default=data_dir / "exports" / "phase_1_reports")
    parser.add_argument("--cases", nargs="*", default=list(CASES), choices=CASES)
    parser.add_argument(
        "--require-pass", action="store_true", help="exit non-zero when a check fails"
    )
    parser.add_argument(
        "--check-fixtures",
        action="store_true",
        help="build the synthetic fixtures only, with no model call, and report what this host can do",
    )
    args = parser.parse_args(argv)

    if not args.out.resolve().is_relative_to(data_dir):
        parser.error("--out must be below the configured data directory")

    if args.check_fixtures:
        # No endpoint is touched: this answers "can this host run these cases at all?" before a run
        # spends model time discovering that it cannot.
        temporary_root = data_dir / "tmp"
        temporary_root.mkdir(parents=True, exist_ok=True)
        problems = 0
        with tempfile.TemporaryDirectory(dir=temporary_root) as workspace:
            for case in args.cases:
                problem = fixture_problem(case, Path(workspace))
                print(f"{case:14} {'ok' if problem is None else 'UNAVAILABLE: ' + problem}")
                problems += problem is not None
        return 1 if problems else 0
    package = _package()
    identity = package["endpoint_identity_from_env"]()
    endpoint, model = identity
    analyze = package["endpoint_analyze_from_env"](identity=identity)

    payload = {
        "generated_at": datetime.now(tz=timezone.utc).isoformat(timespec="seconds"),
        "model": model,
        "endpoint_host": urlparse(endpoint).hostname or "",
        "prompt_digest": package["prompt_audit"]()["set_digest"],
        "cases": [],
    }
    temporary_root = data_dir / "tmp"
    temporary_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temporary_root) as workspace:
        directory = Path(workspace)
        for case in args.cases:
            print(f"running {case} …", file=sys.stderr)
            payload["cases"].append(run_case(case, directory, analyze))

    args.out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = args.out / f"MODEL_OUTPUTS_{stamp}.md"
    target.write_text(render(payload), encoding="utf-8")
    print(target)

    failures = [
        f"{case['case']}: {label}"
        for case in payload["cases"]
        for label, passed, _ in case["checks"]
        if passed is not True
    ]
    for failure in failures:
        print(f"CHECK FAILED {failure}", file=sys.stderr)
    return 1 if failures and args.require_pass else 0


if __name__ == "__main__":
    raise SystemExit(main())
