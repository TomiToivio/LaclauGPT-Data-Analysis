# Discursive-material knot: Stage 3 method note

[Nico Carpentier’s discursive-material knot](https://doi.org/10.3726/978-1-4331-3754-9) is the bridge from Laclau and Mouffe’s discourse theory to an assemblage reading. A knot is an ontological account of how discursive and material practices entangle; it is not a claim that every record is an assemblage, and it is not a classifier.

## What Stage 3 reads

Stage 3 is optional and disabled by default. It reads **completed** Stage 1/2 outputs from a JSONL snapshot. It does not call a model, does not change a Stage 1/2 prompt and does not write back into the canonical record.

The conservative mapping creates components only from explicit, evidenced fields:

| Stage output field | Knot component |
| --- | --- |
| `analysis.entities` | human / collective / institution |
| `analysis.signifiers`, `nodal_points`, `floating_signifiers`, `empty_signifier_candidates` | signifier |
| `analysis.imaginaries`, `formations` | signifier / other |
| `analysis.collective_subjects` | collective |
| `content.media_references` with evidence metadata | document / device |
| `analysis.relations`, `antagonisms`, `actor_entity_relations` | typed knot relation |

An item without an evidence id is skipped and recorded in `limitations`. A topic cluster, embedding similarity or bare label does **not** create a component. Explicit `analysis.plugin_results.stage3.assemblages` objects are the only source of membership; direct `analysis.assemblages` is accepted for local/synthetic JSONL but is never written back into a canonical record. The builder does not invent a grouping from co-occurrence.

## Roles and relations

- Component kinds: `human`, `collective`, `institution`, `device`, `document`, `infrastructure`, `signifier`, `practice`, `event`, `other`.
- Roles: `discursive`, `material`, `expressive`.
- Relations: `articulates`, `materializes`, `expresses`, `invites`, `invests`, `enables`, `constrains`, `territorializes`, `deterritorializes`, `assembles`, `opposes`.

Every relation carries an interpretation and evidence ids. A relation is not treated as a causal claim; it is an observed or explicitly coded articulation. Interpretive membership stays `model-derived` until reviewed.

## GraphRAG boundary

`stage3.rag` provides a small local term index over graph node labels. It is disabled by default, returns `status="disabled"` rather than an error, and every hit carries a canonical source id and graph path. It is advisory Stage 3 enrichment: it never writes back into a Stage 1/2 analysis. Neo4j/vector backends are not enabled in this local implementation.

## What remains blocked

The optional LLM enrichment (`knot.use_llm`) is a skeleton: it raises `NotImplementedError("Stage 3 prompt handoff pending")`. Tomi has not supplied the Stage 3 prompt/code contract, and the issue forbids silently inventing one.

## Minimal use

```bash
python -m laclaugpt_data_analysis.stage3 \
  --config analytical_strategies/configs/ai26.example.yaml \
  --input data/stage3/input/records.jsonl \
  --output data/stage3/ai26/run-001 \
  --dry-run
```

A run without `--dry-run` writes `manifest.json`, `normalized_records.jsonl`, `knot.json`, and an optional local graph under `graph/`. The example config has `enabled: false`; `--dry-run` is the safe inspection path.
