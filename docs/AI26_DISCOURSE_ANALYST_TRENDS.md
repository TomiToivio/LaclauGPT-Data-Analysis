# AI26 Discourse Cartographer: deterministic trends (#602)

> **Role name (maintainer update, 2026-11-30).** This role is the **Discourse Cartographer**. Its
> machine identifier stays `discourse-analyst` — it appears in queue names, stored requests and the
> installed skill directory — so `AGENT_ROLES` and every operation id are unchanged. `role_label()`
> in `agents/contract.py` is the single place that turns the identifier into the display name.

The analyst role may interpret; it may not invent magnitudes. This is the deterministic half: it reads
the stored periodic summaries and produces the numbers a daily report is allowed to cite, together with
the reasons those numbers may not mean what they appear to mean.

## What it answers

```bash
python -m laclaugpt_data_analysis.agent_trends_cli trends --window-days 1 --baseline-days 7
python -m laclaugpt_data_analysis.agent_trends_cli trends --label-field formations --json
python -m laclaugpt_data_analysis.agent_trends_cli report-status --json
```

Reads `PeriodicSummaryRepository` rows (scope `overall` by default, `--scope-key` to choose another),
never re-runs an analysis and never calls a model.

## The verdict is the point

Every comparison carries a verdict, and the verdict constrains what a report may say:

| verdict | when | what may be written |
| --- | --- | --- |
| `comparable` | volume and source mix are stable | share changes may be described as movement |
| `coverage_confounded` | collection volume moved > 25 %/day, or the largest source's share moved > 15 points | the coverage change must lead; the share change is not evidence of ideological movement |
| `sparse` | fewer than 20 records in either window | counts may be reported, trends may not |
| `insufficient_history` | no baseline precedes the window | say so; do not compare the window with itself |

Per label: `rising` / `declining` / `stable` / `insufficient_support` (fewer than 5 observations in both
windows gets no verdict at all, rather than a share computed on noise).

## Rules implemented, not just documented

- **Like-for-like or a warning.** A baseline shorter than the current window is reported as a defect; a
  1-day window against a 7-day rolling baseline is the intended design, and per-day rates (not raw
  counts) carry the coverage comparison.
- **No future leakage.** Windows are selected by their timestamps: nothing after the current window's
  end can enter the comparison, whatever order the documents arrive in. There is a test for this.
- **No recounting.** Merging consecutive summaries into a baseline **sums disjoint counts**, exactly as
  stored; it never re-derives them from records.
- **Late arrivals are a revision.** A window with late arrivals says so, so a report does not present a
  moving figure as final.
- **The arithmetic cannot claim theory.** Every payload carries `counted_not_inferred`: counts and
  shares are deterministic, and none of them establishes hegemony, articulation or formation membership.

## Measured against the live store, 2026-11-30

```
scope overall · current window 2026-11-30 (1 day) · baseline 7 days
current  24 records (24.0/day)
baseline 264 records (37.7/day)
coverage change −36.4 %
verdict  coverage_confounded
labels   AI: 2.6 % → 12.5 % (rising, +9.8 points)
         AI Act, AI Boom, AI agent, AI agents: insufficient_support
```

That output is the tool working correctly: the apparent rise of "AI" arrives with a one-third drop in
daily volume, so the verdict refuses to call it a discourse shift. A report built from it must lead with
the collection change — which is exactly the confusion the issue asks to prevent.

The stored summaries span 2026-09-21 … 2026-11-30 in the `overall` scope (64 windows), alongside
per-signifier, per-topic, per-arena and per-author scopes, which `--scope-key` addresses directly.

## What is not here

- **The narrative synthesis.** `synthesize_narrative` and `build_periodic_summary` already exist and are
  reused rather than duplicated; this module feeds them and checks them, it does not replace them.
- **The shared transport, dispatcher and capability registry** (issue #602's other half; shared with
  Collection #519 and Visualization #384). Not built here.
- **The dashboard view.** The payload is JSON with the window in UTC and EET, ready for a tab.
- **Scientific validation of the role's judgements** on a human-reviewed sample — infrastructure tests
  cannot establish it and the agent should not claim it.
