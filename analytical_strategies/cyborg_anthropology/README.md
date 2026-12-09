# Cyborg anthropology: posthumanist and cybernetic readings, kept distinct

**Status:** experimental optional strategy, **disabled by default**, outputs `PROVISIONAL`. The
[Luhmann systems memo](luhmann_systems_lens.md) in this directory remains a theoretical memo, not a
validated instrument.

## Theory and research questions

The strategy reads one record for how it configures humans and machines, and it refuses to collapse the
available theories into one vocabulary. The positions it keeps apart are:

| Position | Question it makes askable |
| --- | --- |
| Michel Foucault, *dispositif* | Which arrangement of discourse, institution and technique positions subjects here? |
| Judith Butler, performativity | Which identity is produced by repeated citation of a norm? |
| Bruno Latour, actor-network theory | Which chain of associations holds, and where is agency distributed? |
| N. Katherine Hayles, *Unthought* | Across which people and devices are sensing, selection and interpretation distributed? |
| Benjamin H. Bratton, *The Stack* | Which layer — earth, cloud, city, address, interface, user — does the text speak from? |
| Donna Haraway, "A Cyborg Manifesto" | Where is the human–machine boundary drawn, and what does refusing it do politically? |
| Rosi Braidotti, *The Posthuman* | Which post-anthropocentric subject is being figured, and with what ethics? |
| Gregory Bateson, *Steps to an Ecology of Mind* | Is mind treated as a system that includes environment and feedback? |
| Norbert Wiener, *Cybernetics* | What is said about control and communication across animal and machine? |
| Niklas Luhmann; Elena Esposito | Is there evidence of an operationally closed communication system — or only the vocabulary? |

Research questions of one record:

1. Where does the text draw the human–machine boundary, and across whom and what?
2. Whose capacities are attributed to what, and with what epistemic status?
3. Which lens does the record's own vocabulary invite, and which does the analyst add?
4. Does the text gesture at a systems reading without the evidence one needs?

## References

The named works above; the repository memo [Luhmannian systems lens](luhmann_systems_lens.md) for what
would count as evidence of a communicative system; and the AI26 semantics rule that formation labels are
provisional categories, not actor identities.

## What it reads, and what it may quote

Completed core results for one project; `content.title`, `content.text`, `core.analysis.summary`.
Quotations must be verbatim spans of those sections. The evidence check is what stops a plausible
theoretical reading from being stored without a textual anchor.

## Output schema

```json
{
  "evidence": [{"evidence_id": "e1", "source_id": "…", "stage": "content.text", "quote": "…"}],
  "limitations": ["…"],
  "readings": [{"lens": "hayles_cognitive_assemblage", "reading": "…", "voice": "analyst",
                "evidence_ids": ["e1"]}],
  "boundaries": [{"boundary": "…", "human_side": "…", "machine_side": "…", "evidence_ids": ["e1"]}],
  "attributions": [{"agent": "…", "capacity": "…", "epistemic_status": "attributed_by_actor",
                    "evidence_ids": ["e1"]}],
  "systems_evidence_needed": ["repeated communication across time"],
  "summary": "…"
}
```

## Settings and codebook

`settings.example.json` ships disabled. `codebook.json` lists the eleven lenses, the three epistemic
statuses and four sensitising entries, and states the rule that a coding names its lens rather than a
generic "posthuman" reading.

## Model, tools, storage

Ollama or Qwen Cloud; optional read-only graph tool (off by default); MongoDB or SQLite. Results are
project-scoped and idempotent, and never written into the core record.

## Execution

```bash
python analytical_strategies/cyborg_anthropology/cyborg_anthropology.py --settings <file> --check
python analytical_strategies/cyborg_anthropology/cyborg_anthropology.py --settings <file> --dry-run
python analytical_strategies/cyborg_anthropology/cyborg_anthropology.py --settings <file> --limit 10
```

## Limitations

- **Theory-heavy, evidence-light.** Most records will support one or two readings at most; a record with
  no boundary work is a normal result.
- **Lens choice is interpretive.** `voice` separates the record's vocabulary from the analyst's, but the
  choice of lens remains an analytical decision that a reviewer must own.
- **No consciousness claims.** The corpus cannot establish experience; the schema has no field for it.
- **One record.** Distributed cognition across a whole controversy is not observable from a single post.

## Human validation

For each reading: is the lens the right one, and is `voice` correct? For each attribution: does the
record document the capacity, or does an actor merely claim it? A systems reading needs the memo's
evidence list, not a suggestive metaphor.

---

**HUMAN-IN-THE-LOOP:** this document is edited collaboratively by the collective intelligence: an
assemblage of Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.

LaclauGPT
