# Demand scope and satisfaction in Phase 2 (#925, #935)

`analysis/demand_roles.py` gives two questions a place to be answered with evidence, and a place to be answered
"not established". It changes **no prompt, no locked step and no existing field**: nothing imports it unless a
caller does, and the analysis pipeline is unchanged.

## The two questions

| Question | Why it is not answerable today |
|---|---|
| **Scope**: isolated (democratic) or part of a popular subject? | The model has one kind, `demand`. `PopulistLogic.demand_ids` records *membership in a chain*, which is not a property of the demand: a demand can leave a chain and the record cannot then say it ever had one. |
| **Satisfaction**: met, refused, partial, pending, or nothing recorded? | Nothing stores it. Silence is then read as dissatisfaction, which is the inference the theory forbids: an unmet demand that stays isolated is still a democratic demand. |

## The three rules encoded

1. **Co-occurrence is not articulation.** A popular scope requires a `ChainEvidence` with **at least two
   distinct demands** and one citation per link. Several demands in one document, or a single equivalence
   edge, is refused with that sentence in the error.
2. **A speaker's claim about a response is not the response.** `SatisfactionSource` is `observed` or
   `claimed`; a claimed satisfaction is evidence of the claim.
3. **Abstention is a value.** `undetermined` and `not_established` are verdicts, and both require a reason —
   an unexplained abstention is indistinguishable from a forgotten field.

Every determined verdict also requires an evidence span (`record_id`, locator, quote), so a role cannot be
attached to a record that never said anything.

## What this is not

- **Not a prompt change.** #905's locked prompts and #929's lock are respected: the extraction prompts are
  untouched, and nothing here writes to a canonical record by itself.
- **Not a classifier.** No function decides a scope from a list of ids. A caller supplies the evidence; the
  model refuses the shapes that do not support the claim.
- **Not Phase 3.** No assemblage or optional-strategy vocabulary.

## Wiring, when the owner approves it

The projection is `DemandAssertion.as_record()`, which emits `kind: demand` with `scope` and `satisfaction`
sub-objects. The intended path is: Stage 2 step 1 produces the qualitative reading, step 2 extracts the
structure, and this contract validates what step 2 produced before it reaches MongoDB. That wiring is a
separate reviewed change, because it touches the Stage 2 output contract.

## Tests

`tests/test_issue935_demand_roles.py` — 10 tests on synthetic spans: isolated-but-unmet stays democratic; a
two-demand chain supports popular; a single demand cannot be popular; co-occurrence is `undetermined` with a
reason; a verdict needs a span and a source; claimed ≠ observed; partial is its own verdict; the abstention
survives into the record.

## Membership consistency: disagreement is insufficient evidence

A popular scope is a claim about **membership** — "this demand is linked to those demands". Two otherwise
valid records can disagree about that, and the checklist is explicit that such disagreement is *insufficient
evidence* and must never be silently repaired: choosing a winner would erase exactly the case a reviewer needs
to see. `check_membership_consistency(assertions)` reports it and changes nothing.

| Conflict kind | What it means |
|---|---|
| `scope_contradiction` | A claims a POPULAR chain that includes B, while B asserts it is an isolated DEMOCRATIC demand. Both cannot be true. |
| `asymmetric_link` | A's chain lists B, but B's chain does not list A. A one-sided link is not a stated equivalence. |
| `dangling_reference` | A chain names a demand id that is absent from the checked set; membership cannot be verified against a missing record. |

Every `MembershipConflict` carries `verdict="insufficient_evidence"`; the `MembershipReport` verdict is
`consistent` or `insufficient_evidence`. No assertion is mutated and no scope is rewritten. Duplicate ids raise
`ValueError` — membership is meaningless when two records share an identity. This check does not decide a
scope; it tells a reviewer which pairs to look at.

`tests/test_issue935_membership_consistency.py` — 7 tests: consistent reciprocal chain, contradiction,
asymmetric link, dangling reference, undetermined/unlinked demands never conflict, duplicate ids are a caller
error, and the check never mutates its inputs.

## Reconciliation with the locked `demand_claim` (#929)

The additive locked `Candidate.demand_claim` (PR #939) and this standalone contract describe the same two
questions. `demand_assertion_canonical_metadata()` is the ONE crosswalk between the vocabularies: a consumer
reading `analysis.demands[].metadata` sees the same flat shape (scope, satisfaction, satisfaction_source,
in_chain, addressee) whether the reading was produced through the locked model or through `DemandAssertion`.
Abstentions map to the locked vocabulary's explicit values (`undetermined` → `not_decidable`,
`not_established` → `not_recorded`) and are verdicts, not omissions; `SatisfactionSource` survives as
`satisfaction_source`. The crosswalk is read-only — `as_record()` is unchanged — and the provisional status of
this contract is untouched. This is a reconciliation note, not a lock.

LaclauGPT
