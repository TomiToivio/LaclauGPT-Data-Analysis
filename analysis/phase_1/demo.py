#!/usr/bin/env python3
"""Run phase 1 over synthetic sources and show what the store holds (#675).

The package's tests prove the steps behave; this shows the result as a researcher would see it. It
uses a deterministic stand-in model, so the output is the pipeline's shape and not a claim about any
real model's quality: no network, no credentials, no corpus.

    python analysis/phase_1/demo.py
    python analysis/phase_1/demo.py --db /tmp/phase1-demo.sqlite3 --full

Two things worth watching in the table:

* the **modes** column — a text-only item is `text`; a silent video is `text,video` because no
  transcript was extracted, and the analysis is not allowed to imply it listened;
* the **steps** column — `skipped` (s) is a result with a reason, `failed` (F) is an error. Neither is
  an empty cell: "nothing to look at" and "we did not look" must never render the same.
"""

from __future__ import annotations

import argparse
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from social_semiotics import Phase1Store, SourceItem, run_phase_1  # noqa: E402

TEXT = (
    "Hallitus esittää tekoälyä koskevaa lakia. Opposition mukaan valvonta jää liian ohueksi, ja "
    "kansalaisjärjestöt vaativat riippumatonta viranomaista. Ministeri perustelee esitystä "
    "kilpailukyvyllä; kriitikot puhuvat perusoikeuksista."
)
SHORT = "Tekoälystä keskustellaan."


def analyse(prompt: str, media: str) -> str:
    """A deterministic stand-in for a model: same inputs, same output, no network."""
    if media.endswith((".jpg", ".png")):
        return (
            "A still shows a person at a lectern with a party logo behind them; the framing is "
            "frontal and the gaze meets the viewer. Legible writing appears on the backdrop."
        )
    if media.endswith((".mp4", ".mov")):
        return (
            "The clip shows the speaker walking to the lectern and beginning to speak. Camera framing "
            "is static. No audio was accessible, so no claims are made about tone or music."
        )
    if len(media) < 200:
        # A stand-in that always answers at length would hide the step-5 guard that refuses a thin
        # analysis; a short input gets a short answer, and the guard does its job visibly.
        return "Tekoäly mainitaan lyhyesti."
    return (
        "The item reports a government bill on artificial intelligence and an opposition objection "
        "that oversight is too thin, alongside a civil-society demand for an independent authority. "
        "Actors: the government, the opposition, civil-society organisations. "
        "Observation: the claims are attributed to institutional positions. "
        "Interpretation: the contrast between government and opposition organises the item. "
        "Limitations: no audience response and no debate outcome are available."
    )


def fixtures(root: pathlib.Path) -> tuple[list[SourceItem], pathlib.Path]:
    image = root / "frame.jpg"
    image.write_bytes(b"\xff\xd8\xff")
    video = root / "clip.mp4"
    video.write_bytes(b"\x00\x00\x00\x18ftypmp42")
    keyframe = root / "keyframe.jpg"
    keyframe.write_bytes(b"\xff\xd8\xff")
    return [
        SourceItem(source_id="demo/text-only", project_id="ai26", text=TEXT, language="fi"),
        SourceItem(
            source_id="demo/still-image",
            project_id="ai26",
            text=TEXT,
            language="fi",
            image_path=str(image),
        ),
        SourceItem(
            source_id="demo/video-no-transcript",
            project_id="ai26",
            text=TEXT,
            language="fi",
            video_path=str(video),
        ),
        SourceItem(source_id="demo/too-thin", project_id="ai26", text=SHORT, language="fi"),
        SourceItem(source_id="demo/no-text", project_id="ai26", text="", language="fi"),
    ], keyframe


def render(result, item: SourceItem) -> str:
    cells = []
    for name in (
        "preprocess",
        "multimodal_analysis",
        "video_analysis",
        "social_semiotics",
        "postprocess",
    ):
        found = result.step(name)
        marker = {"done": "d", "skipped": "s", "failed": "F"}.get(
            str(found.status) if found is not None else "", "?"
        )
        cells.append(marker)
    post = result.step("postprocess")
    modes = ",".join(post.output.get("modes_available", [])) if post and post.done else "—"
    note = ""
    if result.failed:
        note = f"  failed: {result.failed[0].step} — {result.failed[0].error}"
    elif post and post.done:
        note = f"  {post.output['characters']} chars, {post.output['paragraphs']} paragraph(s)"
    return f"{item.source_id:28} {' '.join(cells):11} {modes:24}{note}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db", type=pathlib.Path, help="keep the store here instead of a temp file"
    )
    parser.add_argument("--full", action="store_true", help="print the first full analysis")
    args = parser.parse_args(argv)

    temporary = args.db is None
    db = args.db or pathlib.Path(tempfile.mkdtemp(prefix="phase1-demo-")) / "phase1.sqlite3"
    db.parent.mkdir(parents=True, exist_ok=True)

    items, keyframe = fixtures(db.parent)
    store = Phase1Store(db)

    print(f"store: {db}")
    print()
    print(f"{'source':28} {'steps':11} {'modes':24}")
    print("-" * 78)
    results = []
    for item in items:
        result = run_phase_1(
            item,
            store,
            analyze=analyse,
            extract_keyframe=lambda _path: str(keyframe),
        )
        results.append((item, result))
        print(render(result, item))

    print()
    print(
        "steps: d=done s=skipped F=failed · the order is preprocess, image, video, analysis, postprocess"
    )
    print(
        "the video item has no transcript extractor here, so its modes are text+image+video, not audio"
    )

    if args.full:
        item, result = results[0]
        print()
        print(f"--- {item.source_id} ---")
        print(result.analysis)

    failures = [
        item.source_id
        for item, result in results
        if result.failed and item.source_id != "demo/too-thin"
    ]
    if failures:
        print(f"\nunexpected failures: {', '.join(failures)}")
        return 1
    if temporary:
        print(f"\n(the temporary store at {db} is left in place so the rows can be inspected)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
