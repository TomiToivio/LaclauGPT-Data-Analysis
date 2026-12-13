# Stage 1: one comprehensive description in four categories (#287)

Owner specification, 2026-12-10. Stage 1 no longer produces a free-text "transcription": it produces **the**
description of the artefact, and the media file is not opened again. That single requirement drives every
design decision below — if a later stage needs the file to understand the segment, the description failed.

## The contract

Per segment, four categories, each with its own affect field:

| Category | Fields | What it answers |
|---|---|---|
| **Visual** | `visual_content`, `visual_affect` | what is seen: who, doing what, where; framing, setting, legible on-screen writing; the affect the visual carries |
| **Audio** | `audio_content`, `audio_affect` | what is heard: who says what **to whom**, verbatim where intelligible; music, sound, silence; the affect carried by voice and sound |
| **Action** | `action_content`, `action_affect` | actors, actions, interactions and events: whether two actors interact or one acts upon another; events without a visible actor; the affect displayed in the act |
| **Semiotic** | `semiotic_content` | salient Saussurean signifiers and what they signify here, with Peirce's iconic/indexical/symbolic relation where it can be stated |

Plus `summary` — one prose description of the whole artefact that stands alone — and `modes_described`, so a
mode that was not received is visible rather than silently absent (`unreceivable_modes_note` says why).

## Why affect is inside every category and not a separate stage

Because the owner asked for it per category, and because the alternative loses information: a raised voice
and a lowered gaze are not the same kind of cue, and Stage 2's affect reading needs to know which mode
carried it. What the prompt forbids is the shortcut — **the cue is recorded, never the emotion label**:
"the voice rises and stops", not "anger". The label is Stage 2's job.

## What the model enforces

JSON Schema can require the fields; the Pydantic models (`Stage1Segment`, `Stage1Description`) enforce what
a schema cannot:

- timestamps are `HH:MM:SS.mmm` and parse, and each segment advances;
- segments **tile the artefact**: no gaps, no overlaps, each `start` equal to the previous `end`;
- a blank category is refused rather than accepted as "nothing there" — a category that was not described
  must not be faked;
- a missing affect is a missing observation, so all three affect fields are required.

## What changed from the previous contract

- `activity_and_events` is **replaced by** `action_content`, and the action category now states explicitly
  whether the segment shows an interaction between two actors or one actor acting upon another. The old name
  is no longer accepted by the schema.
- `summary` and `modes_described` are new and required.
- The terminology block (#228) is unchanged and still required by the prompt.

Stored Stage 1 blocks written under the previous prompt do not revalidate against this schema. They remain
readable in storage; the contract applies to new output, and any re-run of an old work directory must be
treated as a new run.

## Sources the wording draws on

Kress & van Leeuwen (2006) for the visual and action categories — participants, vectors, modality markers;
van Leeuwen (2005) for sound as a semiotic resource; Saussure (1916) and Peirce for the semiotic category;
Taylor (2003) for time-aligned segmentation. The affect rule follows the ontology's `affect` term: displayed,
never felt. Žižek's contribution (`docs/` in the umbrella repo, `DISCOURSE_THEORY_SCHOOL.md`) is deliberately
**not** in this contract: the fantasy structure he describes is an interpretation and belongs to a later
stage, not to a description of what is on screen.

## The three vocabularies, after the owner's decision (2026-12-10)

The three affect fields are **affect** in the Laclauian sense — the loading through which a signifier acquires
political force — recorded as a displayed cue. The polarity instruments elsewhere in the pipeline measure
**sentiment**; multimodal social semiotics sometimes calls what a participant displays **emotion**. The three
are kept apart in the contract (`ep24_compat/decisions.py`) and none is renamed into another: the empirical
work decides where they overlap, and Stage 1 runs meanwhile.
