# AI26 local Stage 0 screening (#841)

**Related Step 0 documents:** [`AI26_STEP0_RELEVANCE_GATE.md`](AI26_STEP0_RELEVANCE_GATE.md) · [`STAGE0_AI26_LOCAL.md`](STAGE0_AI26_LOCAL.md) · [`STAGE0_CLI_AND_DISPATCH.md`](STAGE0_CLI_AND_DISPATCH.md) · [`STAGE0_SWITCHES_AND_REVIEW.md`](STAGE0_SWITCHES_AND_REVIEW.md) · [`STAGE_0_PREPROCESSING.md`](STAGE_0_PREPROCESSING.md) · [`EP24_COMPATIBLE_STAGE0_1.md`](stage0/EP24_COMPATIBLE_STAGE0_1.md) · [`EU_PARLIAMENTARY_ARENA.md`](stage0/EU_PARLIAMENTARY_ARENA.md).


Opt-in profile: language identification (Lingua, all languages), English/Finnish only;
spaCy NER and approved alias normalization; then local Ollama gemma4:e2b
signifier screening. No entity-based filtering. Uncertain language or tool failure
holds; confident other language or successful empty signifier result is rejected
for downstream routing, not physically deleted. No Swahili yet. Candidate
signifiers are not established empty signifiers.

From repository root, install Lingua and spaCy and the two small language models,
and provision the specified local Ollama model on an authorized host:

    pip install lingua-language-detector spacy
    python -m spacy download en_core_web_sm
    python -m spacy download fi_core_news_sm
    ollama pull gemma4:e2b
    python -m laclaugpt_data_analysis.stage0 --input data/incoming.jsonl --config config/stage0/ai26.local.example.yaml --out data/screened.jsonl --summary

The public AI26 codebook is the default candidate vocabulary; supply a reviewed
bilingual codebook via signifier_codebook (private runtime path if appropriate).
The model can recognize Finnish equivalents but this is not a validated Finnish
lexicon. The registry argument of run_stage0 enables approved alias linking;
without it NER mentions remain unresolved. No automatic fuzzy identity merge.

The CLI writes all records with stage_0 routing, including excluded records.
Existing dispatch security, freshness and approval checks remain required.
The baseline profile remains unchanged. This is not a production activation
or a substitute for NooPunk's Qwen Cloud downstream analysis.

Collaborative revision: Tomi Toivio + LaclauGPT + Language + Internet.

LaclauGPT
