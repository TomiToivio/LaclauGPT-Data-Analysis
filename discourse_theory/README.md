# Stage 2: Discourse Theory (Discourse Analysis)

Stage 2 (also called Phase 2 in research notes) is LaclauGPT's **Laclauian discourse analysis**. It interprets textual and multimodal evidence from [Stage 1: Multimodality](../multimodality/) through Ernesto Laclau and Chantal Mouffe's discourse theory. Stage 1 describes signs, representations and observable practices; Stage 2 interprets the political relations through which meanings and identities are constituted. [Stage 3: Analytical Strategies](../analytical_strategies/) can extend a completed interpretation; it is not required for Stage 2.

This directory is a human-owned scientific core. The revised step 1 is an explicitly requested **implementation proposal for Tomi's review**, not an approved production method or a validated replacement for the existing runtime. No orchestration changes are implied.

## Theoretical foundations

### Laclau and Mouffe: *Hegemony and Socialist Strategy* (1985; second edition 2001)

Chapters 1–2 trace the development of hegemony from socialist debates to a relational, contingent understanding of politics. In chapter 3 (pp. 93–148), the authors reject the idea that political identities or interests are fully given before articulation. Articulatory practices alter the identities of the terms they relate. A discourse is the resulting structured, but never completely closed, configuration. An element is a difference not yet articulated within the configuration in question; a moment is a position articulated within it (p. 105). Because the field of discursivity exceeds any particular configuration, stabilization remains partial. Nodal points organize meaning without finally fixing it (pp. 112–113).

Discourse includes linguistic and nonlinguistic practices, as the construction-site language-game example illustrates (pp. 107–109); this makes evidence from Stage 1 relevant without treating visual observations as political interpretations by themselves. Subject positions are relational rather than fixed psychological identities. Antagonism marks a limit of the constitution of identity, not merely disagreement or dislike (pp. 122–127). Equivalence and difference both participate in constituting identities; equivalence is not synonymy. Hegemony concerns contingent attempts to organize an open social field, rather than a synonym for dominant-frequency keywords or the mere presence of power. Chapter 4 develops their radical-democratic political project; this normative argument is not a classification instruction.

### Laclau: *On Populist Reason* (2005)

The preface and chapters 1–3 reject treating populism as a fixed ideological substance and reconsider collective identity and mass psychology. Chapter 4, “The ‘People’ and the Discursive Production of Emptiness,” develops the demand as an analytical unit. An isolated demand may be handled differentially by an institutional order; a plurality of demands can become linked through a shared inability to obtain satisfaction. A political frontier and an equivalential articulation can constitute a popular subject that claims to represent a broader community. A particular demand or name can come to represent the wider chain, becoming tendentially empty; it is not simply vague or meaningless. Affective investment in a name, symbol or partial object helps explain the binding power of collective identity (especially pp. 116–117).

Chapter 5, “Floating Signifiers and Social Heterogeneity” (especially pp. 129–133), distinguishes emptiness from the underdetermination of a signifier pulled between rival articulations. A single term may have several relational roles in different contexts. Chapter 6 examines representation and democracy: representation can constitute, not merely transmit, a collective identity. The later case studies show the variability and limits of these logics. Populism is a way of constructing the political, not a pre-assigned ideology, party family or default property of every political message.

## Proposed operationalization

