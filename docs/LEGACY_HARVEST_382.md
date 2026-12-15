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
