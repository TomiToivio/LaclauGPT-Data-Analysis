# Legacy harvest audit #382

Source revision: `7655b88db000a43a4a18e72494dc0ee9c55c454a` (the legacy sources are unchanged at the archival commit `5978efc`, which touched only the notices). Destination baseline: `main` at the first port (`7d8b5e82f4039f81003d02806a406020c773d9fa`); later ports name their own baseline below. Both repositories: CC0 1.0 Universal. Source attribution: Tomi Toivio / LaclauGPT. This is a bounded audit, not a claim of full behavioral equivalence or production validation.

| Legacy source | Destination / disposition |
|---|---|
| ep24_status_identity.py + tests/test_ep24_status_identity_379.py | **Ported** to ep24_compat/status_identity.py and tests/test_ep24_status_identity_legacy.py; pure reporting only |
| ep24_eligibility.py + tests/test_ep24_eligibility_342.py, tests/test_ep24_upstream_eligibility.py | **Ported** to `ep24_compat/eligibility.py` and `tests/test_ep24_eligibility_legacy.py`: usable output beats a stale status flag, input routes are data rather than predecessor status, and the reprocessing manifest is deterministic. Not wired into the orchestrator — that behavioural change is its own review |
| ep24_scope.py + tests/test_ep24_issue95_scope_metadata.py, tests/test_issue346_step_scope.py | **Ported** to `ep24_compat/scope.py`: steps 0–9 active, nothing paused, the old switch accepted but inert. Its assertions live in the same destination test file as the eligibility port |
| roihu_frames.py (`clean_document`, `bounded_text`) | **Deferred, not ported.** Two pure helpers with no destination consumer: `modality_windows.bounded_*` already covers bounded text for the canonical pipeline, and copying a dataframe-row cleaner that nothing calls would add dead surface. The behaviour stays retrievable at the pinned revision |
| ep24_logging.py / ep24_logs.py | **Obsolete as a port.** Data Analysis has one logging convention (`logging_setup.py`, level + redaction); a second one from the legacy tree would be a competing convention, not a feature |
| ASR/OCR, puhti and roihu processing | Existing EP24 compatibility tree under src/laclaugpt_data_analysis/pipelines/ep24/src; compare remaining behavior before port |
| Earlier evidence and dependency fixes | Existing docs/PORT_FROM_MULTIMODAL.md records previous port decisions |
| Historical SNA/DNA, graph aggregation | Optional Phase 3; no mandatory port |
| Host-specific scripts and migration/reset scripts | Defer pending approved runtime audit; do not copy private configuration |
| Remaining unmatched tests | Review by behavior, not filenames; inventory not exhaustive |

No live data access, deployment or new collection. Remaining behavioral regression checks and CI must be reviewed before closure. Preserve historical URLs and do not write legacy code.

Every ported module carries the source revision and licence in its docstring, imports no storage or dataframe driver, and is covered by destination tests written from the legacy contract rather than copied blind. The remaining gap is pinned in the open: `tests/test_ep24_eligibility_legacy.py::test_the_harvest_is_not_wired_into_the_live_orchestrator` asserts that `ep24_stage_orchestrator.py` still gates a stage on its predecessor's status, so `ep24_compat.eligibility` is available and tested but not yet the live decision.

AI (愛) - Don't Collapse The Wave Function!

## Offline EP24 retry review (#955)

Adapted [ep24_eligibility.py](https://github.com/TomiToivio/LaclauGPT-Multimodal-Analysis/blob/5978efc74cf30cd985b4670f133170d2d581c426/ep24_eligibility.py)
and [its tests](https://github.com/TomiToivio/LaclauGPT-Multimodal-Analysis/blob/5978efc74cf30cd985b4670f133170d2d581c426/tests/test_ep24_eligibility_342.py)
from Tomi Toivio / LaclauGPT, CC0 1.0 Universal. The Data Analysis baseline
`66d869e` had identity counts but lacked this per-record, per-step retry selector.

Use one flat row per record in one authorized snapshot. Historical steps 0–9
are distinct from the current analytical phases. This example proposes only
the first record because the second already has an output.

```python
from laclaugpt_data_analysis.ep24_compat.eligibility import select_reprocess, summary_line

rows = [
    {"record_id": "a", "country": "FI", "asr_transcript": "example"},
    {"record_id": "b", "country": "FI", "laclau_status": "error", "laclau_summary_md": "kept"},
]
plan = select_reprocess(rows, [6], countries=["FI"])
assert [item["record_id"] for item in plan["selected"]] == ["a"]
print(summary_line(plan))
```

Pass relocated column names via `elided_by_country` for split exports.
The selector holds unverifiable results for review and excludes deleted rows,
running and skipped states from selection. A country filter excludes unlabelled rows.
Rows without IDs are ignored. Recorded errors can be candidates even when inputs
are absent. Check inputs, permissions and current claims before any replay.
Keep manifests private because they contain record IDs.

The pure Mongo prefilter is retained from the parallel harvest; live query execution and job submission remain outside this offline port.
No production wiring or data access. Run the synthetic checks with
`PYTHONPATH=src python -m pytest tests/test_ep24_eligibility_legacy.py tests/test_ep24_status_identity_legacy.py`.

## Archive verification · [#391](https://github.com/TomiToivio/LaclauGPT/issues/391)

Compared the [archived source](https://github.com/TomiToivio/LaclauGPT-Multimodal-Analysis/tree/5978efc74cf30cd985b4670f133170d2d581c426) against Data Analysis at `0f7b90fb7153958f726eaa7fdd676aa4642cabd4`. Attribution remains Tomi Toivio / LaclauGPT, CC0 1.0.

- **Adapt** `roihu_postprocess.py::_prompt_context` and `tests/test_step5_evidence_packet.py` in `ep24_compat/evidence.py` and `tests/test_archive_evidence.py`. Use the existing `modality_windows.bounded_text` for current-record speech, visible text and prior summary, in that order. The cap estimates text tokens across fields. It excludes prompt formatting. The summary remains a separate interpretation. Preserve the full original through the compatibility round trip.
- **Already present** in the frozen snapshot are the historical character-budget prompt and frame helpers. Keep those bytes unchanged. The review adapter has no storage, model or scheduler dependency and is opt-in. It changes no default phase.
- **Pin** new imports to full commit objects. For historical reproduction the launcher checks the committed gitlink, checkout root, revision and clean working tree before verification or execution. Branch names in submodule metadata label historical origins. Never use a remote branch update to refresh these checkouts. Preserve any local work separately before restoring an exact snapshot.

Offline checks: `PYTHONPATH=src python -m pytest tests/test_archive_pins.py tests/test_archive_evidence.py tests/test_versioned_pipeline_registry.py`.

Collaboratively maintained by Tomi Toivio + LaclauGPT + Language + Internet.

AI (愛) - Don't Collapse The Wave Function!
