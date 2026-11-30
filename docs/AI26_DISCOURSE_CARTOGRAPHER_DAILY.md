# AI26 Discourse Cartographer: daily report

`laclaugpt-cartographer` builds one daily report from a canonical AI26 JSONL export. It joins the
existing periodic-summary engine and the deterministic trend comparison; it does not introduce a
second summary implementation and it does not call a model.

```bash
laclaugpt-cartographer \
  --input data/ai26-canonical.jsonl \
  --end 2026-11-28T00:00:00+00:00 \
  --scope overall \
  --baseline-days 7 \
  --output data/cartographer-daily.json
```

The report contains:

- `summary`: the existing `PeriodicDiscourseSummary` payload (same id and schema as
  `laclaugpt-summarize-period`), so it can be saved with `PeriodicSummaryRepository`;
- `comparison`: the deterministic verdict and per-label arithmetic from `agent_trends`;
- `analytical_denominator`, `failed_or_incomplete`: the current window's analysed denominator and
  rows excluded because they are not analysed;
- `evidence_refs`: source URLs from the selected records;
- `limitations` and `counted_not_inferred`: the claims the arithmetic cannot support.

## The verdict is part of the report

A share can rise because the corpus shrank. `coverage_confounded` means the report must lead with the
coverage change and may not describe the share change as a shift in the discourse. `sparse` means the
window can support counts but not a trend; `insufficient_history` means no baseline precedes the
window. These are the same verdicts as `agent_trends`; the daily report does not add a second
interpretation.

## Scope and safety

- Only canonical AI26 records; the caller supplies the authorized export.
- Source-time half-open windows: records at or after `--end` never enter the report.
- Duplicate source identities with conflicting content are refused, not silently resolved.
- Analysed records are the denominator; incomplete/failed records are counted separately.
- No model call, no network, no writes unless `--save-summaries` is given.
- The report is a derived context, not primary evidence, and does not establish hegemony or
  articulation. Future reports are never fed into historical analysis.

## Saving

`--save-summaries PATH` writes through `PeriodicSummaryRepository` and `CsvStore`. The summary id is
derived from project, scope and window, so rerunning the same window replaces the row rather than
creating a duplicate.

## Still outside this command

The shared Redis/Hermes transport, live Mongo read, dashboard view and human scientific validation
remain tracked in #602. This command is the deterministic, cron-safe report path; it is not a claim
that the optional agent pool is running.
