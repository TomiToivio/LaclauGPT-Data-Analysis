# AI26 parliamentary speech evidence (#635)

Collection #558 provides a canonical text-only speech. Analysis accepts both
case variants of the speech source type and both collector identity aliases.
The canonical source URL/URN is the document identity; the stable Eduskunta
person ID identifies the speaker. Conflicting or missing person IDs abstain.

The prompt envelope separates Finnish original and derived translation from
institutional context and raw procedural remarks. The versioned
`parliamentary.evidence:v1` resource is recorded in task provenance. The
existing Laclau analysis remains primary. DNA coding is complementary and
still requires the existing explicit configuration opt-in, including the
legacy capability gate; this change does not activate it in production.

For parliamentary DNA, a signed provisional statement requires the named
individual, an exact Finnish span, and explicit own-statement attribution.
Reported, quoted, uncertain, group-attributed and translation-only candidates
are retained as abstentions, not stance edges. A verbatim span does not
prove endorsement: model-proposed attribution remains subject to human review.
Party descriptors are unverified, speech-time context, not ideology or
agreement. No relationship is inferred from procedural sequence.

Statement IDs use the speech URI, stable speaker, concept, stance and
original offsets rather than the order of the model's answer. Duplicate
statements collapse inside a run. Published graph projections use the latest
stored speech result in creation order, including abstentions, and require
the speaker and exact original span again at export. The private reviewed
identity-mapped graph adapter also checks those conditions.

No canonical schema migration; the existing DNA statement metadata map
holds attribution and speech context. The candidate schema gains an optional
attribution field. No manuscript edit or model activation.

Synthetic integration tests exercise collection handoff, the canonical
pipeline with a fake provider, both graph export paths and revised/translated
replays. Live Laskin verification and Visualization #405 remain independent
deployment gates. Membership history and complete debate links are still
collection-side unknowns.