| Concept | Candidate interpretation | Evidence required / counterexample |
|---|---|---|
| Articulation | A relation changes a term's political meaning | Source-supported relation and explanation; co-occurrence alone is insufficient |
| Element / moment | Unfixed difference / articulated position | Specify the configuration relative to which the distinction is made |
| Nodal point | Organizing signifier | Evidence of several meanings organized around it; frequency alone insufficient |
| Demand | Claim addressed to an order | Identify claimant, addressee and requested change where available |
| Difference | Demand or identity maintained as distinct | Evidence of differential positioning or institutional handling |
| Equivalence | Distinct demands linked through a common opposition | Evidence for both difference and the shared relation; thematic similarity insufficient |
| Frontier / antagonism | Boundary dividing political identities / obstruction of identity | Distinguish ordinary disagreement, exclusion and antagonistic construction |
| Subject position | Position offered to participants | Evidence of invitation/identification, not a claim about a person's inner identity |
| Tendentially empty signifier | Particular name represents a wider chain or absent fullness | Evidence of heterogeneous demands represented under that name |
| Floating signifier | Rival projects contest the signifier's meaning | Evidence from competing articulations, often across documents |
| Affective investment | Attachment to a symbol, demand or collective identity | Evidence of expressed attachment; not sentiment polarity or inferred unconscious state |
| Hegemonic articulation | Particular project presents itself as a wider order | Candidate universalizing claim and competing alternatives; dominance requires corpus/context evidence |

Stage 2 first extracts candidates from evidence, then links them into an interpretable graph of articulations, and finally assesses whether a populist logic is supported. It can return non-populist or insufficient-evidence results. An ordinary policy argument can contain demands without constructing a people. A single source can suggest a nodal point or hegemonic project; claims about its stabilization, competing articulations or actual hegemony require wider comparison. Interpretive categories can overlap, be disputed or remain undecidable.

Example (synthetic): “Workers need shorter hours; artists need fair pay; together we demand AI for everyone, not just the owners.” A candidate equivalential relation links shorter hours and fair pay against an exclusionary ownership arrangement; “AI for everyone” may represent this chain. A rival document articulating the same phrase around unrestricted consumer access could support a floating-signifier hypothesis. Neither example by itself establishes corpus-level hegemony.

## Review-only implementation

`step_1_discourse_theory.py` is a standalone candidate implementation, not wired to the active pipeline. It consumes an explicit JSON envelope containing a source ID and evidence items (each with an ID, text, provenance locator and source ID). Stage 1 observations should be preserved separately from verbatim source speech. Unknown or absent evidence is not fabricated. Multiple sources can be supplied for comparison. The script asks an explicitly selected Ollama model for a structured response, validates evidence IDs and node references, and emits JSON with graph nodes, relations, a populist-logic assessment, interpretation and limitations. The graph is a practical representation of hypotheses, not a mathematical formalization of the books.

```json
{
  "source_id": "synthetic:primary",
  "evidence": [
    {"id": "e1", "source_id": "synthetic:primary", "text": "Workers need shorter hours.", "locator": "transcript 00:01–00:04", "kind": "source_text"}
  ]
}
```

```bash
python discourse_theory/step_1_discourse_theory.py data/example.json --model YOUR_APPROVED_LOCAL_MODEL
```

The previous EP24-only legacy script automatically iterated country CSVs, wrote SQLite/CSV and forced a populism formula. Its original form remains in Git history. This proposal deliberately does not overwrite legacy CSVs, select countries, connect to shared storage, or replace historical output columns. An approved adapter and schema decision would be needed before production use. Palonen's Formula of Populism can be a later explicitly authorized projection of evidence-supported populist interpretations; it should not be imposed on every record. The two attached books, not a separate formula, anchor this draft.

Review the prompt, schema and a small set of synthetic or authorized examples before any implementation adoption. Validate candidate graph edges against passages, document disagreement and negative cases, and test cross-source comparisons separately. Schema validation checks referential integrity, not theoretical truth or empirical validity. No private research data should be sent to a remote model without authorization.

## References

- Laclau, E., & Mouffe, C. (2001 [1985]). *Hegemony and Socialist Strategy: Towards a Radical Democratic Politics* (2nd ed.). Verso. ISBN 978-1-85984-330-7. Particularly chapter 3 and chapter 4.
- Laclau, E. (2005). *On Populist Reason*. Verso. ISBN 978-1-85984-651-5. Particularly chapters 4–6.

References and pagination refer to the supplied editions. This is a methodological operationalization proposed for LaclauGPT, not a claim that the authors specify an extraction algorithm or graph schema.
