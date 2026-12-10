# Stage 1 → Stage 2: the activation gate and the trusted evidence handoff (#853)

The approved Stage 1 v2 prompts are packaged in `stage1_v2_resources.py` (PR #855): six versioned resources,
an explicit renderer, resource and rendered hashes. That package deliberately left four things open — runtime
selection, a trusted upstream manifest, the Stage 2 handoff, and graph/RDF verification. This note records what
closes them, and what still needs the owner.

## Activation is a study decision, not a code path

A study opts in in **its own** configuration:

```json
{"stage1_v2_prompts": true}
```

`stage1_v2_activation.activation_requested()` returns `False` for a missing key and **raises** on a non-boolean:
a `"yes"` string must not switch a scientific choice on. `activation_report()` returns the six resources with
their IDs, versions, hashes and paths, the acceptance date, and `runtime_wired: false`, because the locked Stage 1
steps still import none of this. Wiring them into `multimodality/` or `laclaugpt/step_*` is a separate change that
needs the owner's specific authorisation for that file and step.

`accepted_prompt_refs()` is the set the handoff checks: `stage1.common:v2` plus the five step prompts.

## The trusted upstream evidence manifest

`evidence_manifest.py` seals one document per project, with a SHA-256 over its own canonical JSON. Per source it
records:

- the **text digest** — a source whose text changed after Stage 1 is not the same evidence;
- **evidence references** — an ID, a kind (`quote`, `transcript_span`, `audio_anchor`, `timecode`,
  `image_region`, `record`) and a **locator**, because an ID without a place to look cannot be re-read;
- **observations** — each claim with the evidence it rests on;
- **upstream provenance** — prompt ID, version and hash per resource, and the model.

The rules are refusals, not warnings:

| Situation | Behaviour |
| --- | --- |
| the manifest's digest does not match its content | `ManifestError` on load — a hand-edited manifest is not evidence |
| an observation cites evidence the source does not have | refused when the manifest is built |
| two evidence IDs collide within a source | refused |
| evidence attributed to another source | refused |
| a record's text no longer matches the sealed digest | rejected with `text_changed_since_manifest` |
| a record not in the manifest | rejected with `not_in_manifest` |
| a record from another project | rejected with `project_mismatch` |
| the run used prompts other than the accepted set, when the caller requires it | verification fails naming the missing refs |
| a Stage 2 citation names unknown evidence | `UntrustedEvidenceError` naming the IDs |

A source may legitimately have **no** evidence. It is counted in `counts()["sources_without_evidence"]`, never
hidden: an empty handoff that looks successful is the failure this prevents.

## Handoff and traceability

`stage1_handoff.prepare_stage2()` returns the records the manifest vouches for, each tagged with the manifest
digest (`stage1_manifest`), plus the refused ones with reasons and four counts; it raises when nothing survives.

`trace_graph()` checks an `AnalyticalGraph` against the manifest: every node and edge must cite sealed evidence.
Unknown IDs raise `UntrustedEvidenceError`; a node or edge with **no** evidence raises `ManifestError` naming it,
because an unanchored claim is a defect in the analysis, not a gap in the projection.

`manifest_to_rdf()` projects the manifest as PROV-O — a Stage 1 activity that `prov:used` each prompt with its
hash and `prov:generated` each source with its text digest, evidence entities carrying kind and locator, and
observations `prov:used` the evidence they rest on. A reviewer can query which prompt and which text stand behind
a graph claim instead of reconstructing it from prose.

`evidence_gate.py` (issue #460) is the complementary downstream check: it refuses a coded field whose quotation
does not resolve in the canonical record. This manifest is the upstream half — it fixes what Stage 2 may cite in
the first place.

## What this does not do

- **No runtime activation.** No locked module was edited; the repository enables nothing by default.
- **No live execution.** Every test is offline and synthetic. No model was called, and no claim about a real
  Stage 1 run is made.
- **No Phase 3 work.** Collection and analysis remain stopped per #745 / #854; no scheduler, worker or timer is
  added.
- **No measured frame PTS.** Image-frame locators are strings the manifest records, not a claim that extraction
  measured them; that remains outstanding on #853, as #855 noted.

## Review checklist

```bash
python -m pytest tests/test_issue853_handoff.py tests/test_issue853_stage1_resources.py
python -c "from laclaugpt_data_analysis import stage1_v2_activation as a; print(a.report_json({'stage1_v2_prompts': True}))"
```

The second prints six prompts and `"runtime_wired": false`.

LaclauGPT
