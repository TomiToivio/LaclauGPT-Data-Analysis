## Legacy repository lifecycle — 15 December 2026

Start with [LaclauGPT](https://github.com/TomiToivio/LaclauGPT) for project guidance and issue routing. Port useful Multimodal-Analysis code here in Data Analysis. See the [port inventory and offline EP24 retry example](docs/LEGACY_HARVEST_382.md).

Under [umbrella #391](https://github.com/TomiToivio/LaclauGPT/issues/391), [Multimodal-Analysis](https://github.com/TomiToivio/LaclauGPT-Multimodal-Analysis) and [TikTok-Scraper](https://github.com/TomiToivio/LaclauGPT-TikTok-Scraper) are read-only historical research archives, not active development targets. Route all analysis changes to [Data Analysis](https://github.com/TomiToivio/LaclauGPT-Data-Analysis) and collection changes to [Data Collection](https://github.com/TomiToivio/LaclauGPT-Data-Collection). Harvest only missing useful behavior from pinned historical revisions with attribution, license and tests; never write code or schedule maintenance in the archives. Preserve citations and history. EP24 compatibility remains optional; generic core and privacy gates unchanged. GitHub marks both repositories archived. Keep them out of active task queues, periodic jobs and branch-based dependencies.

Collaboratively maintained by Tomi Toivio + LaclauGPT + Language + Internet.

AI (愛) - Don't Collapse The Wave Function!

# LaclauGPT Data Analysis

[Project website](https://tomitoivio.github.io/LaclauGPT/) · [Research and citation](https://tomitoivio.github.io/LaclauGPT/research/) · [Read-only demo](https://laclaugpt.site/)

**Other repositories** · [LaclauGPT](https://github.com/TomiToivio/LaclauGPT#readme) · [Data Collection](https://github.com/TomiToivio/LaclauGPT-Data-Collection#readme) · [Data Visualization](https://github.com/TomiToivio/LaclauGPT-Data-Visualization#readme)

After technical preprocessing, multimodal social semiotics examines how speech, sound and images work together. Laclau and Mouffe’s discourse theory then guides interpretation of the demands and identities they connect. Researchers check each proposed reading against the evidence. Further strategies are optional experiments.

[Published short-video study](https://hrcak.srce.hr/352155) · [AI contestation draft](https://github.com/TomiToivio/LaclauGPT/blob/main/LaclauGPT_Ideological_Contestation_Over_AI.md) · [HEPP slides, 21 December 2026 (PPTX)](https://github.com/TomiToivio/LaclauGPT/raw/refs/heads/main/docs/assets/HEPP-2026-12-21-LaclauGPT.pptx)

## Analysis stages

All three stages now live in Data-Analysis. Stage 1 supplies textual evidence for downstream analysis and can run video models on separate hardware.

| Analysis stage | Method and location | Implementation guidance |
| --- | --- | --- |
| 1. Multimodality | [multimodality/](multimodality/) | Agents may implement Stage 1 now. |
| 2. Discourse Theory | [Data-Analysis / discourse_theory](discourse_theory/) | Core Laclau and Mouffe methodology. Tomi will write the clean system prompts and code first. Agent implementation waits for that handoff. |
| 3. Analytical Strategies (Optional/Experimental) | [Data-Analysis / analytical_strategies](analytical_strategies/) | Optional and experimental. The same handoff applies to both system prompts and code. |

These numbers describe the research workflow within Data-Analysis. Existing runners have their own internal step numbers.

## Stage 1 methodology: Multimodality

How Stage 1 uses these sources, with the working vocabulary and the rules that keep it scientific: **[docs/MULTIMODALITY_GUIDE.md](docs/MULTIMODALITY_GUIDE.md)** (human-readable) and **[skills/multimodal-social-semiotics/SKILL.md](skills/multimodal-social-semiotics/SKILL.md)** (agent-facing).

- Kress, G. (2010). *Multimodality: A Social Semiotic Approach to Contemporary Communication*. Routledge. Kress explains how people select and combine culturally shaped modes according to their interests and each mode’s possibilities for making meaning. For Stage 1, describe what speech, image, gesture or writing contributes to a particular moment and how those contributions work together.
- Kress, G., & van Leeuwen, T. (2001). *Multimodal Discourse: The Modes and Media of Contemporary Communication*. Arnold. The authors distinguish discourse, design, production and distribution. In a video, the choice to pair a slogan with a face, the recorded delivery and the format in which the video circulates are analytically distinct. Document each where the source provides evidence.
- van Leeuwen, T. (2005). *Introducing Social Semiotics*. Routledge. Semiotic resources acquire meaning through social use. Rhythm, composition, information linking and dialogue help explain cohesion across modes. For example, Stage 1 can record how the timing of a caption connects a spoken phrase to a cut.
- Kress, G., & van Leeuwen, T. (2006). *Reading Images: The Grammar of Visual Design* (2nd ed.). Routledge. The authors analyse how images represent people and actions, position viewers and organise attention. Stage 1 can ground a reading in visible features such as gaze, camera angle, framing and the relative prominence of elements within a shot.

[![tests](https://github.com/TomiToivio/LaclauGPT-Data-Analysis/actions/workflows/tests.yml/badge.svg)](https://github.com/TomiToivio/LaclauGPT-Data-Analysis/actions/workflows/tests.yml)

[![DOI](https://zenodo.org/badge/github/1231051170.svg)](https://doi.org/10.5281/zenodo.24714992)

[![Read the paper](https://img.shields.io/badge/Publication-Read%20the%20paper-blue)](https://hrcak.srce.hr/352155)

## Software citation and archival

LaclauGPT releases are archived in Zenodo.

- Software DOI: https://doi.org/10.5281/zenodo.24714992
- Citation metadata: [CITATION.cff](CITATION.cff)

Transform canonical source records into evidence-linked analytical proposals using textual and multimodal LLM methods and Laclaudian discourse theory. Optional network methods remain separate from the default runner.

<!-- shared-description:start -->
**LaclauGPT** is the research hub of **Discourse Machine** — the Anarcho-Computational/Discourse-Theoretical
Machine (AC/DT) — an open-source pipeline for collecting, analysing and visualising research data.
[Tomi Toivio](https://orcid.org/0000-0002-1335-0478) created it in
[HEPP at the University of Helsinki](https://www.helsinki.fi/en/conferences/emotions-populism-and-polarised-politics-media-and-culture)
for the 2024 European Parliament election study (EP24). It brings social science and social data science
together through multimodality, Laclau and Mouffe's discourse theory, and large language models.

Credit the collective research design separately from software authorship. [Palonen et al.](https://doi.org/10.20901/an.23.06)
describe AC/DT as an interpretive practice. Drawing on Feyerabend, researchers choose and revise methods as the
material and research question demand. In EP24, researchers observed what curated feeds showed during a
common collection period, kept field notes and used computational annotation to revisit the videos. A feed
observation, an LLM annotation and a researcher's interpretation each have a different evidential status.
Preserve those distinctions when documenting how a political claim was inferred from speech, images or sound.
The paper credits researchers from [CO3](https://www.co3socialcontract.eu/), [PLEDGE](https://www.pledgeproject.eu/),
[MORES](https://mores-horizon.eu/about) and [ENDURE](https://www.endure-project.org/project/index.html). See
[Palonen et al., pp. 168–171](https://hrcak.srce.hr/file/508014) and the
[Helka record](https://helka.helsinki.fi/permalink/358UOH_INST/1ict7no/cdi_crossref_primary_10_20901_an_23_06).
<!-- shared-description:end -->

## Research projects

| Project | Status | Focus |
| --- | --- | --- |
| AI26 | Active | Ideological contestation over AI; longitudinal research |
| FI27 | Planned / disabled | Finnish parliamentary election discourse |
| EP24 | Historical | European Parliament elections; multimodal methodological case |

One generic pipeline is the approved direction: projects are versioned configurations and research views, not software forks. Multi-project support is being introduced incrementally; AI26 remains the active runtime. FI27 is not yet activated and restricted EP24 data remain separate. [Multi-project architecture](https://github.com/TomiToivio/LaclauGPT/blob/main/docs/architecture/MULTI_PROJECT_RESEARCH.md).
## The pipeline

| Repository | Responsibility |
| --- | --- |
| [LaclauGPT](https://github.com/TomiToivio/LaclauGPT) | Research hub, theory, manuscript and shared contracts |
| [Data Collection](https://github.com/TomiToivio/LaclauGPT-Data-Collection) | Acquire and normalize source material and provenance |
| [Data Analysis](https://github.com/TomiToivio/LaclauGPT-Data-Analysis) | Evidence-linked LLM-assisted discourse analysis |
| [Data Visualization](https://github.com/TomiToivio/LaclauGPT-Data-Visualization) | Explore, visualize and review analytical results |

New to the code? Start with the **[architecture map](docs/ARCHITECTURE.md)** — where each step lives, which files implement it, and what not to touch.

`Collection → Analysis → Visualization` · Shared [canonical data contract](https://github.com/TomiToivio/LaclauGPT/blob/main/docs/CANONICAL_DATA_CONTRACT.md).

## Research and methodology

- [Architecture map](docs/ARCHITECTURE.md) — where the package, stages, tests, prompts and runtime data live.
- [Four manuscripts](https://github.com/TomiToivio/LaclauGPT/blob/main/MANUSCRIPTS.md) — separate unpublished publications, written and edited only by Tomi Toivio; only the AI26 project plan has a dated deadline.
- [Theory and methodology](https://github.com/TomiToivio/LaclauGPT/blob/main/THEORY.md) — Ernesto Laclau and Chantal Mouffe, supported by computational social science.
- [Roadmap](https://github.com/TomiToivio/LaclauGPT/blob/main/docs/ROADMAP.md).

Software evolves continuously on `main`; historical phase labels are archival, not milestones. Model outputs are provisional evidence-linked interpretations for human review, not autonomous scientific conclusions. Keep research data, credentials and private operational configuration outside public Git.

## Citation

Palonen, M. E. E., Alekseev, A., Toivio, T., Koljonen, J., Carrilho, K., & Agarwal, V. (2026). Studying the 2024 European Elections through Short Videos: An AC/DT Approach. *Anali Hrvatskog politološkog društva*, 23(1). [https://doi.org/10.20901/an.23.06](https://doi.org/10.20901/an.23.06).

See [CITATION.cff](CITATION.cff) for machine-readable citation metadata and software version. The published article is distinct from the current unpublished manuscript.

## Find and run the analysis

### Active analysis pipeline — one main file per step

Start with [`src/laclaugpt_data_analysis/stages/runner.py`](src/laclaugpt_data_analysis/stages/runner.py),
which sequences the steps but contains no research logic. Each substantive stage has one obvious
main file:

<!-- steps-map:begin -->
| Step | What happens to one record | Inputs | Outputs | Main Python file |
| --- | --- | --- | --- | --- |
| 0. relevance gate (optional, **off by default**) | Decide whether the collected item contains meaningful AI discourse before steps 1–6 | the collected record and its trusted provenance | a `relevance` block and a handoff decision | [`relevance_gate.py`](src/laclaugpt_data_analysis/relevance_gate.py); worker wiring in [`distributed_worker.py`](src/laclaugpt_data_analysis/distributed_worker.py) |
| 1. preprocess | Extract the material needed for analysis: text, transcript, OCR, frames, translations | the canonical record: text, transcript, OCR, frames, translations | derived representations added; the original text is kept | [`stages/preprocess.py`](src/laclaugpt_data_analysis/stages/preprocess.py) |
| 2. frame / visual | Describe usable still images or video frames; AI26 media is opt-in and text-only is the default | usable still images or video frames | per-frame descriptions with prompt and model provenance | [`stages/frame.py`](src/laclaugpt_data_analysis/stages/frame.py) and [`stages/ai26_visual.py`](src/laclaugpt_data_analysis/stages/ai26_visual.py) |
| 2b. whole-video evidence (optional, media only) | Read a whole video when the record carries one; text-only records record it as not_applicable | a video reference (media records only) | a temporal proposal, or `not_applicable` | [`stages/video.py`](src/laclaugpt_data_analysis/stages/video.py) |
| 3. summary | Write the descriptive first pass the theory stage will consume | the cleaned text, plus media observations when enabled | the descriptive summary stored on the record | [`stages/summary.py`](src/laclaugpt_data_analysis/stages/summary.py) |
| 4. Laclau | Analyse articulation: demands, nodal points, signifiers, subjects, frontiers | the summary and the source text | a discourse proposal: demands, nodal points, signifiers, subjects, frontiers | [`stages/laclau.py`](src/laclaugpt_data_analysis/stages/laclau.py) |
| 5. postprocess | Validate and write the canonical, evidence-linked analysis record | the summary and the discourse proposal | the canonical `analysis` record; every object is PROVISIONAL | [`stages/postprocess.py`](src/laclaugpt_data_analysis/stages/postprocess.py) |
| 5b. evidence integrity | Check that every quotation the analysis cites exists in the source text, and flag or drop what does not | the quoted spans and the source text | evidence ids; unlocatable quotations are flagged or dropped | [`stages/evidence.py`](src/laclaugpt_data_analysis/stages/evidence.py) |
| 6. discourse graph | Project the result for export, dashboard and optional graph sinks | the canonical `analysis` record | the per-record evidence graph for export and the dashboard | [`stages/graph.py`](src/laclaugpt_data_analysis/stages/graph.py) |
<!-- steps-map:end -->

The worker can screen an item before the runner starts. Without usable source evidence,
[the source check](src/laclaugpt_data_analysis/stages/evidence_gate.py) stops interpretation
before step 3. Step 5 locates quotations while assembling the record. After any
[optional methods](src/laclaugpt_data_analysis/stages/optional.py), the separate [step 5b](src/laclaugpt_data_analysis/evidence_gate.py)
filter can exclude unsupported items before graph construction. Filtering is off by default.

#### Trace one statement offline

After installation, run `python tools/trace_record.py` from the repository root.
[The example](tools/trace_record.py) uses two scripted replies and enables evidence filtering.
The record has no images, so the runner skips frame analysis. Compare the speaker's words
with the descriptive summary and then the proposed political demand.

```text
Source: Residents should vote on AI projects.
Summary: Residents ask for a vote.
Candidate demand: public vote
Evidence: demand:1:evidence:1
Evidence link: EVIDENCE_IN https://example.invalid/vote
```

The evidence identifier connects the demand to a quotation. The graph links that evidence
to the source. A matching quotation still leaves the interpretation open to human review.

To see which methods were requested, read [capabilities](src/laclaugpt_data_analysis/stages/capabilities.py).
For actual attempts and model settings, follow the [audit trail](src/laclaugpt_data_analysis/stages/audit_trail.py)
and [provenance](src/laclaugpt_data_analysis/stages/run_provenance.py).
The [bundle writer](src/laclaugpt_data_analysis/exporters.py) combines complete JSONL,
a [bounded spreadsheet view](src/laclaugpt_data_analysis/exports/research_csv.py) and
[Markdown reports](src/laclaugpt_data_analysis/exports/reports.py).
The [public projection](src/laclaugpt_data_analysis/exports/public_jsonl.py) is a separate export.

AI (愛) - Don't Collapse The Wave Function!

Optional DNA/SNA and other advanced methods are **not** part of the default runner. Read
[`dna_statement_coding.py`](src/laclaugpt_data_analysis/dna_statement_coding.py) and
[`discourse_network/network.py`](src/laclaugpt_data_analysis/discourse_network/network.py) only when
those methods are explicitly enabled.

The files under [`laclaugpt/step_*.py`](laclaugpt/) are Tomi’s human-owned readable scaffold and a
compatibility surface; some still raise `NotImplementedError`. They are not the active runtime. Do not
edit, rename or move them without Tomi’s explicit authorization for that step.

The detailed, stage-by-stage description is
[`docs/DATA_ANALYSIS_PIPELINE.md`](docs/DATA_ANALYSIS_PIPELINE.md). For one record followed through
every stage, with the exact file to open at each point, read
[`docs/ACTIVE_PIPELINE_WALKTHROUGH.md`](docs/ACTIVE_PIPELINE_WALKTHROUGH.md).

See [active pipeline walkthrough](docs/ACTIVE_PIPELINE_WALKTHROUGH.md), [runtime architecture](docs/ANALYSIS_RUNTIME.md) and [coding style](docs/CODING_STYLE.md) for run commands and implementation details.

### Choose a record format

Import readers and writers from [interchange](src/laclaugpt_data_analysis/interchange.py).
For repeated observations of the same URL, choose a format that keeps each observation.

| Format | Entry points | What survives a round trip |
| --- | --- | --- |
| [JSON Lines](src/laclaugpt_data_analysis/record_io/json_lines.py) | `write_jsonl`, `read_jsonl` | Complete records in input order, including repeated URLs |
| [CSV](src/laclaugpt_data_analysis/record_io/csv_files.py) | `write_csv`, `read_csv` | Every row in input order. The reader rejoins long cells from numbered columns such as `content__part2`. |
| [SQLite](src/laclaugpt_data_analysis/record_io/sqlite.py) | `write_sqlite`, `read_sqlite` | The last record written for each URL, sorted by URL on read |
| [MongoDB documents](src/laclaugpt_data_analysis/record_io/mongo.py) | `to_mongo_document`, `from_mongo_document` | Source identity and record fields. The database key `_id` stays local. |

The [research bundle CSV](src/laclaugpt_data_analysis/exports/research_csv.py) is a
spreadsheet view. It marks oversized cells as truncated. Use the paired JSONL for complete values.

For incoming material, start with the adapter for [collection handoffs](src/laclaugpt_data_analysis/record_io/collection.py),
[earlier analysis documents](src/laclaugpt_data_analysis/record_io/phase0.py),
[scraped items](src/laclaugpt_data_analysis/record_io/cyborg_anthropology.py) or
[historical spreadsheet rows](src/laclaugpt_data_analysis/record_io/legacy_rows.py).
The [missing-value rules](src/laclaugpt_data_analysis/record_io/missing_values.py)
explain how blank cells and placeholders are handled.

AI (愛) - Don't Collapse The Wave Function!

## Installation

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
python -m pip install -e '.[dev]'
pytest
```

For the manual Windows debugging profile (`clef:27b-cloud` + `gemma4:31b-cloud`), see
[Localhost on Windows](docs/LOCALHOST_WINDOWS.md). The repository default remains Laskin; the
Localhost profile is opt-in and text-only.

Optional extras:

```bash
pip install -e '.[analysis]'
pip install -e '.[nlp]'
pip install -e '.[topics]'
# Optional legacy research baselines; not part of the default runtime
pip install -e '.[phase1-nlp]'
pip install -e '.[ollama]'
pip install -e '.[remote]'
```

## Privacy and development

This is public code with private runtime data. Tests use synthetic fixtures only. Public examples contain placeholders; operational material belongs under `data/` or external deployment systems.

Normal CI uses fake LLM providers. Real Ollama integration, if tested, must remain opt-in.

Before merging:

```bash
ruff check .
pytest --cov=laclaugpt_data_analysis --cov-report=term-missing
```

See `AGENTS.md`, `PRIVACY.md`, `docs/CODING_STYLE.md`, `docs/DATA_ANALYSIS_PIPELINE.md`, `docs/RUNTIME_DATA.md`, `docs/ANALYSIS_RUNTIME.md`, `docs/PLUGIN_PIPELINE.md`, and `docs/PHASE1_OPEN_SOURCE_LIBRARIES.md` for the repository contract, the code style, the readable pipeline, runtime architecture, and optional library layer.

For detailed previous operational instructions, consult the [README history](https://github.com/TomiToivio/LaclauGPT-Data-Analysis/commits/main/README.md) and [repository documentation](docs/). Current configuration and agent rules take precedence.

<!-- project-background:start -->
## Project background and funding

LaclauGPT grew out of research-software work at the **[Helsinki Hub on Emotions, Populism and Polarisation (HEPPsinki)](https://www.helsinki.fi/en/researchgroups/emotions-populism-and-polarisation), University of Helsinki**, and has been developed in connection with the **CO3**, **PLEDGE**, and **ENDURE** international research projects.

<!-- project-logos:start -->
<p align="center">
  <a href="https://www.co3socialcontract.eu/"><img src="https://raw.githubusercontent.com/TomiToivio/LaclauGPT/main/assets/co3-logo.svg" width="180" alt="CO3 project logo"></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://www.pledgeproject.eu/"><img src="https://www.pledgeproject.eu/wp-content/uploads/2024/04/Pledge-Logo.png" height="88" alt="PLEDGE project logo"></a>
</p>
<p align="center">
  <small>CO3 and PLEDGE: European Union funding</small><br>
  <a href="https://european-union.europa.eu/principles-countries-history/symbols/european-flag_en"><img src="https://www.pledgeproject.eu/wp-content/uploads/2024/04/co-funded-by-european-union.png" height="54" alt="European Union funding acknowledgement for CO3 and PLEDGE"></a>
</p>
<p align="center">
  <a href="https://www.endure-project.org/"><img src="https://www.endure-project.org/_inhaltselemente/logo-kurz.png?width=500" height="54" alt="ENDURE project logo"></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://www.aka.fi/"><img src="https://www.aka.fi/globalassets/aka_fi_vaaka_sininen.svg" height="44" alt="Research Council of Finland (Suomen Akatemia) logo"></a>
</p>
<p align="center"><small>ENDURE: University of Helsinki research funded by the Research Council of Finland</small></p>
<!-- project-logos:end -->

- **[CO3 — Continuous Construction of Resilient Social Contracts Through Societal Transformations](https://www.co3socialcontract.eu/)** studies how more democratic, inclusive and resilient social contracts can be built and renewed.
- **[PLEDGE — Politics of Grievance and Democratic Governance](https://www.pledgeproject.eu/)** studies the emotional dynamics of political grievances and democratic governance.
- **[ENDURE — Inequalities, Community Resilience and New Governance Modalities in a Post-Pandemic World](https://www.endure-project.org/)** examines inequalities, community resilience and governance after COVID-19.

**Funding.** CO3 and PLEDGE have been funded in the **Horizon Europe framework of the European Union (2024–27)**. ENDURE was a **Trans-Atlantic Platform funded consortium**; the work at the **University of Helsinki was funded by the Research Council of Finland (2022–25)**.

The original LaclauGPT pipeline was used in the **2024 European Parliament election** research programme to collect and analyse multimodal TikTok and Instagram material across multiple European countries. The present modular framework generalises that work into reusable Data Collection, Data Analysis and Data Visualization components.

<!-- project-background:end -->

## Branch model: main is the development branch until a stable version (2026-12-11)

- **`main` is the up-to-date development and integration branch.** There is no separate integration branch: reviewed pull requests land on `main`, and `main` is the state every agent reads before starting work. It becomes stable only when Tomi declares a stable version; until then production and reproducible research use a pinned, validated commit or release.
- **Development branches are named after the issue: `issue-<n>`** (for example `issue-892`), cut from current `main` with one reviewed pull request against `main`. Do not open a second branch for an issue that already has one; work that needs its own branch needs its own issue.
- **All agents working an issue collaborate in that same `issue-<n>` branch.** Fetch it before your first commit, continue on it instead of creating a parallel branch, and push early; check the issue comments before starting and before pushing, state which files you are touching, and pull before you push. Two branches for one issue are two half-answers the reviewer has to join by hand.
- **`develop` and `development` are retired.** Their history is preserved; they are not advanced, synchronized, branched from or merged into, and no pull request targets them.
- **`stable` is reserved** for a version Tomi explicitly declares after validation.
- Agents must not commit directly to `main`, merge their own PRs without human review, or force-push shared branches. Run the existing quality gates and relevant integration tests before requesting review.
- Historical `phase-*`, `feature/*` and legacy branches are archival: read them for history, never develop on them. Manuscript ownership and all privacy, provenance and TOMI-LOCKED rules remain unchanged.
