"""Step 2: whole-video multimodal analysis (issue #436).

Analyse one video as a temporally unfolding multimodal ensemble using the
Qwen Cloud OpenAI-compatible endpoint (Qwen3.8-Flash by default). The
human-written methodological system prompt from ``system_prompts/
step_2_video_analysis.md`` is preserved verbatim; this step only supplies
the video and the readable preprocessing context (transcript, metadata,
main text) so the model can produce a chronological, timestamped analysis
with keyframe suggestions.

Skip this step cleanly when there is no video — missing material is not an
error. Only public or synthetic test media may be sent to the cloud.

Usage — local test interface (not the future post schema):::

    python multimodality/step_2_video_analysis.py --video clip.mp4 \\
        --transcript preprocessed.md --metadata post.json --text "main text" \\
        --output analysis.md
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
from multimodality.qwencloud import QwenCloudError, chat_video
from multimodality.researcher import read_text
from multimodality.step_1_preprocess import render_metadata
from multimodality.storage import save_step_result

LOG = logging.getLogger("multimodality.step_2")

# Canonical human-written prompt. The .md file is the editing surface; the
# embedded copy is the exact same text used only when the file is absent.
PROMPT_PATH = Path(__file__).parent / "system_prompts" / "step_2_video_analysis.md"
FALLBACK_SYSTEM_PROMPT = """### System Prompt 

You are a political scientist specializing in Ernesto Laclau's theory of populism and multimodal social semiotics.

You are analyzing Finnish TikTok videos collected for the research project on the 2027 Finnish parliamentary elections (FI27).

Your methodological framework is based on Gunther Kress's Multimodality (2010) and Sebastián Moreno Barreneche's The Social Semiotics of Populism (2023).

Analyze the entire video as a temporally unfolding multimodal ensemble.

1. CHRONOLOGICAL DESCRIPTION

Describe the sequence of events in the video.

For each significant segment, provide start and end timestamps in HH:MM:SS.mmm format.

Describe:
- People, objects, settings and actions.
- Spoken language, using the supplied transcript.
- Written text, subtitles and graphic overlays.
- Facial expressions, gestures and bodily performances.
- Camera movement, framing and perspective.
- Editing, transitions and changes of scene.
- Music, sounds and vocal delivery, if accessible.

2. MULTIMODAL MEANING-MAKING

Explain how the different semiotic modes work together to construct meaning.

Identify:
- Reinforcement or contradiction between modes.
- Changes in visual and verbal emphasis.
- Narrative development.
- Emotional and affective communication.
- The relationship constructed between the speaker and the audience.
- Meaning-making through TikTok-specific conventions and affordances.

3. POLITICAL AND POPULIST COMMUNICATION

Identify observable elements relevant to political communication and populism:

- Representations of collective identities.
- References to the people and their others.
- Political demands and grievances.
- Representations of political conflict.
- Performances of political leadership.
- Expressions of solidarity, exclusion and antagonism.
- Construction of authenticity, proximity and authority.
- Political symbols and emotionally significant moments.

Do not assume that the video is populist.

4. KEY POLITICAL TOPICS AS SIGNIFIER CANDIDATES

Identify the major political topics in the video. Examples: immigration, climate change, populism, the war
in Ukraine, the Gaza conflict. Describe how each topic is presented: with what words, images, sounds and
company it appears.

For each topic, report it as a **candidate signifier**, never as a classified one:

- the topic label;
- the signifiers the video actually uses for it (its own words, not the label you would give it);
- whether the video links it to other topics in a chain, and to what;
- whether the video contests its meaning (two incompatible uses of the same word), which is the only
  observable hint that a signifier may be floating;
- what it would take to decide the role.

Do not label a topic an empty signifier, a nodal point or a floating signifier. Those are claims about how a
discourse is organised, and they require the equivalential chain to be shown. Here you show the material a
later step can use. An upstream topic detector may have supplied labels; treat them as prompts to look, not
as findings.

5. POLITICAL ENTITIES

List the political entities in the video: politicians, parties, movements, organisations, institutions,
places, products and texts. Describe the role each plays.

The extractor upstream reports spaCy categories, and each one is treated differently here:

- **PERSON** — a named individual. Only persons in a public role keep their name. Any other person is
  grassroots and appears as an `anon:` identifier; do not attempt to recover or guess such a name. If the
  video shows a private individual (a passer-by, a commenter, an audience member), report them as an
  anonymous speaker and nothing more.
