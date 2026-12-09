# Assemblage Theory: components, relations and capacities of a discursive-material knot

**Status:** experimental optional strategy, **disabled by default**, outputs `PROVISIONAL`. Theory
notes below; no validated coding scheme. This directory consolidates the earlier
[discursive-material knot](discursive_material_knot.md) and
[assemblage graph](assemblage_graph.md) notes, which remain here unchanged.

## Theory and research questions

A political articulation acquires force through an arrangement of people, signs, bodies, devices and
institutions — and those arrangements also constrain what can be said and done (Carpentier's
*discursive-material knot*, 2017). The strategy asks four questions of one record:

1. Which **components** does the text treat as elements of the arrangement, and with which role
   (discursive, material, expressive)?
2. Which **typed relations** connect them — articulation, materialisation, enablement, constraint —
   and is the connection stated in the text or an interpretation of it?
3. What **capacities** does the arrangement enable, invite or foreclose, and for whom?
4. What does the text leave **unassembled**: which relations it needs but does not state?

The reading route is Spinoza → Deleuze and Guattari → Hardt and Negri → DeLanda. Each step adds a
constraint rather than a licence: relations of exteriority require evidence that a component's
capacities change when it moves; emergent capacity claims require evidence about operation, not only
about public meaning.

## References

- Nico Carpentier, *The Discursive-Material Knot* (2017), [DOI](https://doi.org/10.3726/978-1-4331-3754-9).
- Gilles Deleuze and Félix Guattari, *A Thousand Plateaus* (1980/1987).
- Manuel DeLanda, *Assemblage Theory* (2016), introduction and ch. 1.
- Ernesto Laclau and Chantal Mouffe, *Hegemony and Socialist Strategy* (1985) — the articulation
  vocabulary the core pipeline already uses.
- Michael Hardt and Antonio Negri, *Multitude* (2004) — cooperation across singularities, a competing
  reading of collective action, not a default.
- Repository notes: [knot method note](discursive_material_knot.md),
  [graph representation and limits](assemblage_graph.md).

## What it reads, and what it may quote

Completed core results for one project; `content.title`, `content.text`, `core.analysis.summary`. Every
component and relation must carry a verbatim quotation from those sections, checked by the shared
runner. A model answer that invents a component from a theme label, a hashtag or a co-occurrence is
rejected by the evidence check, not by the prompt alone.

## Output schema

```json
{
  "evidence": [{"evidence_id": "e1", "source_id": "…", "stage": "content.text", "quote": "…"}],
  "limitations": ["…"],
  "components": [{"key": "grid_map", "kind": "document", "role": "material", "label": "grid map",
                  "evidence_ids": ["e1"]}],
  "relations": [{"source": "grid_map", "relation": "constrains", "target": "independence",
                 "interpretation": "…", "status": "coded", "evidence_ids": ["e1"]}],
  "capacities": ["…"],
  "summary": "…"
}
```

`status` keeps an empirical statement, a short coded inference and a model interpretation apart. They
are not interchangeable, and a reviewer can filter on the difference.

## Relationship to the deterministic Stage 3 knot builder

`laclaugpt_data_analysis.stage3` builds a knot **without a model** from explicit core fields: components
come only from `analysis.entities`, `analysis.signifiers`, media references and similar, membership only
from `analysis.plugin_results.stage3.assemblages`, and an unevidenced item is skipped and reported. That
builder is the conservative baseline and needs no prompt.

This strategy is the interpretive counterpart: it can see relations the field-level builder cannot, and
it is therefore held to a stricter evidence rule. The two are not merged, and a result from one is not
evidence for the other. Where they disagree, that disagreement is the finding worth reviewing.

## Settings and codebook

`settings.example.json` ships disabled. `codebook.json` carries the component kinds, roles and relation
types shared with `stage3-knot-v1`; changing them here without changing that contract would create two
incompatible vocabularies. Model, tools and storage are configured in the same file.

## Execution

```bash
python analytical_strategies/assemblage_theory/assemblage_theory.py --settings <file> --check
python analytical_strategies/assemblage_theory/assemblage_theory.py --settings <file> --dry-run
python analytical_strategies/assemblage_theory/assemblage_theory.py --settings <file> --limit 10 \
    --csv out/assemblage.csv
```

## Limitations

- **Interpretive by construction.** A relation marked `model_derived` is a hypothesis; only `empirical`
  and `coded` relations should enter a count without review.
- **No graph export here.** This strategy writes rows. Projecting rows into a graph, with node and edge
  semantics, is the job of the graph-theory strategy or the deterministic Stage 3 exporter.
- **Agency discipline.** The prompt forbids attributing intention to non-human components; a reviewer
  must still check it, because this is exactly where assemblage prose drifts into animism.
- **Language.** English output over Finnish material; quotations stay verbatim in Finnish.

## Human validation

Read the quotation, then the relation, then the interpretation. Accept only when the relation's `status`
matches what the quotation actually supports. Reject a component the text merely mentions in passing.
Record disagreements rather than editing the row — the review state is the mechanism.

---

**HUMAN-IN-THE-LOOP:** this document is edited collaboratively by the collective intelligence: an
assemblage of Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.

LaclauGPT
