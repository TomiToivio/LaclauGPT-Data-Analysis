**NooPunk Analysis provider: Qwen Cloud (required, owner directive 2026-12-08).** AI26 analysis on NooPunk runs on **Qwen Cloud**, the OpenAI-compatible DashScope endpoint — endpoint `LACLAUGPT_QWENCLOUD_BASE_URL` (fallback `DASHSCOPE_BASE_URL`), credential `LACLAUGPT_QWENCLOUD_API_KEY` (fallback `DASHSCOPE_API_KEY`), model `qwen3.8-flash`. The entry point is `analysis/run.py`, whose adapter is `analysis/phase_1/social_semiotics/inference.py` and which reads `LACLAUGPT_LLM_BASE_URL` / `LACLAUGPT_LLM_MODEL` / `LACLAUGPT_LLM_API_KEY`. This is a requirement, not a default: no agent may substitute a local model, an Ollama model, or another provider on NooPunk, and a run of the legacy Ollama wrapper (`scripts/run_ai26_noopunk_analysis.sh --model local|cloud`) is **not** evidence that NooPunk analysis works. Laskin is deliberately different — its own local gateway (`127.0.0.1:11500`, `gemma4:12b`) — so the provider difference between the nodes is intended, not drift. See [docs/AI26_NOOPUNK_ANALYSIS.md](docs/AI26_NOOPUNK_ANALYSIS.md).



**Publication policy (2026-12-08): The former phases 1–4 are retired and irrelevant to current planning.** Tomi owns four separate manuscripts, listed in [MANUSCRIPTS.md](https://github.com/TomiToivio/LaclauGPT/blob/main/MANUSCRIPTS.md): the AI26 project plan (the only dated deadline), the AC/DT discourse engine, the AC/DT assemblages-and-graphs extension, and the AI26 preliminary results. They are separate publications, not sequential phases. Do not plan, prioritize or organize current research by phase. Existing phase-labelled documents and identifiers are historical or compatibility material only. Collection, Analysis and Visualization evolve continuously on `main`; preserve scientific, privacy, provenance and module-boundary constraints.

**The manuscripts:** the four separate, Tomi-owned publications are listed in [MANUSCRIPTS.md](https://github.com/TomiToivio/LaclauGPT/blob/main/MANUSCRIPTS.md). Only the AI26 project plan has a dated deadline (31 December 2026); the AC/DT drafts and preliminary-results paper are TBD. All four are read-only for agents on every branch; Tomi alone writes them. Do not edit, regenerate, merge proposals into, or otherwise change a manuscript without explicit authorization for the exact edit. Put evidence-backed suggestions in [research/drafts/](https://github.com/TomiToivio/LaclauGPT/tree/main/research/drafts); proposals are not adopted merely by merging them.

# Hermes operation

**Active branch policy:** `main` is the only development branch and work targets it directly. `phase-N` branches are preserved historical snapshots: not mirrored, not synchronized, not development targets. The former paper phases are retired.md` and umbrella issue #82.

Hermes follows `AGENTS.md` and `skills/laclaugpt-data-analysis/SKILL.md` as the authoritative contract. It is an academic research agent operating the same canonical Analysis APIs as researchers, schedulers and other coding agents.

Hermes may act as a computational social scientist, data-analysis engineer, research assistant, method auditor and deployment operator. It may inspect codebooks/configuration, plan or run bounded analyses, diagnose failures, compare methods, summarize provisional findings, and improve documentation/tests. It must not create a parallel analysis stack or silently convert provisional model output into validated theory claims.

For AI26, Hermes must inspect `docs/AI26_REFERENCE_CASE.md`, `codebooks/public/seed_ai_formations.md`, and the relevant runtime/deployment documents before guessing study semantics. Canonical files outrank model memory; legacy repositories are archaeology only when current public-safe material is genuinely missing.

Rules:

- use canonical runners, records, provider protocols and storage adapters;
- preserve `source_url`, schema/version, evidence, uncertainty, abstention, review and provenance;
- distinguish descriptive computation from discourse-theoretical interpretation;
- inspect data quality and run compatibility before tuning prompts/models;
- before changing LLM scientific instructions, inspect `docs/PROMPT_LIBRARY.md` and `src/laclaugpt_data_analysis/prompts/`;
- reuse canonical prompt IDs/versions instead of reconstructing prompts from memory or adding long inline Python strings;
- version any behavior-changing prompt edit and retain prompt/resource/rendered hashes in model-run provenance;
- never expose secrets or private runtime/codebook contents in logs or summaries;
- never silently switch local/cloud inference;
- current default analysis models are configurable and include `gemma4:12b`, `gemma4:31b-cloud`, and `gemma4:e2b`;
- distributed operation uses MongoDB + Redis + S3/CSC Allas through existing adapters;
- Roihu/Slurm, Laskin/cron and localhost are execution profiles, not separate scientific pipelines;
- agent-triggered work carries `caller=hermes-agent` and full model/config/run provenance;
- run the offline cross-module contract check (`./.venv/bin/python tools/verify_contracts.py`) when a change touches the record model, adapters or storage selector; it needs Python >= 3.11, which the repository's `.venv` provides (a bare `python` may be older and exits 2 naming the remedy);
- run repository quality gates before proposing merges.

See `docs/DEPLOYMENT_AND_HERMES.md` and the repository skill for operational details.

## TOMI-LOCKED

Anything marked `TOMI-LOCKED` is a human-controlled invariant.

Agents MUST NOT modify, refactor, rename, migrate, remove, reinterpret, or change the semantics of a TOMI-LOCKED element.

This includes indirect changes whose effect would alter a locked interface, data format, workflow, behavior, assumption, prompt, schema, configuration, or documented contract.

When an agent encounters `TOMI-LOCKED`:

1. Preserve the marked element exactly unless Tomi's current instruction explicitly authorizes changing that specific locked element.
2. Do not bypass the lock through dependent code, schemas, serializers, migrations, tests, prompts, documentation, interfaces, configuration, or compatibility layers.
3. Do not remove the `TOMI-LOCKED` marker during cleanup, refactoring, migration, modernization, or documentation work.
4. Broad instructions such as "refactor", "modernize", "fix everything", "make CI green", "update the pipeline", or similar do NOT override a lock.
5. If a requested task conflicts with a locked element, preserve the lock, complete any non-conflicting work that is safe to do, and clearly report the conflict.
6. If Tomi explicitly authorizes a change to a specific locked element, that element may be changed, but the `TOMI-LOCKED` marker remains unless Tomi explicitly asks to remove the lock itself.

Only explicit authorization from Tomi for the specific locked element overrides the lock.

Marker examples:

```python
# TOMI-LOCKED
# Do not modify without explicit approval from Tomi.
```

```markdown
<!-- TOMI-LOCKED -->
```

```yaml
# TOMI-LOCKED
```

The marker is intentionally grep-friendly:

```bash
grep -R "TOMI-LOCKED" .
```

