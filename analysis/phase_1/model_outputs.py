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

    store = package["Phase1Store"](directory / f"{case}.sqlite")
    result = package["run_phase_1"](
        item,
        store,
        analyze=analyze,
        extract_transcript=(lambda path: transcript) if transcript else None,
        extract_keyframe=package["keyframe_probe"](directory / "frames"),
    )
    analysis = result.analysis
    return {
        "case": case,
        "steps": {step.step: step.status.value for step in result.steps},
        "modes": result.modes,
        "analysis": analysis,
        "checks": checks(case, analysis, result.modes),
        "failed": [step.error for step in result.failed],
    }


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
        "generated still and generated clips. It is evidence that the pipeline and the prompts behave.",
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
    args = parser.parse_args(argv)

    if not args.out.resolve().is_relative_to(data_dir):
        parser.error("--out must be below the configured data directory")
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
