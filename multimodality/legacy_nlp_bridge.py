"""Legacy NLP meets Phase 1 multimodality: topics as signifier candidates, entities as policy, sentiment as targeted.

The legacy EP24 pipeline produced three plain lists — topics, entities, sentiment. They were adequate for a
bag-of-documents study and they are the wrong shape for this one, for three different reasons:

* a **topic label** answers "what is this about", but Laclau's question is "what does this signifier stand
  for, and to whom". So a topic is a *candidate signifier*, never a role assignment: only evidence in the
  material can make something an empty or a nodal point, and that evidence lives in Stage 2.
* an **entity** without its type cannot be acted on. ``PERSON`` must be matched against the approved roster
  and anonymised when unknown; ``GPE`` must be geocoded; ``EVENT`` must reach a timeline. ``MentionRecord``
  carries the tag in ``native_label``; the runner used to drop it between the screen and the stored record,
  so a place and a person arrived indistinguishable.
* **sentiment** as one number per document is exactly what a populist appeal is designed to hide: "the elite
  is destroying us" is not negative-in-general, it is negative-about-a-named-target. The unit has to be the
  target, and the target has to be an entity the rest of the pipeline knows.

This module is deliberately policy, not modelling. It does not run spaCy, does not call a model and does not
decide anything that needs evidence. It states what each category means here, what happens to a mention of
that category, and what a topic label is allowed to become.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Iterable, Literal, Mapping, Sequence

# --------------------------------------------------------------------------------------------------
# Entities: one policy per spaCy category, in the project's own words
# --------------------------------------------------------------------------------------------------

Treatment = Literal[
    "match_and_anonymise",  # a person: approved roster keeps the name, anyone else is grassroots
    "link",  # an organisation or actor with an external identifier
    "geocode",  # a place or a facility that belongs on the map
    "timeline",  # an event or a date that belongs on a timeline
    "catalogue",  # a named product or text that belongs in a reference list
    "language_gate",  # the language tag that decides whether the item is in scope
    "ignore",  # extracted, but not analytically used in this project
]


@dataclass(frozen=True)
class CategoryPolicy:
    """What a spaCy category means for this pipeline, and what happens to a mention of it."""

    label: str
    treatment: Treatment
    meaning: str
    examples: tuple[str, ...] = ()
    note: str = ""


#: The policy the prompts explain and the pipeline applies. Keyed by spaCy's reported label, so a model
#: upgrade that introduces a new label fails loudly (``unknown_category``) rather than silently dropping it.
ENTITY_POLICY: Mapping[str, CategoryPolicy] = {
    "PERSON": CategoryPolicy(
        label="PERSON",
        treatment="match_and_anonymise",
        meaning="A named individual: a politician, official, journalist, researcher, or a private citizen.",
        examples=("Petrus Pennanen", "Sanna Marin"),
        note=(
            "Match against the approved public-role roster. A person who is not in it is grassroots and is "
            "anonymised, because an unmatched name is either a private individual or a name our roster does "
            "not know — and the second case must not be resolved by guessing."
        ),
    ),
    "ORG": CategoryPolicy(
        label="ORG",
        treatment="link",
        meaning="An organised actor: a political party, an AI company, an advocacy organisation, an agency, a university.",
        examples=(
            "Kokoomus",
            "OpenAI",
            "Machine Intelligence Research Institute",
            "DAIR Institute",
            "Eduskunta",
        ),
        note=(
            "The ones that carry the analysis are parties, AI corporations, advocacy organisations and public "
            "bodies. A firm mentioned once in passing is not a finding; it is noise with a capital letter."
        ),
    ),
    "NORP": CategoryPolicy(
        label="NORP",
        treatment="link",
        meaning="A national, religious or political grouping or ideology — including ideologies of AI.",
        examples=("socialist", "conservative", "populist", "doomer", "accelerationist"),
        note=(
            "Treat as a claim about a position, not a property of a person. `populist` describing a speaker is "
            "an actor's label for someone else until the analysis shows the logic in the material."
        ),
    ),
    "FAC": CategoryPolicy(
        label="FAC",
        treatment="geocode",
        meaning="A built facility: a building, a campus, a data centre, a border installation.",
        examples=("a data centre in Hamina", "the Parliament House"),
        note="Data centres are the interesting case: they are where AI discourse becomes infrastructure.",
    ),
    "LOC": CategoryPolicy(
        label="LOC",
        treatment="geocode",
        meaning="A non-political place: a region, a body of water, a landform.",
    ),
    "GPE": CategoryPolicy(
        label="GPE",
        treatment="geocode",
        meaning="A country, city or administrative area with a political existence.",
        examples=("Finland", "Helsinki", "Gaza"),
    ),
    "PRODUCT": CategoryPolicy(
        label="PRODUCT",
        treatment="catalogue",
        meaning="A named product, service or artefact.",
        examples=("ChatGPT", "Claude"),
        note=(
            "AI products matter most here. A product name is a signifier with a vendor behind it, so it is "
            "catalogued with its owner rather than treated as a neutral object."
        ),
    ),
    "WORK_OF_ART": CategoryPolicy(
        label="WORK_OF_ART",
        treatment="catalogue",
        meaning="A named creative or intellectual work.",
        examples=("The Singularity Is Near", "The Stack"),
        note=(
            "Ideological and scientific source texts matter most: they are the canon a speaker is citing, and "
            "citing a book is evidence of a tradition, not of agreement."
        ),
    ),
    "EVENT": CategoryPolicy(
        label="EVENT",
        treatment="timeline",
        meaning="A named happening: a protest, a hearing, an incident, a conference.",
        examples=("an anti-AI protest", "an AI incident", "a parliamentary hearing"),
        note=(
            "An event is only usable with a DATE (for the timeline) and, where it has one, a LOCATION (for the "
            "map). An undated event is a mention; it does not enter the timeline."
        ),
    ),
    "LAW": CategoryPolicy(
        label="LAW",
        treatment="catalogue",
        meaning="A named legal instrument: a regulation, a directive, a statute.",
        examples=("EU AI Act", "GDPR"),
        note="AI legislation is the clearest case of a signifier whose meaning is fought over in public.",
    ),
    "LANGUAGE": CategoryPolicy(
        label="LANGUAGE",
        treatment="language_gate",
        meaning="A named language.",
        note=(
            "Already decided upstream: AI26 keeps Finnish and English. EP24 is any language, and must be "
            "preprocessed as such — do not carry the AI26 filter into a legacy run."
        ),
    ),
    "DATE": CategoryPolicy(
        label="DATE",
        treatment="timeline",
        meaning="An absolute or relative date.",
        note="Required for every EVENT that enters the timeline.",
    ),
    "TIME": CategoryPolicy(
        label="TIME",
        treatment="timeline",
        meaning="A time of day or a duration.",
        note="Useful with DATE for a timeline entry; a bare time is not a date.",
    ),
    # Extracted and deliberately unused: counting money and percentages is a different study.
    "PERCENT": CategoryPolicy(
        "PERCENT",
        "ignore",
        "A percentage.",
        note="Statistics, not discourse, unless a statistics round is designed.",
    ),
    "MONEY": CategoryPolicy("MONEY", "ignore", "A monetary amount."),
    "QUANTITY": CategoryPolicy("QUANTITY", "ignore", "A measured quantity."),
    "CARDINAL": CategoryPolicy("CARDINAL", "ignore", "A number written as a cardinal."),
    "ORDINAL": CategoryPolicy("ORDINAL", "ignore", "A number written as an ordinal."),
}

#: Categories this project does not expect and does not act on. Named so the test can fail on a new one
#: being silently ignored: a spaCy upgrade that adds a category should reach a human, not the bit bucket.
IGNORED_BUT_KNOWN = frozenset({"PERCENT", "MONEY", "QUANTITY", "CARDINAL", "ORDINAL"})


class UnknownCategoryError(ValueError):
    """Raised when a mention carries a label no policy covers."""


def policy_for(label: str) -> CategoryPolicy:
    """Return the policy for a spaCy label, or fail loudly."""
    try:
        return ENTITY_POLICY[label.upper()]
    except KeyError as exc:  # pragma: no cover - the message is the point
        raise UnknownCategoryError(
            f"no entity policy for {label!r}; add one to ENTITY_POLICY before the pipeline can use it"
        ) from exc


# --------------------------------------------------------------------------------------------------
# Persons: the roster decides the name, and the absence of a match is not a verdict
# --------------------------------------------------------------------------------------------------


def anonymise(surface: str) -> str:
    """A stable pseudonym for a grassroots person.

    Stable so that the same speaker is recognisable across records; opaque so the name is not recoverable
    from the corpus. Ten hex characters of SHA-256, matching the public-demo pseudonymisation so the two
    layers cannot disagree about who is anonymous.
    """
    return "anon:" + hashlib.sha256(surface.strip().casefold().encode("utf-8")).hexdigest()[:10]


@dataclass(frozen=True)
class PersonDisposition:
    """What happened to one person mention, and why."""

    surface: str
    disposition: Literal["public_role", "grassroots", "unresolved_ambiguous"]
    rendered: str
    basis: str

    def __str__(self) -> str:  # pragma: no cover - convenience
        return f"{self.rendered} ({self.disposition}: {self.basis})"


def person_disposition(
    surface: str,
    approved: Iterable[str],
    *,
    ambiguous: bool = False,
) -> PersonDisposition:
    """Decide whether a person mention keeps its name.

    ``approved`` holds the names of actors in a public role. A match — casefolded and stripped — keeps the
    name. Anything else is grassroots and anonymised. ``ambiguous`` marks the case where the matcher found
    more than one plausible identity: that is *not* grassroots, it is unresolved, and it is anonymised too,
    because publishing a guess is worse than publishing a pseudonym.
    """
    needle = surface.strip().casefold()
    for name in approved:
        if name.strip().casefold() == needle:
            return PersonDisposition(surface, "public_role", surface, "exact roster match")
    if ambiguous:
        return PersonDisposition(
            surface, "unresolved_ambiguous", anonymise(surface), "several plausible identities"
        )
    return PersonDisposition(
        surface, "grassroots", anonymise(surface), "not in the approved roster"
    )


# --------------------------------------------------------------------------------------------------
# Topics: a label is a candidate signifier, never a role
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class TopicSignifierCandidate:
    """A topic label offered to Stage 2 as a candidate signifier.

    Named to keep it distinct from :class:`multimodality.stage1_description.SignifierCandidate`, which codes
    a form found in the material (``form``, ``codebook_id``). This one is a *label from a topic detector*,
    and the difference is the whole point: one is observed in the video, the other is inferred upstream.

    ``role`` is deliberately always empty here. A topic detector can say that a text is about immigration; it
    cannot say that "immigration" functions as an empty signifier in a chain, because that is a claim about
    how meaning is organised, and it requires evidence from the material.
    """

    label: str
    topic_id: str
    score: float
    role: None = field(default=None, init=False)
    role_basis: str = field(default="not_assigned_by_topic_detection", init=False)

    def as_prompt_line(self) -> str:
        return (
            f"- {self.label} (topic_id={self.topic_id}, score={self.score:.2f}) — role: unassigned"
        )


#: Topics whose political role is contested in the Finnish material, kept as a starting vocabulary rather
#: than as an ontology. A label absent from here is still a candidate; it simply has no prior.
CONTEXTED_TOPICS: Mapping[str, str] = {
    "immigration": "a signifier whose chain usually links security, welfare and national identity",
    "climate change": "a signifier that can be chained to economy, security or justice",
    "populism": "usually an actor's label for an opponent, not a self-description",
    "ukraine war": "a security signifier that can absorb sovereignty and defence demands",
    "gaza conflict": "a signifier where humanitarian and geopolitical chains compete",
}


def signifier_candidates(topics: Sequence[object]) -> list[TopicSignifierCandidate]:
    """Turn legacy topic records into candidates Stage 2 can accept or refuse.

    Accepts anything with ``label``, ``topic_id`` and ``score`` — the Stage 0 ``TopicRecord`` and the legacy
    EP24 topic rows both qualify, which is the point of the bridge.
    """
    candidates: list[TopicSignifierCandidate] = []
    for topic in topics:
        label = str(getattr(topic, "label", "") or "").strip()
        if not label:
            continue
        candidates.append(
            TopicSignifierCandidate(
                label=label,
                topic_id=str(getattr(topic, "topic_id", "") or ""),
                score=float(getattr(topic, "score", 0.0) or 0.0),
            )
        )
    return candidates


# --------------------------------------------------------------------------------------------------
# Entities: rendering the Stage 0 result into the prompt
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class RenderedMention:
    label: str
    text: str
    treatment: Treatment
    detail: str = ""


def render_stage0_entities(
    mentions: Iterable[object],
    *,
    approved_persons: Iterable[str] = (),
) -> str:
    """Render Stage 0's spaCy mentions as a prompt block, with the policy applied.

    The block is what makes the prompt able to say "these are the persons we can name, these are anonymous".
    Without it the model re-derives entities from the transcript and invents the roster decision.
    """
    by_label: dict[str, list[str]] = {}
    for mention in mentions:
        label = str(
            getattr(mention, "native_label", "") or getattr(mention, "label", "") or ""
        ).upper()
        text = str(getattr(mention, "surface", "") or "").strip()
        if not label or not text:
            continue
        try:
            policy = policy_for(label)
        except UnknownCategoryError:
            # An unknown label is reported in the block rather than dropped: the prompt should see that the
            # extractor produced something the pipeline has no policy for.
            by_label.setdefault("UNMAPPED", []).append(f"{text} [{label}]")
            continue
        if policy.treatment == "match_and_anonymise":
            rendered = person_disposition(text, approved_persons).rendered
            by_label.setdefault(label, []).append(rendered)
        elif policy.treatment == "ignore":
            continue
        else:
            by_label.setdefault(label, []).append(text)

    if not by_label:
        return ""

    lines = ["## Entities extracted upstream (Stage 0, spaCy)", ""]
    order = [
        "PERSON",
        "ORG",
        "NORP",
        "GPE",
        "LOC",
        "FAC",
        "EVENT",
        "PRODUCT",
        "WORK_OF_ART",
        "LAW",
        "DATE",
        "TIME",
    ]
    for label in order + [key for key in by_label if key not in order]:
        if label not in by_label:
            continue
        policy = ENTITY_POLICY.get(label)
        treatment = policy.treatment if policy else "unmapped"
        unique = list(dict.fromkeys(by_label[label]))
        lines.append(f"- **{label}** ({treatment}): " + "; ".join(unique))
    lines.append("")
    lines.append(
        "Treat these as the extractor's output, not as ground truth: `anon:` identifiers are already "
        "anonymised persons, and a name absent from this list must not be added from memory."
    )
    return "\n".join(lines)


# --------------------------------------------------------------------------------------------------
# Sentiment: the unit is the target
# --------------------------------------------------------------------------------------------------


def sentiment_problems(sentiment: object, known_target_ids: Iterable[str] = ()) -> list[str]:
    """Check a Stage 1 ``TargetedSentiment`` against the rule that makes it an observation.

    The record class already lives in :mod:`multimodality.stage1_nlp` (#866), so this does not define a
    second one: it states the three conditions that class cannot express as types — a target the pipeline
    knows, a located evidence span, and a justification that says what carries the evaluation.
    """
    problems: list[str] = []
    target = str(getattr(sentiment, "target_id", "") or "").strip()
    if not target:
        problems.append("a sentiment without a target is a mood, not an observation")
    else:
        known = {str(item) for item in known_target_ids}
        if known and target not in known:
            problems.append(
                f"target {target!r} is not an entity or signifier the pipeline knows; "
                "resolve it first rather than reporting an evaluation of an unidentified thing"
            )
    # ``stage1_nlp.TargetedSentiment`` inherits ``Located``, whose evidence is ``evidence_ids``. Read both
    # shapes so a legacy row carrying a bare span string is not called unevidenced.
    evidence = (
        getattr(sentiment, "evidence_ids", None)
        or getattr(sentiment, "evidence", None)
        or getattr(sentiment, "spans", None)
    )
    if not evidence:
        problems.append("a sentiment without an evidence span cannot be checked")
    if len(str(getattr(sentiment, "justification", "") or "").strip()) < 10:
        problems.append("the justification has to say what in the material carries the evaluation")
    return problems


#: How to read a legacy EP24 sentiment row, which was one polarity per document with no target.
LEGACY_SENTIMENT_NOTE = (
    "Legacy EP24 sentiment is document-level and untargeted. It is retained as a descriptive attribute of "
    "the document and must never be reported as a political evaluation: 'negative' about a text is not "
    "'negative about the EU'. Converting it into targeted sentiment requires a target, which the legacy "
    "pipeline did not capture."
)
