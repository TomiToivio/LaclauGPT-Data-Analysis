# Minimal multimodal social semiotics

Issue #905 · Collaborative implementation notes by LaclauGPT for researcher review.

Use one profile for all five steps and a fresh private post directory per source. Unset MSS_PROFILE for legacy behavior. Existing human prompts and manuscript files remain unchanged.

| Step | Input and output |
| --- | --- |
| 1 · Local preprocessing | Preserve publication text and metadata. Reuse an existing Whisper transcript or run local openai-whisper (MSS_WHISPER defaults to small). FFmpeg decodes one picture at or immediately after 1.000 s in the first video. A short or unreadable clip leaves no frame. No model prompt. |
| [2 · Timeline](2.md) | Video and available context → timestamped account with suggested moments only. A transcript cannot establish tone or music. |
| [3 · Image](3.md) | One extracted frame, otherwise one attached image → independent reading. No transcript or earlier model opinion. |
| [4 · Synthesis](4.md) | Combine text, metadata, Whisper, timeline and image reading. Existing optional context retrieval runs only when requested. Preserve contradictions and missing modes. |
| [5 · Extraction](5.md) | Preserve the report and extract evidence-linked JSON. A trusted manifest additionally retains the validated legacy handoff. Existing writers store stage results in MongoDB with SQLite fallback and CSV. |

## Terms and relationships

The document is a multimodal ensemble. A mode is a socially developed means of making meaning. A resource is a choice such as colour, gesture, rhythm or wording. Describe what each contributes and where their meanings diverge.

| Term | Operational rule |
| --- | --- |
| Actor | Participant doing or saying something. Preserve a role when identity is unknown. A post author need not be the speaker. |
| Action | A predicate linked to one actor ID. Split coordinated actors into separate records when necessary. Leave affect_ids empty in this profile. |
| Target | Optional affected participant or object of that action. A gaze at the viewer alone does not establish a political demand. |
| Affect | Observable display or audiovisual cue and optional target. Avoid attributing a private feeling. |
| Signifier | Verbal, visual or auditory form. Record its contextual meaning separately. An empty candidate can gather heterogeneous concerns. A floating candidate has evidence of rival meanings. Both flags default conceptually to false and require later review. |
| Entity | A named reference. Original surfaces remain intact. Supply a reviewed, project-scoped JSON alias-to-ID map via MSS_ALIASES. NFKC and casefold precede matching. Fuzzy matches need 8 characters, score ≥0.92 and margin ≥0.05. Review suggestions before merging. |
| Topic | What the document discusses. Keep narrative, interaction and composition in the readable analysis. |
| Evidence | Verbatim excerpt of the Step 4 report, preferably with source locator. Substring validation cannot establish truth. An optional host manifest anchors observations to original assets. |

Representation asks who does what. Interaction asks how the viewer is addressed. Composition asks how layout, framing and salience organize attention. A flag, a worker and a slogan in the same frame do not establish an ideological position.

## Host settings

| MSS_PROFILE | Video and image | Synthesis and extraction |
| --- | --- | --- |
| roihu | local vLLM Qwen/Qwen3-VL-32B-Instruct | local Ollama qwen3:8b |
| noopunk | Qwen Cloud qwen3-vl-plus | Qwen Cloud qwen3-vl-plus |
| laskin | skip media rows | local Ollama qwen3:8b |
| ollama-cloud | skip media rows | Ollama Cloud gpt-oss:120b |

Model names are starting suggestions. Override MSS_MODEL_2 through MSS_MODEL_5 with available served IDs. Require requests, Pydantic 2, FFmpeg and locally staged Whisper weights. Local services use loopback MSS_VLLM_PORT (8000) and MSS_OLLAMA_PORT (11434). Use local-only Ollama on protected hosts. No automatic provider fallback.

Use the existing step CLIs in order with the same --posts-dir for dataset steps 2–5. Use --input and --output for individual preprocessing and --image for a single still. RAG is off by default. Step 4 accepts --context-fixture or the existing --rag-query path. Use only approved context. Never place secrets in metadata.

Cloud is for pre-screened inputs only. Require MSS_CLOUD_APPROVED=1 and provider credentials (DASHSCOPE_API_KEY or OLLAMA_API_KEY). Dataset mode additionally checks cloud_approved=true in metadata. Direct calls require host-side screening of every asset and derivative. Never authorize EP24, mobile or unknown material. Keep restricted runs local. Use separate storage namespaces for experiments because existing step writers upsert by source ID.

## Four sources

- Kress, *Multimodality* — mode, affordance and ensemble.
- Kress and van Leeuwen, *Reading Images*, second edition — narrative participants, viewer relations and composition.
- Van Leeuwen, *Introducing Social Semiotics* — resources, contextual meaning potential and rhythm.
- Moreno Barreneche, *The Social Semiotics of Populism* — collective identity and contested meanings. Candidate flags are project review aids. No populism classification or discourse analysis runs here.
