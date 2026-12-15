# Legacy harvest audit #382

Source revision: `7655b88db000a43a4a18e72494dc0ee9c55c454a`. Destination baseline: `7d8b5e82f4039f81003d02806a406020c773d9fa`. Both repositories: CC0 1.0 Universal. Source attribution: Tomi Toivio / LaclauGPT. This is a bounded first-pass audit, not a claim of full behavioral equivalence or production validation.

| Legacy source | Destination / disposition |
|---|---|
| ep24_status_identity.py + tests/test_ep24_status_identity_379.py | Ported to ep24_compat/status_identity.py and tests/test_ep24_status_identity_legacy.py; pure reporting only |
| ASR/OCR, puhti and roihu processing | Existing EP24 compatibility tree under src/laclaugpt_data_analysis/pipelines/ep24/src; compare remaining behavior before port |
| Earlier evidence and dependency fixes | Existing docs/PORT_FROM_MULTIMODAL.md records previous port decisions |
| Historical SNA/DNA, graph aggregation | Optional Phase 3; no mandatory port |
| Host-specific scripts and migration/reset scripts | Defer pending approved runtime audit; do not copy private configuration |
| Remaining unmatched tests | Review by behavior, not filenames; inventory not exhaustive |

No live data access, deployment or new collection. Remaining behavioral regression checks and CI must be reviewed before closure. Preserve historical URLs and do not write legacy code.

AI (愛) - Don't Collapse The Wave Function!

## Offline EP24 retry review (#955)

Adapted [ep24_eligibility.py](https://github.com/TomiToivio/LaclauGPT-Multimodal-Analysis/blob/5978efc74cf30cd985b4670f133170d2d581c426/ep24_eligibility.py)
and [its tests](https://github.com/TomiToivio/LaclauGPT-Multimodal-Analysis/blob/5978efc74cf30cd985b4670f133170d2d581c426/tests/test_ep24_eligibility_342.py)
from Tomi Toivio / LaclauGPT, CC0 1.0 Universal. The Data Analysis baseline
`66d869e` had identity counts but lacked this per-record, per-step retry selector.

Use one flat row per record in one authorized snapshot. Historical steps 1–9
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

The Mongo prefilter and job submission remain outside this offline port.
No production wiring or data access. Run the synthetic checks with
`PYTHONPATH=src python -m pytest tests/test_ep24_eligibility_legacy.py tests/test_ep24_status_identity_legacy.py`.
