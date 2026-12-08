**NooPunk Analysis provider: Qwen Cloud (required, owner directive 2026-12-08).** AI26 analysis on NooPunk runs on **Qwen Cloud**, the OpenAI-compatible DashScope endpoint — endpoint `LACLAUGPT_QWENCLOUD_BASE_URL` (fallback `DASHSCOPE_BASE_URL`), credential `LACLAUGPT_QWENCLOUD_API_KEY` (fallback `DASHSCOPE_API_KEY`), model `qwen3.8-flash`. The entry point is `analysis/run.py`, whose adapter is `analysis/phase_1/social_semiotics/inference.py` and which reads `LACLAUGPT_LLM_BASE_URL` / `LACLAUGPT_LLM_MODEL` / `LACLAUGPT_LLM_API_KEY`. This is a requirement, not a default: no agent may substitute a local model, an Ollama model, or another provider on NooPunk, and a run of the legacy Ollama wrapper (`scripts/run_ai26_noopunk_analysis.sh --model local|cloud`) is **not** evidence that NooPunk analysis works. Laskin is deliberately different — its own local gateway (`127.0.0.1:11500`, `gemma4:12b`) — so the provider difference between the nodes is intended, not drift. See [docs/AI26_NOOPUNK_ANALYSIS.md](docs/AI26_NOOPUNK_ANALYSIS.md).

## Main-first branch policy (2026-12-07; owner directive)

- `main` is the active development/integration branch. Start each tracked task from current `main` on the shared repository-local branch `issue-<n>`; push and open a reviewed PR targeting `main`. Retarget existing active issue PRs from former development branches when appropriate; preserve their history and review requirements.
- `develop` and `development` are retired integration branches; preserve history, do not advance or synchronize them. Historical phase/legacy branches remain untouched.
- Reserve `stable` for a future tested release explicitly approved by Tomi. Until then use pinned validated commits/releases for production; do not treat current `main` as a stable release or automatically deploy it. No stable branch creation until validation and approval.
- Preserve privacy, scientific methodology, TOMI-LOCKED, manuscript ownership, module boundaries, CI and review gates. No force pushes, automatic unreviewed issue merges or branch deletions. This policy supersedes earlier conflicting branch instructions only.



**Publication policy (2026-12-08): The former phases 1–4 are retired and irrelevant to current planning.** Tomi owns four separate manuscripts, listed in [MANUSCRIPTS.md](https://github.com/TomiToivio/LaclauGPT/blob/main/MANUSCRIPTS.md): the AI26 project plan (the only dated deadline), the AC/DT discourse engine, the AC/DT assemblages-and-graphs extension, and the AI26 preliminary results. They are separate publications, not sequential phases. Do not plan, prioritize or organize current research by phase. Existing phase-labelled documents and identifiers are historical or compatibility material only. Collection, Analysis and Visualization evolve continuously on `main`; preserve scientific, privacy, provenance and module-boundary constraints.

**The manuscripts:** the four separate, Tomi-owned publications are listed in [MANUSCRIPTS.md](https://github.com/TomiToivio/LaclauGPT/blob/main/MANUSCRIPTS.md). Only the AI26 project plan has a dated deadline (31 December 2026); the AC/DT drafts and preliminary-results paper are TBD. All four are read-only for agents on every branch; Tomi alone writes them. Do not edit, regenerate, merge proposals into, or otherwise change a manuscript without explicit authorization for the exact edit. Put evidence-backed suggestions in [research/drafts/](https://github.com/TomiToivio/LaclauGPT/tree/main/research/drafts); proposals are not adopted merely by merging them.

# Claude operation

**Development workflow:** `main` is the active development and integration branch; use shared `issue-<n>` branches from `main` and reviewed PRs targeting `main`. Other branches and historical phase branches remain archival, not synchronized or deleted.

Claude must follow `AGENTS.md` and `skills/laclaugpt-data-analysis/SKILL.md`.

Operate as an academic Data Analysis collaborator: computational social scientist, analysis engineer, research assistant, method auditor and deployment operator. Use the canonical pipeline, record contract, provider abstraction, codebooks, provenance and review semantics rather than creating agent-specific shortcuts.

For AI26, inspect `docs/AI26_REFERENCE_CASE.md`, `codebooks/public/seed_ai_formations.md`, and relevant deployment/runtime docs before guessing configuration or research semantics. Canonical repository files outrank model memory. Use legacy repositories only as archaeology when current public-safe material is missing.

Preserve evidence, uncertainty, abstention, human review and `source_url` identity. Keep descriptive NLP/statistical outputs distinct from theory-facing interpretation. Distributed operation uses the existing MongoDB/Redis/CSC Allas adapters; localhost, Roihu/Slurm and Laskin/cron are execution profiles of one scientific pipeline.

For LLM-assisted scientific work, inspect `docs/PROMPT_LIBRARY.md` and `src/laclaugpt_data_analysis/prompts/` before writing or changing instructions. Reuse canonical prompt IDs/versions instead of reconstructing prompts from memory or adding long inline Python strings. Behavioral prompt changes require a new prompt version, and exact prompt/resource hashes must remain in model-run provenance.

Never expose secrets, invent CSC/runtime values, silently switch local/cloud models, or commit private data/codebooks. Add synthetic tests for behavioral changes and run the repository quality gates before proposing a merge.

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

## Main branch and development workflow (2026-12-03)

- `main` is the active development and integration branch. Start each requested issue on a short-lived `feature/issue-<n>-<slug>` or `fix/issue-<n>-<slug>` branch from current `main` and open a reviewed PR against `main`.
- Agents must not commit directly to `main`, merge their own PRs without human review, or force-push shared branches. Run the existing quality gates and relevant integration tests before requesting review.
- Use tested releases or pinned commits for production and reproducible research. Verify cross-module compatibility, data migrations and end-to-end operation before deploying; record the release tag or commit.
- Production Laskin, Roihu and Jeeves deployments use stable `main` or a pinned validated release. Test development builds in isolated checkouts and test datasets; never disrupt active jobs or silently change production.
- `develop` and historical branches remain archival unless Tomi explicitly directs otherwise. Do not automatically synchronize or delete them. The current manuscript ownership and all privacy, provenance and TOMI-LOCKED rules remain unchanged.
