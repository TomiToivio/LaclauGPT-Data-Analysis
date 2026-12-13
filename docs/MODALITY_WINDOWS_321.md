# Input windows for PDFs, recordings and images (#321 §2)

> **Scope: the half of #321 §2 that did not exist.** The *budget* already exists — `prompt_budget` (#425)
> — and is **not** duplicated here. What was missing is the step before a budget can be applied: deciding
> which part of a PDF, a recording or a video's frames is being analysed, and recording that decision.
>
> The module is **inert**: nothing imports it yet. It cannot affect the December core freeze until a
> caller passes it a cap.

## Two decisions kept apart

| layer | module | question it answers |
|---|---|---|
| allocation | `prompt_budget` (#425) | how many tokens each prompt section gets, given the context window |
| **windowing** | **`modality_windows` (this)** | **which pages / seconds / frames of an item are inside that allowance** |

Both use one counter: `prompt_budget.estimate_tokens`. A window is priced by the same function that
prices a section, so "fits" means the same thing on both sides, and the error type is the same
(`BudgetError`). A second token counter would have made two numbers that disagree about the same text.

## The conflict this module does not resolve

#321 §2 proposes **8 000 source tokens** per item as an initial default. #425 measured the deployed
AI26 profile and decided the opposite: *"do not raise the output ceiling, and do not lower the source
cap"* — 48k total, **20 000** for `current_source`, 12 000 for `previous_analysis`.

That is a real disagreement between a proposal and a measurement, and it is not a decision an
implementation should make in passing. `plan_item(cap_tokens=...)` therefore takes the cap as an
**input**; the module has no opinion about it. Adopting 8k for AI26 would contradict #425 and needs an
owner decision; leaving 20k means #321's validation step ("validate on deployed Ollama profiles,
reduce as necessary") is still open.

## Rules by modality

**PDF** — pages are selected **whole**, leading-first. A page that would exceed the cap is dropped, not
split: half a page reads as a complete sentence and becomes a quotation the source does not contain.
Page numbers travel with the selection so a citation stays checkable.

- no extractable text → `coverage: none`, `reason: scanned_or_empty`, note `ocr_required_or_empty`
  (the cue for local OCR or human review, never for "read")
- first page alone over the cap → `coverage: none`, `reason: first_page_exceeds_cap`; nothing is sent
- a blank page inside a document is **not** counted as coverage

**Audio / video** — the leading interval, 300 s by default, configurable via
`LACLAUGPT_MAX_MEDIA_SECONDS`. Total duration and analysed interval are both recorded. This is the
*opening* of the item, which is not the same as "the important 300 seconds"; the record says so.

- unknown duration → `coverage: none`, `reason: duration_unknown`; a limit that cannot be applied is
  not a limit, so nothing is analysed
- zero duration → `no_media`, a different fact from an unknown one

**Images** — at most one per item by default (`LACLAUGPT_MAX_IMAGES`). The rule is
`first_nonblank_frame_in_analysed_interval`: a frame outside the analysed interval is ineligible,
because a still from minute 40 of a video whose first 300 seconds were the evidence would caption the
analysis with something never examined. A still-image post falls back to
`post_image_when_no_frame_selected`. Blankness is supplied by the caller as a flag rather than guessed
from pixels here, so the rule is testable.

**Text** — a deterministic prefix with exact character offsets. Selection is *not* semantic: a summary
would be an unreviewed judgement about which sentences matter, and two runs over the same item must
select the same window.

## What every window carries

`coverage` (`full` / `partial` / `none`), `reason`, and the numbers that make the claim checkable:
`original_tokens` and `selected_tokens`, page numbers selected and omitted, total and analysed seconds,
the selected image's index and timestamp. `ItemWindows.as_record()` is the log line.

A consequence worth stating: **`analysable` is false when nothing usable was extracted.** A scanned
PDF and an empty text produce a refusal with a reason, not an empty prompt that the model answers
fluently.

## Test matrix (#321 §2's list)

| case | asserted |
|---|---|
| short text | full coverage, text unchanged |
| long text | partial, exact offsets, prefix identity |
| empty text | `no_text`, not an empty prompt |
| scanned PDF | `scanned_or_empty` + `ocr_required_or_empty` |
| long PDF | whole pages only, omitted pages recorded |
| blank page inside a document | not counted as coverage |
| first page over cap | nothing sent |
| long transcript (1 800 s) | 300 s analysed, total recorded |
| unknown duration | refused, not analysed in full |
| missing media | `no_media` distinguished from unknown |
| multiple images | exactly one, deterministic under reordering |
| frame outside interval | ineligible |
| text and pages together | refused as a declaration error |

25 tests, no network, no model, no corpus.

## Wiring, when someone does it

```python
from laclaugpt_data_analysis.modality_windows import plan_item
from laclaugpt_data_analysis.prompt_budget import resolve_budget, allocate

budget = resolve_budget(...)            # #425 decides the cap and section split
cap = budget.cap_for("current_source")  # the number this module must respect
windows = plan_item(cap_tokens=cap, pages=extracted_pages, duration_seconds=duration,
                    image_candidates=frames)
prompt_section_body = "".join(text for _, text in windows.pages.pages)
```

The extraction itself (which library produces pages, how frames are sampled) is deliberately **not**
part of this module: it belongs to the collectors, and #321 asks for the limits and the records, not
for a new PDF stack in the analysis package.

LaclauGPT
