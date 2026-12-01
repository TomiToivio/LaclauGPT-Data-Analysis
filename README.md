# LaclauGPT Data Analysis

**Publication policy (2026-11-30): The former phases 1–4 are retired and irrelevant to current planning.** Tomi will write a new manuscript soon, potentially combining theory, methodology and preliminary results formerly assigned to phases 1–3. Do not plan, prioritize or organize current research by phase. Existing phase-labelled documents and identifiers are historical or compatibility material only. Collection, Analysis and Visualization evolve continuously on `main`; preserve scientific, privacy, provenance and module-boundary constraints.

**Tomi-owned manuscript:** [PAPER_DRAFT.md](https://github.com/TomiToivio/LaclauGPT/blob/main/PAPER_DRAFT.md) is read-only for agents on every branch. Tomi alone rewrites it. Do not edit, regenerate, merge proposals into, or otherwise change the manuscript without explicit authorization for the exact edit. Put evidence-backed suggestions in [research/drafts/](https://github.com/TomiToivio/LaclauGPT/tree/main/research/drafts); proposals are not adopted merely by merging them.


## Find and run the analysis

### Active analysis pipeline — one main file per step

Start with [`src/laclaugpt_data_analysis/stages/runner.py`](src/laclaugpt_data_analysis/stages/runner.py),
which sequences the steps but contains no research logic. Each substantive stage has one obvious
main file:

<!-- steps-map:begin -->
| Step | What happens to one record | Main Python file |
| --- | --- | --- |
| 0. relevance gate (optional, **off by default**) | Decide whether the collected item contains meaningful AI discourse before steps 1–6 | [`relevance_gate.py`](src/laclaugpt_data_analysis/relevance_gate.py); worker wiring in [`distributed_worker.py`](src/laclaugpt_data_analysis/distributed_worker.py) |
| 1. preprocess | Extract the material needed for analysis: text, transcript, OCR, frames, translations | [`stages/preprocess.py`](src/laclaugpt_data_analysis/stages/preprocess.py) |
| 2. frame / visual | Describe usable still images or video frames; AI26 media is opt-in and text-only is the default | [`stages/frame.py`](src/laclaugpt_data_analysis/stages/frame.py) and [`stages/ai26_visual.py`](src/laclaugpt_data_analysis/stages/ai26_visual.py) |
| 2b. whole-video evidence (optional, media only) | Read a whole video when the record carries one; text-only records record it as not_applicable | [`stages/video.py`](src/laclaugpt_data_analysis/stages/video.py) |
| 3. summary | Write the descriptive first pass the theory stage will consume | [`stages/summary.py`](src/laclaugpt_data_analysis/stages/summary.py) |
| 4. Laclau | Analyse articulation: demands, nodal points, signifiers, subjects, frontiers | [`stages/laclau.py`](src/laclaugpt_data_analysis/stages/laclau.py) |
| 5. postprocess | Validate and write the canonical, evidence-linked analysis record | [`stages/postprocess.py`](src/laclaugpt_data_analysis/stages/postprocess.py) |
| 5b. evidence integrity | Check that every quotation the analysis cites exists in the source text, and flag or drop what does not | [`stages/evidence.py`](src/laclaugpt_data_analysis/stages/evidence.py) |
| 6. discourse graph | Project the result for export, dashboard and optional graph sinks | [`stages/graph.py`](src/laclaugpt_data_analysis/stages/graph.py) |
<!-- steps-map:end -->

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

### Repository directory guide

| Path | Responsibility |
| --- | --- |
| `src/laclaugpt_data_analysis/stages/` | Active analysis pipeline: one main file per stage, plus runner and evidence checks |
| `src/laclaugpt_data_analysis/` | Shared contracts, LLM providers, codebooks, storage, MongoDB/Redis integrations and operational helpers |
| `laclaugpt/` | Human-owned seven-step scaffold, prompt/IO support and legacy readability references |
| `scripts/` | Operator scripts and cron/batch entry points |
| `deployment/` | Deployment templates and service definitions |
| `tests/` | Unit, integration and regression tests; synthetic fixtures live here |
| `docs/` | Researcher guides, contracts, operations and architecture documentation |
| `codebooks/`, `contexts/`, `config/`, `schemas/` | Study inputs and machine-readable contracts |

### Run it

From the repository root, use Python 3.11 or later in a virtual environment:

```bash
python -m pip install -e '.[dev]'
laclaugpt-analysis --help
python -m pytest
python -m ruff check src tests
```


[Reading an AI26 record as social-science evidence](docs/AI26_PHASE1_METHOD.md) maps the earlier methodological design to the code and follows one quoted claim through human review.

> [!IMPORTANT]
> **Continuous software development.** This repository's `main` branch maintains the current AI26 implementation. AI26 is the default and only project developed here. EP24, Hungary26 and Brazil26 are moving to separate project repositories. Historical compatibility code may remain, but it is dormant and must not drive new architecture or defaults. Human-readable/project-publication versions belong in the legacy EP24 or other project-specific repositories; this repository currently prioritizes machine-readable canonical data, reproducibility and live AI26 operations over human-readable reports or legacy dashboards.

> [!IMPORTANT]
> **Development branch:** `main`. Historical `phase-N` branches are archival/compatibility references, not development stages or synchronization targets.


[![tests](https://github.com/TomiToivio/LaclauGPT-Data-Analysis/actions/workflows/tests.yml/badge.svg)](https://github.com/TomiToivio/LaclauGPT-Data-Analysis/actions/workflows/tests.yml)

> **Part of the [LaclauGPT](https://github.com/TomiToivio/LaclauGPT) project.** The main LaclauGPT repository is the **meta-repository** and project front door: it contains the scientific paper, theory, shared architecture, canonical data contract and complete-system documentation. This repository is only the **Data Analysis** implementation stage.
>
> **Project map:** [LaclauGPT / paper + meta-repo](https://github.com/TomiToivio/LaclauGPT) → [Data Collection](https://github.com/TomiToivio/LaclauGPT-Data-Collection) → **Data Analysis (you are here)** → [Data Visualization](https://github.com/TomiToivio/LaclauGPT-Data-Visualization)

**Researcher-facing method guide:** [Follow source evidence through provisional discourse codes and human review](docs/methods/phase1_researcher_guide.md). It maps the six operations in the [Tomi-owned draft](https://github.com/TomiToivio/LaclauGPT/blob/main/PAPER_DRAFT.md) to code, includes a synthetic attribution example, and distinguishes implementation from proposed validation.

**New to the codebase?** Start with the [repository navigation guide](docs/REPOSITORY_GUIDE.md) and the [architecture map](docs/ARCHITECTURE.md).

**Researcher?** Start with **[docs/methods/RESEARCH_METHOD_GUIDE.md](docs/methods/RESEARCH_METHOD_GUIDE.md)**.
It follows one record from retained source, through the model's provisional interpretation, to the human
review decision: it maps each stage of the earlier six-stage methodological workflow to the code that
implements it, states what a quotation match does and does not prove, and records where the implementation
is narrower than the paper's design.

**LaclauGPT** is an open social-science research framework for **LLM-assisted computational discourse analysis** of large textual and multimodal corpora. It combines computational methods with interpretive political research while keeping model outputs traceable to source evidence, uncertainty, provenance and human review.

The current flagship research programme is **[LaclauGPT: Ideological contestation over AI](https://github.com/TomiToivio/LaclauGPT/blob/main/PAPER_DRAFT.md)**. The canonical theoretical and methodological contract is **[THEORY.md](https://github.com/TomiToivio/LaclauGPT/blob/main/THEORY.md)**.

The framework is developed around Ernesto Laclau and Chantal Mouffe's discourse theory and Emilia Palonen's work on populism, polarisation and hegemonic dynamics. The underlying architecture may be reusable, but this repository is currently focused on **operational AI26 work**. Other studies belong in separate repositories.

> [!WARNING]
> **Human-in-the-loop academic research only.** LaclauGPT's machine-generated summaries, classifications, discourse-theoretical codes, populism analyses, signifier roles, ideological formations, affects and other interpretations are **preliminary analyses to be verified by a human researcher**. They must not be treated as final findings, ground truth or autonomous scholarly judgement. Human verification of source evidence and interpretation is required before results are reported, published or cited as research conclusions. LaclauGPT is designed for academic research, not autonomous operational, administrative, intelligence, moderation, profiling or policy decisions about people or groups.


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

## Research philosophy: human-in-the-loop as an assemblage

LaclauGPT uses a deliberately assemblage-based working philosophy of AI:

> **AI = HUMAN + LLM + LANGUAGE + INTERNET**

This is a methodological and philosophical framing, not a settled empirical claim about machine consciousness.

- **HUMAN — interpretation and accountable agency.** Researchers choose questions, define concepts and codebooks, evaluate evidence, resolve ambiguity, reject model output and remain responsible for conclusions.
- **LLM — learned model plus agentic machinery.** Models may contribute structured proposals, retrieval, comparison, tool use and iterative analysis, but their outputs remain fallible and provisional.
- **LANGUAGE — communication protocol and cognitive medium.** Language couples the researcher, model, sources and analytical concepts, and helps constitute the distinctions and relations through which interpretation proceeds.
- **INTERNET — infrastructure and epistemic environment.** Networks, software, model repositories, databases, APIs and research corpora form part of the practical research system. Retrieved information remains evidence to evaluate, not automatically trusted truth.

Human-in-the-loop therefore means more than a final manual approval button. The human researcher is constitutive of the research assemblage throughout the process.

## Theoretical and methodological orientation

LaclauGPT treats political meaning as **relational, contested and only partially fixed**. The goal is not merely to detect topics, sentiment or frequently occurring words, but to investigate how meanings, identities, demands, signifiers and political frontiers are articulated in relation to one another.

The framework can propose evidence for concepts such as articulations, nodal points, floating and empty signifiers, equivalential and differential relations, collective subjects, antagonistic frontiers, affective investment, ideological formations, myths, imaginaries and hegemonic dynamics. These are **theoretical roles supported by evidence**, not labels inferred mechanically from keywords or frequency.

Key methodological cautions include:

- frequency is not hegemony;
- semantic similarity is not equivalence;
- negative sentiment is not antagonism;
- polysemy or vagueness is not empty signification;
- mentioning "the people" is not automatically populism;
- document-level evidence does not by itself establish a corpus-level ideological formation.

The model may propose interpretations, but researchers must be able to inspect the source passage, reject or revise a coding, compare alternative readings, mark uncertainty and validate corpus-level claims. **Abstention and empty outputs are legitimate results when evidence is insufficient.**

See the **[scientific paper](https://github.com/TomiToivio/LaclauGPT/blob/main/PAPER_DRAFT.md)** and **[theory contract](https://github.com/TomiToivio/LaclauGPT/blob/main/THEORY.md)** for the full conceptual framework.

## This repository

**LaclauGPT Data Analysis** is the canonical reusable analysis engine of the modular LaclauGPT research framework. It turns canonical source records produced by **[LaclauGPT Data Collection](https://github.com/TomiToivio/LaclauGPT-Data-Collection)** into evidence-linked, structured and human-reviewable analytical proposals, which can then be explored in **[LaclauGPT Data Visualization](https://github.com/TomiToivio/LaclauGPT-Data-Visualization)**. The scientific paper, theory and project-wide contracts live in the **[LaclauGPT meta-repository](https://github.com/TomiToivio/LaclauGPT)**.

It contains storage-neutral analytical contracts, NLP/embedding/topic/classification/multimodal/statistical backends, a provider-neutral LLM runtime, codebook/context-memory machinery and canonical-record orchestration.

The package works locally with CSV + SQLite + local files and can scale to MongoDB + Redis + S3-compatible object storage.

## Current default analysis pipeline

The current pipeline follows the legacy LaclauGPT multimodal stage order while using the current canonical schemas, evidence rules and AI26 methodology:

```text
preprocessing
  -> frame analysis (automatically, when usable visual media exists)
  -> summary analysis
  -> Laclaudian discourse analysis
  -> postprocessing
```

The current pipeline routes modalities **record-by-record by capability**. When usable materialized images or video frames are present, the visual/multimodal stage runs automatically; when no usable media is available, the record proceeds through the text/caption + metadata path without dummy media fields. Mixed datasets can therefore contain text-only and multimodal records in the same project. Project settings may still constrain unsupported or expensive processing explicitly, but media presence is the ordinary activation signal. Model outputs remain provisional, evidence-linked pre-analysis for human review.

**Where does anything live?** Start with **[docs/REPOSITORY_MAP.md](docs/REPOSITORY_MAP.md)** — one page with the directory tree, every installed entry point, the common commands and the five documents to read first.

For the readable execution order, start with **[docs/DATA_ANALYSIS_PIPELINE.md](docs/DATA_ANALYSIS_PIPELINE.md)** and `src/laclaugpt_data_analysis/stages/runner.py`. For the repository-wide implementation style, including the human-owned numbered AI26 steps and the rule that research logic stays visible, see **[CODING_STYLE.md](CODING_STYLE.md)**. The five scientific stages are deliberately exposed as separate files: preprocess, frame/multimodal analysis, descriptive summary, Laclau analysis, and postprocess.

DNA, SNA, Critical AI Studies and other advanced methods are experimental and optional. They are disabled by default and never enter the canonical runner silently.

The postprocessing stage runs after Laclaudian analysis and normalizes the richer summary/discourse outputs into validated canonical fields for export, validation, comparison and visualization. It does not replace the summary or discourse analysis.

## Plugin-first analysis runtime

The core runtime follows one stable shape:

```text
CanonicalRecord
  -> PREPROCESS (generic representation normalization)
  -> [PLUGIN -> PLUGIN -> ... -> PLUGIN]
  -> POSTPROCESS (generic validation / projection / export)
```

Preprocess and postprocess remain generic and stable. The middle stage may contain zero, one or many analytical methods. Laclau/Mouffe analysis is therefore one plugin rather than a mandatory shape for every workflow.

`src/laclaugpt_data_analysis/plugin_pipeline.py` provides the versioned plugin contract, capability/dependency checks, registry and Python entry-point discovery, record- and corpus-level scopes, namespaced results, failure isolation and stable postprocessing. Plugin output lives under `analysis.plugin_results[plugin_name]`, with failures under `analysis.plugin_failures[plugin_name]`, while raw capture, intermediate data, evidence and provenance remain intact.

External plugin packages can use the entry-point group `laclaugpt.analysis_plugins`. Existing first-party methods such as Luhmann, DNA/SNA, Bourdieu/GDA, topic modelling and framing can migrate through thin adapters without rewriting the three-module deployment architecture.

See **[docs/PLUGIN_PIPELINE.md](docs/PLUGIN_PIPELINE.md)** for the plugin contract, examples, migration guidance and the distinction between generic preprocessing and analytical framing.

## Analysis runtime details

The reusable monolith analysis behavior is re-homed behind clean boundaries:

```text
CanonicalRecord
  -> codebook / stable-ID memory retrieval
  -> LLMProvider (Ollama is one optional adapter)
  -> validated structured proposal
  -> canonical analysis fields + uncertainty + provenance
  -> provisional human-reviewable output
```

`src/laclaugpt_data_analysis/llm/` owns provider contracts, Ollama and model routing. `memory/` owns stable-ID persistent memory and retrieval. `codebooks.py` owns machine-readable codebook validation/seeding. Existing canonical pipeline code remains available and can be wrapped as a plugin through `LegacyLaclauPlugin`.

Ollama is optional:

```bash
pip install -e '.[ollama]'
```

Importing the base package never contacts Ollama or downloads a model. Cloud inference must be explicitly allowed and is never a silent fallback. See `docs/ANALYSIS_RUNTIME.md` for the architecture and migration map.

## Runtime data boundary

All runtime and study-specific material lives below `./data/`, which is entirely excluded from Git. See `docs/RUNTIME_DATA.md`.

Typical directories include `data/logs/`, `data/database/`, `data/config/`, `data/files/`, `data/csv/`, `data/jsonl/`, `data/codebooks/`, `data/sources/`, `data/downloads/`, `data/media/`, `data/models/ollama/`, `data/models/whisper/`, `data/cache/`, `data/tmp/`, `data/exports/`, `data/artifacts/`, `data/runs/`, `data/transcripts/`, and `data/frames/`.

The application should not create parallel top-level runtime roots such as `var/`, `logs/`, `outputs/`, or model-cache directories.

## Local-first configuration

Default paths:

- data root: `./data`
- SQLite: `sqlite:///./data/database/analysis.sqlite3`
- artifacts: `./data/artifacts`
- cache: in-memory

Example:

```bash
export LACLAUGPT_DATA_BACKEND=sqlite
export LACLAUGPT_DATABASE_URL=sqlite:///./data/database/analysis.sqlite3
```

If Collection runs as a sibling repository on the same machine:

```bash
export LACLAUGPT_COLLECTION_DATA_DIR=../LaclauGPT-Data-Collection/data
```

Analysis can then consume canonical Collection material directly without copying private data into either Git repository.

## Distributed/server configuration

For a server or multi-worker deployment, enable adapters independently:

```bash
export LACLAUGPT_PROFILE=server
export LACLAUGPT_DATA_BACKEND=mongodb
export LACLAUGPT_MONGO_URL='mongodb://HOST:27017'
export LACLAUGPT_MONGO_DATABASE=laclaugpt
export LACLAUGPT_CACHE_BACKEND=redis
export LACLAUGPT_REDIS_URL='redis://HOST:6379/0'
export LACLAUGPT_OBJECT_BACKEND=s3
export LACLAUGPT_S3_ENDPOINT_URL='https://OBJECT-STORAGE-ENDPOINT'
export LACLAUGPT_S3_BUCKET='BUCKET-NAME'
export LACLAUGPT_S3_REGION='REGION'
```

MongoDB carries canonical records, Redis carries coordination/cache/state where useful, and S3-compatible storage such as CSC Allas carries files and large artifacts. CSV/JSONL export/import remains the manual fallback.

## Codebooks and memory

Public conceptual codebooks and synthetic examples may be committed under `codebooks/public/` and `codebooks/examples/`. Private study-specific codebooks, entity/target lists and researcher annotations belong under ignored `data/codebooks/` or external/private storage.

Persistent memory uses stable IDs and review/provenance metadata. SQLite is the zero-infrastructure default. Retrieval returns candidates and may abstain. Retrieved memory/codebook material is context, not source evidence.

## Architecture

Importable implementation lives under `src/laclaugpt_data_analysis/`. Heavy libraries remain optional and lazy. Descriptive computation is kept separate from discourse-theoretical interpretation, and interpretive claims retain evidence, provenance and human review.

The “WordPress for social data science” idea is a plugin/modularity metaphor only. Collection, Analysis and Visualization stay independently deployable because their browser, GPU/batch and UI requirements differ. The plugin framework standardizes Analysis internals and contracts; it does not collapse the three modules into one service.

The useful backend layer from `LaclauGPT-Discourse-Analysis` has been adapted here, including spaCy, SentenceTransformers, scikit-learn, BERTopic, gensim, Transformers and statsmodels integrations.

## Installation

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
python -m pip install -e '.[dev]'
pytest
```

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

## Interoperability

The local pipeline is **[Collection](https://github.com/TomiToivio/LaclauGPT-Data-Collection)** `data/` → Analysis `data/` → **[Visualization](https://github.com/TomiToivio/LaclauGPT-Data-Visualization)** `data/`, connected by configured filesystem paths when everything runs on one machine. The shared schema and cross-module rules are governed by **[LaclauGPT](https://github.com/TomiToivio/LaclauGPT)**.

Distributed deployments use MongoDB + Redis + S3/Allas. Manual CSV/JSONL transfer is supported. Storage backend choice must not alter the canonical schema, stable IDs or provenance semantics.

## Privacy and development

This is public code with private runtime data. Tests use synthetic fixtures only. Public examples contain placeholders; operational material belongs under `data/` or external deployment systems.

Normal CI uses fake LLM providers. Real Ollama integration, if tested, must remain opt-in.

Before merging:

```bash
ruff check .
pytest --cov=laclaugpt_data_analysis --cov-report=term-missing
```

See `AGENTS.md`, `PRIVACY.md`, `docs/CODING_STYLE.md`, `docs/DATA_ANALYSIS_PIPELINE.md`, `docs/RUNTIME_DATA.md`, `docs/ANALYSIS_RUNTIME.md`, `docs/PLUGIN_PIPELINE.md`, and `docs/PHASE1_OPEN_SOURCE_LIBRARIES.md` for the repository contract, the code style, the readable pipeline, runtime architecture, and optional library layer.

## License

See `LICENSE`.