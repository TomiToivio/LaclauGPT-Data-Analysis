# Twelve Slots, One Citation: why v2's rigour is procedural

v2 is the right theory in the wrong genre. Its vocabulary is disciplined — the twelve headings carry
the correct commitments, and sections 5 and 6 contain negative rules v1 lacked entirely ("Do not infer
exclusion solely from non-mention"). But the document has converted a theory into a report template, and
the template now performs work that judgement should perform. That is a fidelity problem, not a stylistic
one: Laclau and Mouffe's concepts are relational and negative, defined by what they exclude, and a
mandatory numbered list cannot represent an exclusion.

## 1. Eleven sections that cannot abstain

Only section 10 opens conditionally: "When present, analyze how freedom, equality, rights…". The other
eleven open with an imperative — "Identify…", "Examine…", "Analyze…" — under the instruction "Use the
following numbered headings in your answer. For each concept describe the finding, cite the source
evidence, explain the theoretical interpretation and cite the appropriate fixed reference key and
chapter." Four obligatory moves per concept, twelve times.

Then v2 forbids most of the findings its own headings request. Section 5 demands we "identify a signifier
contested by rival political articulations", and two lines later: "Lack of comparative evidence is not
proof of floating status." A single item *is* one articulation; it cannot contain the rival. Section 9
demands we "Identify attempts at hegemonic articulation", then: "a single source cannot establish
society-wide sedimentation or actual political effects." Sections 3, 4b, 5, 6, 7, 8 (affect), 9 and 10
can each legitimately resolve to no finding; only 1, 2 and 11 are structurally
inescapable. So the prompt manufactures "not evidenced" filler by construction: the legally correct answer
to section 5b is the one its own heading tells the model not to give.

METHODOLOGY already knows this. §6 requires the pipeline to "produce `abstained: [chain of equivalence]`"
and to record "the frontier (present/absent)". No such field exists. `DiscourseResult` holds
`analysis: str`; `run()` stores one string and rejects it only below 120 characters. The abstention
discipline is prose-level and unenforced — attention cost with no evidence.

**Instruction:** replace "For each concept describe the finding" with "For each concept decide whether the
item supports a finding; where it does not, write the empty resolution and nothing else." Make that
resolution a stored field rather than a paragraph.

## 2. The citation as ornament, made checkable

The reporting rules already hold the right principle: "A theory citation supports the interpretive
category, not the empirical claim." But it appears once, at the end, after twelve bracketed keys have been
ordered — and the prompt also forbids the model from having read the books ("do not claim to have
retrieved or reread books at inference time"). A key marks a sentence as licensed without
licensing anything testable. Twelve evenly spaced [OPR ch. 4] tags read as scholarship and
function as ornament — worse than silence, since they pre-empt the objection they should invite.

**Rule:** one key per theoretical criterion actually applied, attached to the sentence stating the
criterion, never to the sentence stating the finding, with the criterion named in words beside the key
("[OPR ch. 4]: an isolated demand addressed to an addressee and left unanswered"). That is falsifiable
against METHODOLOGY §2 and the PDFs in `Sources/` without re-running the model: either the named criterion
is in the cited chapter, or the citation is wrong.

## 3. Three things the theory requires and the template drops

*Articulation is a modification of identity, not a pattern of connection.* HSS 105 defines articulation by
the change it produces. Section 2 asks for "the meaning assigned to each through the relation" — an
inventory, not a counterfactual. Add: state what the signifier would mean outside the relation, and cite
what the relation changes; if nothing changes, report co-presence.

*Demand versus topic.* Section 1 is v2's strongest passage — "distinguish requests, grievances and demands
from mere descriptions, topics". Nothing then stops the rest of the answer treating a topic as a demand.
In OPR the demand is the atom of the architecture: isolated democratic demands, then equivalence, then a
people. Inflate a topic into a demand and the precondition for a chain has been manufactured in sections
4, 6 and 9. Add: a demand must name an addressee and a claim on that addressee; a condition discussed
without such a claim is a topic and may not be carried forward.

*Mode conflict.* `_evidence()` concatenates the phase-1 description and the source text into one message.
v2 ranks them ("secondary observations, not independent corroboration") but never says what to do when
they disagree, and gives the disagreement nowhere to go except section 12, "EVIDENCE LIMITATIONS". A
phase-1 description contradicting the transcript is the most theoretically interesting event available —
it is an articulation of its own. Add: where the two conflict, the
source text governs the finding and the conflict is reported under articulation, not limitations.

## 4. The strongest objection

That loosening the headings returns us to v1's fluency, and that an empty section is itself a datum.
Half-conceded — and the concession is the position. An empty section should be recorded; recording is a
schema job, not a prose job. And v1 was not rejected for brevity: §7 rejected it for naming an outside
formula and asking for unspecified "affects". The audit found a vocabulary fault. v2 answered with volume.
That substitution is the error.
