# Offline EP24 current vs legacy comparison (#399)

This tool compares **metadata only** for two completed, independently executed runs. It does not execute EP24, access remote services, or establish scientific equivalence.

Each input JSON manifest must contain `pipeline_id` (`ep24` or `ep24-legacy`), a unique `run_id`, `input_ids` (list of stable scientific record identifiers), and `stage_statuses` (mapping of stage to status). Optional `upstream_sha`, `model`, `config_sha256`, and `codebook_sha256` are copied to the report.

```bash
python scripts/compare_ep24_manifests.py \
  --current /private/ep24-current-run.json \
  --legacy /private/ep24-legacy-run.json \
  --output /private/ep24-comparison.json
python -m pytest -q tests/test_compare_ep24_manifests.py
```

The command rejects a wrong pipeline id, duplicate input identifiers, differing frozen input sets, malformed stage status maps, or shared run identity. These checks **cannot prove** that MongoDB collections, Redis tasks, or Allas keys are isolated. Before enabling either pipeline on shared infrastructure, confirm the actual effective namespaces and durable index policy. Never run historical scripts against production output targets.

## Remaining acceptance work

- Execute the two genuine upstream EP24 implementations with their respective dependencies on one authorized frozen sample.
- Prove independent Redis, MongoDB, and Allas namespaces and idempotent retries from live results.
- Compare per-record output schemas and scientific contents beyond stage status; characterize model and prompt differences.
- Execute AI26 on Roihu alongside Laskin under an authorized CSC account and collect observed resource and correctness evidence for #390.

Until those checks succeed, **#399 and #390 must remain open**.

## Matched coverage for umbrella #390 and #342

Run only in authorized private storage. Prepare independent, single-cohort CSV views from
the same frozen inputs. Verify the input digest against each run manifest first. Preserve
all attempts. Map the stable ID into the same column on both sides, with no row numbers
or inferred IDs. Include country (Finland, Poland or Portugal) and input_snapshot on every
row. Keep separate receipts by country, platform, sample split and version. Record the
input digest, run revisions, mapping and reviewer in the private ledger.

```bash
PYTHONPATH=src python -m laclaugpt_data_analysis.ep24_quality match \
  --country portugal --snapshot "$INPUT_DIGEST" --id-field video_id \
  --old "$ORIGINAL_VIEW" --new "$REPLAY_VIEW"
```

The command checks the supplied snapshot labels. It cannot authenticate their provenance.
Unlike the legacy compare command, match excludes repeated IDs on either side and counts
missing IDs separately. Duplicate rows count attempts beyond the first. With a status
column, check how many locked IDs also have ok or cached attempts before considering
retries. Verify usable output independently. No retry is scheduled.

For each shared column, the five counts sum to matched unique pairs. Lost and gained
refer to nonempty cells. Missing columns are reported separately. Use the existing
legacy field names or normalize phase1, phase2, error and abstentions_json into
comparable columns. Encode absent data as blank. JSON strings are compared literally.
Exit 2 indicates invalid inputs, no matches or no comparable fields. Keep aggregates
private pending disclosure review. Review changes against sources before drawing
conclusions about fidelity or promoting any knowledge base change.

AI (愛) - Don't Collapse The Wave Function!