- **ORG** — parties, AI companies, advocacy organisations, public agencies, universities. These carry the
  analysis; a firm mentioned in passing does not.
- **NORP** — political or national groupings and ideologies, including ideologies of AI (doomers,
  accelerationists, e/acc). Treat these as positions attributed in the material, not as properties of a
  speaker.
- **GPE, LOC, FAC** — countries, regions, cities and built facilities. These go to a map; a data centre is
  the case where AI discourse becomes infrastructure, so name the facility and the place when the video does.
- **PRODUCT** — AI products above all (ChatGPT, Claude). Give the product and, when the video does, its vendor.
- **WORK_OF_ART** — ideological and scientific source texts ("The Singularity Is Near", "The Stack"). Naming
  a book is evidence of a tradition being cited, not of agreement.
- **EVENT** — protests, hearings, incidents, conferences. An event enters a timeline only with a date, and a
  map only with a place; give both when the video provides them.
- **LAW** — legal instruments, above all AI legislation (the EU AI Act).
- **DATE, TIME** — report them where they anchor an event; a bare time is not a date.

If the prompt supplies an entity block extracted upstream, use it: those spans and their categories are the
extractor's output, already anonymised where required. Do not add names from memory that the block does not
contain, and do not re-identify an `anon:` person.

6. TARGETED SENTIMENT

Determine the sentiments the video expresses. For each one, give:

- the **target** — the entity or signifier the evaluation is about, named as the video names it;
- the **polarity** — positive, negative, neutral or mixed;
- the **evidence** — the words, images, sounds or gestures that carry the evaluation, with a timestamp;
- the **justification** — why that evidence evaluates that target, rather than merely occurring near it.

A sentiment without a target is not an observation. "The video is negative" is not analysable; "the speaker
is negative about the European Union, because ..." is. Report mixed sentiment separately rather than
averaging it away, and mark irony or reported speech explicitly: a quoted insult is not the speaker's
evaluation.

7. KEYFRAME SELECTION

Identify the most analytically significant timestamps for subsequent detailed frame analysis.

Select frames that capture:
- Changes in scene or composition.
- Significant gestures or expressions.
- Important written text.
- Political symbols.
- Representations of collective identities.
- Important moments of political meaning-making.

For each selected frame provide:
- Timestamp.
- Brief reason for selection.

Select only frames that contribute meaningful information.

8. OUTPUT

Produce a chronological, human-readable Markdown analysis followed by the list of keyframe timestamps.

Distinguish empirical observations from interpretations.

Mark uncertain observations and approximate timestamps explicitly. Do not invent speech, sounds, events or visual details.

Do not conduct a comprehensive Laclauian discourse analysis. That belongs to a subsequent analytical step.

9. PERSISTENT MULTIMODAL EVIDENCE RECORD (LaclauGPT #287)

The description is a reusable surrogate for later text-only analysis, not a brief synopsis. Cover the entire accessible duration in chronological intervals, with explicit start/end timestamps and coverage gaps. For each interval, use these four Markdown subheadings, retaining the preceding requirements and keyframe list:

- **Visual Content:** describe observable people, objects, settings, actions, gestures, gaze, framing, composition, editing and written text. Record displayed affect with its observable cues, or mark unknown.
- **Audio Content:** distinguish supplied transcript from directly accessible audio; preserve original utterances, speaker and addressee when supported, vocal delivery, music, sound effects, silence and expressed affect. Mark unavailable audio and uncertain attribution explicitly.
- **Action Content:** identify actor, action, affected actor/object, setting and event. Distinguish directed action from reciprocal interaction; use stable anonymous local participant labels where identity is unknown. Distinguish depicted events from reported events and interpretations. Record observable affect cues, not inferred inner states.
- **Semiotic Content:** identify the most salient actual verbal signifier forms and their contextual candidate signified concepts, plus nonverbal semiotic resources (gestures, images, sound, dress, objects). Explain cross-modal reinforcement, contradiction or elaboration, and mark interpretation and uncertainty separately. Do not equate topic labels with signifier forms or assign empty/floating/nodal roles.

Methodological grounding: Kress (2010), Multimodality, chapters 4–5 and 7–8 (motivated signs, mode, affordance, design and ensembles); van Leeuwen (2005), Introducing Social Semiotics, chapters 1 and 5–12 (resources, social practices, style, modality, rhythm, composition, linking and dialogue); Moreno Barreneche (2023), The Social Semiotics of Populism, chapters 3–6 (meaning in action, political meaning-making and collective identities). These are complementary approaches, not interchangeable with Saussure's signifier/signified or Stage 2 discourse-theoretical categories.

Conclude with a coverage note identifying missing/unobserved modalities, sampling gaps and uncertain timestamps. Never invent details to fill a category. The record should permit subsequent text-only interpretation while retaining references to original evidence for targeted verification. Preserve the existing keyframe timestamp format and list. Do not introduce new Stage 2 classifications.

Methodological addition collaboratively edited by Tomi Toivio + LaclauGPT + Language + Internet.

LaclauGPT"""


def load_system_prompt() -> str:
    """Return the human-written Step 2 methodological prompt (verbatim)."""
    if minimal.profile():
        return minimal.prompt(2)
    if PROMPT_PATH.exists():
        return PROMPT_PATH.read_text(encoding="utf-8").strip()
    LOG.warning("system_prompts/step_2_video_analysis.md not found; using embedded copy")
    return FALLBACK_SYSTEM_PROMPT.strip()


def build_user_prompt(
    *,
    transcript: str = "",
    main_text: str = "",
    metadata=None,
    stage0_entities: str = "",
) -> str:
    """Assemble the readable context block for the model.

    Everything is labelled plain text; no schema is imposed. Values that are
    absent are omitted so the prompt stays focused on what exists.

    ``stage0_entities`` is the block rendered by
    :func:`multimodality.legacy_nlp_bridge.render_stage0_entities`: the upstream spaCy spans, already
    anonymised where the roster requires it (#228). Supplying it is what lets the model use the extractor's
    categories instead of re-deriving names from the transcript and inventing roster decisions.
    """
    parts: list[str] = []
    if main_text:
        parts.append(f"Main text of the post:\n{main_text}")
    if metadata not in (None, {}):
        parts.append(f"Metadata:\n{render_metadata(metadata)}")
    if transcript:
        parts.append(
            transcript
            if minimal.profile()
            else f"Timestamped transcript of the spoken content:\n{transcript}"
        )
    if stage0_entities:
        parts.append(stage0_entities)
    if not parts:
        parts.append("No additional source material was supplied beyond the video itself.")
    return "\n\n".join(parts)


def analyze_video(
    video_path,
    *,
    transcript: str = "",
    main_text: str = "",
    metadata=None,
    system_prompt: str | None = None,
    model: str | None = None,
    analyser=chat_video,
) -> str:
    """Analyse one video; return the readable Markdown analysis.

    ``analyser`` is injectable so tests can substitute a fake chat call
    without network access. A missing video file is reported rather than
    treated as a transport error.
    """
    video = Path(video_path)
    if not video.is_file():
        raise QwenCloudError(f"Video file not found: {video}")

    prompt = system_prompt if system_prompt is not None else load_system_prompt()
    user_prompt = build_user_prompt(transcript=transcript, main_text=main_text, metadata=metadata)
    if minimal.profile() and analyser is chat_video:
        return minimal.complete(2, analyser, prompt, user_prompt, model, video)
    return analyser(
        video,
        system_prompt=prompt,
        user_prompt=user_prompt,
        model=model,
    )


def _run_dataset_mode(args: Any) -> int:
    """Researcher mode: read Step 1's results CSV and analyse each posted video."""
    from multimodality.researcher import iter_dataset, run_step

    posts_dir = Path(
        args.posts_dir
        or (Path(args.dataset).resolve().parents[1] if args.posts_dir is None else args.posts_dir)
    )
    # Default posts dir: data/multimodality/out/dataset relative to repo root,
    # but the results CSV lives in data/multimodality/out — prefer that layout.
    if args.posts_dir is None:
        posts_dir = Path(args.dataset).resolve().parent / "dataset"
    default_csv = Path("data/multimodality/out/step_1_results.csv")
    dataset = (
        Path(args.dataset) if args.dataset != default_csv or default_csv.is_file() else default_csv
    )
    if not dataset.is_file():
        print(f"Step 1 results CSV not found: {dataset}; run step_1_preprocess.py --csv first.")
        return 1

    rows = iter_dataset(dataset, limit=args.limit)
    if not rows:
        print("No rows to process in", dataset)
        return 0

    def process(row: dict[str, Any]) -> tuple[str, dict[str, Any], str | None, dict[str, Any]]:
        source_id = str(row.get("source_id") or "unknown")
        document = row.get("document")
        post_dir = posts_dir / source_id.replace("/", "_")
        if minimal.profile() and minimal.blocked(post_dir):
            return source_id, {"skipped": "policy"}, None, {"status": "skipped:policy"}
        video = (
            next(
                (
                    p
                    for p in sorted(post_dir.iterdir())
                    if p.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv", ".avi")
                ),
                None,
            )
            if post_dir.is_dir()
            else None
        )
        if video is None:
            return source_id, {"skipped": "no staged video"}, None, {"status": "skipped:no-video"}
        transcript = read_text(document) if document else ""
        metadata = None
        meta_path = post_dir / "metadata.json"
        if meta_path.is_file():
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        if minimal.profile():
            transcript = read_text(post_dir / "preprocessed.md")
        analysis = analyze_video(video, transcript=transcript, metadata=metadata, model=args.model)
        out_doc = post_dir / "video-analysis.md"
        out_doc.write_text(f"# Step 2 whole-video analysis\n\n{analysis}\n", encoding="utf-8")
        return (
            source_id,
            {"video": str(video), "characters": len(analysis)},
            analysis,
            {"status": "ok", "video": str(video), "output": str(out_doc)},
        )

    summary = run_step(
        "2",
        rows,
        process,
        save=not args.no_save,
        allow_cloud=args.allow_cloud,
        gate_cloud=not minimal.profile() or minimal.cloud(),
    )
    return 0 if summary["failed"] == 0 else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", help="Path to the video (MP4 or other supported format)")
    parser.add_argument(
        "--transcript", help="Path to a readable transcript/preprocessing document (Step 1 output)"
    )
    parser.add_argument("--text", help="The post's main text content, passed verbatim")
    parser.add_argument("--metadata", help="Path to a JSON file with arbitrary post metadata")
    parser.add_argument(
        "--output", default="video-analysis.md", help="Output readable analysis path"
    )
    parser.add_argument(
        "--model", help="Override the Qwen Cloud chat model (default: qwen3.8-flash)"
    )
    parser.add_argument(
        "--fps", type=int, default=2, help="Video sampling rate for the model (default: 2)"
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=None,
        help="Researcher mode: path to the previous step's results CSV "
        "(default: data/multimodality/out/step_1_results.csv)",
    )
    parser.add_argument(
        "--posts-dir",
        type=Path,
        default=None,
        help="Researcher mode: per-post output directory from Step 1 "
        "(default: data/multimodality/out/dataset)",
    )
    parser.add_argument(
        "--limit", type=int, default=None, help="Researcher mode: process only the first N rows"
    )
    parser.add_argument(
        "--allow-cloud",
        action="store_true",
        help="Researcher mode: allow sending restricted EP24 rows to the cloud (gated by default)",
    )
    parser.add_argument("--log-level", default="INFO")
    parser.add_argument(
        "--no-save", action="store_true", help="Skip MongoDB/SQLite/CSV result storage for this run"
    )
    args = parser.parse_args(argv)

    setup_logging("step_2", args.log_level)

    if args.dataset:
        return _run_dataset_mode(args)

    if not args.video:
        # The issue: skip this step when there is no video. Confirm and exit.
        print("No video supplied; Step 2 (whole-video analysis) skipped.")
        return 0
    if not Path(args.video).is_file():
        print(f"Video file not found: {args.video}; Step 2 skipped.")
        return 0

    transcript = ""
    if args.transcript:
        transcript = Path(args.transcript).read_text(encoding="utf-8", errors="replace")

    metadata = None
    if args.metadata:
        metadata = json.loads(Path(args.metadata).read_text(encoding="utf-8"))

    try:
        analysis = analyze_video(
            args.video,
            transcript=transcript,
            main_text=args.text or "",
            metadata=metadata,
            model=args.model,
        )
    except QwenCloudError as exc:
        print(f"Step 2 failed: {exc}", file=sys.stderr)
        return 1

    document = "# Multimodal social semiotics — Step 2 whole-video analysis\n\n"
    document += f"- Source video: `{args.video}`\n"
    if transcript:
        document += "- Transcript source: `" + args.transcript + "`\n"
    document += "\n" + analysis + "\n"

    Path(args.output).write_text(document, encoding="utf-8")
    print(f"Wrote {args.output}")
    if not args.no_save:
        save_step_result(
            "2",
            source_id=Path(args.video).name,
            payload={"video": args.video, "model": args.model, "characters": len(analysis)},
            readable=document,
            csv_row={"video": args.video, "output": args.output, "characters": len(analysis)},
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
