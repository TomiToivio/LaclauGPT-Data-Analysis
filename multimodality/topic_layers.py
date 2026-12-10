"""Three vocabularies that must not be merged: ManifestoBERTa codes, LLM topics, and signifiers (#866).

The project uses the word "topic" for three different objects, and the collision is not cosmetic:

* a **ManifestoBERTa code** is a position in someone else's closed vocabulary. It exists so that our
  material can be compared with the manifesto literature, and it says nothing about how a signifier
  functions in *our* discourse.
* an **LLM topic** is a label a model produced. It may coincide with a manifesto code, with an approved
  signifier, with both, or with neither — and the interesting cases are the last two.
* a **signifier** is a Saussurean unit occurring in the material. Only signifiers can be *tested* as empty
  or floating; the other two are comparison instruments.

Collapsing them would let a classifier's code silently become a theoretical claim, which is exactly the
error the project exists to prevent. So they are three types with three provenances, and the join between
them is recorded as a match with a kind and a score, never as an identity.

The same discipline applies to the three output products Tomi asked for — graph, timeline, map. They are
projections of one extraction, computed deterministically, not three more things for a model to invent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Iterable, Literal, Mapping, Sequence

from .legacy_nlp_bridge import person_disposition

#: How a match was made. ``none`` is a result, not a failure: an unmatched topic is information.
MatchKind = Literal["exact", "alias", "fuzzy", "none"]

#: A signifier's candidate role. Nothing here is assigned by a classifier; it is a proposal for review.
RoleCandidate = Literal["empty", "floating", "nodal", "none"]


# --------------------------------------------------------------------------------------------------
# Layer 1: ManifestoBERTa
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ManifestoTopic:
    """A code from the Manifesto Project vocabulary, as a *comparison instrument*.

    ``model`` and ``vocabulary_version`` travel with the record because a code is only meaningful with the
    model that produced it: 56-policy-topic checkpoints from 2023 and 2024 are different instruments, and a
    comparison table that mixes them is not a comparison.
    """

    code: str
    label_en: str
    score: float
    model: str
    vocabulary_version: str
    evidence_ids: tuple[str, ...] = ()

    role: None = field(default=None, init=False)
    role_basis: str = field(default="manifesto_code_is_not_a_discursive_role", init=False)

    def as_prompt_line(self) -> str:
        return (
            f"- manifesto code {self.code} ({self.label_en}), score {self.score:.2f}, "
            f"model {self.model} — comparison only, no role"
        )


# --------------------------------------------------------------------------------------------------
# Layer 2: LLM topics
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class LLMTopic:
    """A topic label a language model produced from the material."""

    label: str
    matched_signifier_id: str | None = None
    matched_manifesto_code: str | None = None
    match_kind: MatchKind = "none"
    match_score: float = 0.0
    evidence_ids: tuple[str, ...] = ()

    def as_prompt_line(self) -> str:
        if self.matched_signifier_id:
            return (
                f"- {self.label} → signifier {self.matched_signifier_id} "
                f"({self.match_kind}, {self.match_score:.2f}) — role still unassigned"
            )
        return f"- {self.label} — no approved signifier; keep it as an open label"


# --------------------------------------------------------------------------------------------------
# Layer 3: Signifiers
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Signifier:
    """A Saussurean signifier occurring in the material, with a *candidate* role for review.

    ``approved_id`` is the entry in the codebook's signifier list this form was matched to, when there is
    one. An unapproved signifier is not an error — it is how the list grows — but it cannot be reported as
    an empty signifier until a researcher adds it.
    """

    form: str
    form_kind: Literal["source_words", "nonverbal_description"]
    approved_id: str | None = None
    role_candidate: RoleCandidate = "none"
    match_kind: MatchKind = "none"
    match_score: float = 0.0
    evidence_ids: tuple[str, ...] = ()

    def as_prompt_line(self) -> str:
        if self.approved_id:
            return (
                f"- “{self.form}” → signifier {self.approved_id} ({self.match_kind}, "
                f"{self.match_score:.2f}); role candidate: {self.role_candidate}"
            )
        return f"- “{self.form}” — not in the approved list; candidate for addition, no role"


# --------------------------------------------------------------------------------------------------
# Matching
# --------------------------------------------------------------------------------------------------

#: Above this a form is offered as a fuzzy match; below it, ``none``. Chosen high on purpose: a wrong
#: match silently attributes one actor's discourse to another, and a missed match costs a review, not a lie.
FUZZY_THRESHOLD = 0.86


def _normalise_form(text: str) -> str:
    return " ".join(text.casefold().split())


def match_signifier(
    form: str,
    approved: Mapping[str, Sequence[str]],
    *,
    threshold: float = FUZZY_THRESHOLD,
) -> tuple[str | None, MatchKind, float]:
    """Match a form against ``{signifier_id: [surface forms]}``.

    Exact and alias matches are decided by string equality on normalised forms; anything else has to clear
    ``threshold`` to be offered. The return value is a proposal — the caller records it, a researcher
    accepts it.
    """
    needle = _normalise_form(form)
    if not needle:
        return None, "none", 0.0
    best: tuple[str | None, MatchKind, float] = (None, "none", 0.0)
    for signifier_id, forms in approved.items():
        for index, candidate in enumerate(forms):
            normalised = _normalise_form(candidate)
            if not normalised:
                continue
            if normalised == needle:
                return signifier_id, ("exact" if index == 0 else "alias"), 1.0
            score = SequenceMatcher(None, needle, normalised).ratio()
            if score > best[2]:
                best = (signifier_id, "fuzzy", score)
    if best[2] >= threshold:
        return best
    return None, "none", round(best[2], 4)


def enrich_topic(
    label: str,
    approved_signifiers: Mapping[str, Sequence[str]],
    manifesto_codes: Mapping[str, str] | None = None,
    *,
    evidence_ids: Iterable[str] = (),
) -> LLMTopic:
    """Attach the two possible matches to an LLM topic, or record that it has none."""
    signifier_id, kind, score = match_signifier(label, approved_signifiers)
    code = None
    if manifesto_codes:
        haystack = _normalise_form(label)
        for candidate_code, candidate_label in manifesto_codes.items():
            if _normalise_form(candidate_label) == haystack:
                code = candidate_code
                break
    return LLMTopic(
        label=label,
        matched_signifier_id=signifier_id,
        matched_manifesto_code=code,
        match_kind=kind,
        match_score=score,
        evidence_ids=tuple(evidence_ids),
    )


# --------------------------------------------------------------------------------------------------
# Hashtags: both a topic and a signifier candidate, and neither by default
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class HashtagCandidate:
    """A hashtag from the material, with both readings recorded and neither asserted.

    A hashtag is written text an actor chose, so it can work as a topic label and as a signifier form. What
    it cannot do is decide which. The approved lists are maintained in the codebook, which is the point of
    keeping them there rather than in this module.
    """

    text: str
    as_topic: LLMTopic | None = None
    as_signifier: Signifier | None = None

    def as_prompt_line(self) -> str:
        parts = [f"#{self.text.lstrip('#')}"]
        if self.as_topic and self.as_topic.matched_signifier_id:
            parts.append(f"topic→signifier {self.as_topic.matched_signifier_id}")
        if self.as_signifier and self.as_signifier.approved_id:
            parts.append(f"signifier {self.as_signifier.approved_id}")
        if len(parts) == 1:
            parts.append("unapproved: candidate only")
        return "- " + "; ".join(parts)


def hashtag_candidates(
    hashtags: Iterable[str],
    approved_signifiers: Mapping[str, Sequence[str]],
    *,
    approved_hashtags: Mapping[str, Sequence[str]] | None = None,
) -> list[HashtagCandidate]:
    """Read hashtags through both vocabularies without merging them."""
    approved = approved_hashtags if approved_hashtags is not None else approved_signifiers
    out: list[HashtagCandidate] = []
    for raw in hashtags:
        text = raw.strip().lstrip("#")
        if not text:
            continue
        topic = enrich_topic(text, approved)
        signifier_id, kind, score = match_signifier(text, approved)
        signifier = Signifier(
            form=text,
            form_kind="source_words",
            approved_id=signifier_id,
            match_kind=kind,
            match_score=score,
        )
        out.append(HashtagCandidate(text=text, as_topic=topic, as_signifier=signifier))
    return out


# --------------------------------------------------------------------------------------------------
# The author: actor, entity, and a person whose arena decides the name
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class AuthorFacts:
    """What the metadata says about who posted, and what may be published about them."""

    handle: str
    rendered: str
    disposition: Literal["public_role", "grassroots", "unresolved_ambiguous"]
    actor_kind: Literal["person", "organization", "unknown"]
    basis: str

    def as_prompt_line(self) -> str:
        return f"- author {self.rendered} ({self.actor_kind}; {self.disposition}: {self.basis})"


def author_facts(
    handle: str,
    approved_persons: Iterable[str],
    *,
    organization: bool = False,
    ambiguous: bool = False,
) -> AuthorFacts:
    """The author is an Actor, an Entity and possibly a Person — and the arena decides the name.

    An account handle that belongs to an organisation is an ``organization`` actor, not a person; that is
    the difference between "Kokoomus posted" and "somebody at Kokoomus posted", and a dataset that conflates
    them cannot answer who spoke.
    """
    if organization:
        return AuthorFacts(
            handle=handle,
            rendered=handle,
            disposition="public_role",
            actor_kind="organization",
            basis="account is an organisation's own channel",
        )
    decision = person_disposition(handle, approved_persons, ambiguous=ambiguous)
    return AuthorFacts(
        handle=handle,
        rendered=decision.rendered,
        disposition=decision.disposition,
        actor_kind="person",
        basis=decision.basis,
    )


# --------------------------------------------------------------------------------------------------
# Metadata as an enrichment source, not as truth
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class MetadataFacts:
    """The facts a platform gives us for free, and their standing.

    Platform metadata is a *source's* assertion: an upload date, a tagged place, a declared author. It is
    better than nothing and worse than evidence, so each fact carries where it came from and every conflict
    with the NLP layers is recorded rather than resolved.
    """

    published_at: str = ""
    location_name: str = ""
    latitude: float | None = None
    longitude: float | None = None
    author_handle: str = ""
    hashtags: tuple[str, ...] = ()
    platform_entities: tuple[str, ...] = ()

    def dated(self) -> bool:
        return bool(self.published_at.strip())

    def located(self) -> bool:
        return self.latitude is not None and self.longitude is not None


# --------------------------------------------------------------------------------------------------
# Three products from one extraction
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class GraphTriple:
    """Subject → predicate → object, the graph product in its most basic form."""

    subject: str
    predicate: str
    object: str
    evidence_ids: tuple[str, ...] = ()

    def as_rdf_like(self) -> tuple[str, str, str]:
        return (self.subject, self.predicate, self.object)


@dataclass(frozen=True)
class TimelineEntry:
    """A dated entry. An entry without a date is not a timeline entry."""

    date: str
    label: str
    entity_ids: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()

    def validate(self) -> list[str]:
        return (
            []
            if self.date.strip()
            else ["a timeline entry without a date is a mention, not an entry"]
        )


@dataclass(frozen=True)
class MapPoint:
    """A geocoded location. Coordinates are required; a place name alone is a label, not a point."""

    label: str
    latitude: float
    longitude: float
    place_kind: str = ""
    evidence_ids: tuple[str, ...] = ()


def project_graph(
    *,
    author: AuthorFacts,
    post_id: str,
    entities: Iterable[tuple[str, str]] = (),
    signifiers: Iterable[Signifier] = (),
) -> list[GraphTriple]:
    """The most basic network: author → post, plus the entity and signifier links that already exist.

    Deliberately shallow. A graph that adds inferred relations here would make every later analysis inherit
    an inference nobody reviewed.
    """
    triples = [GraphTriple(subject=author.rendered, predicate="posted", object=post_id)]
    triples.extend(
        GraphTriple(subject=post_id, predicate=f"mentions_{kind}", object=value)
        for kind, value in entities
        if value
    )
    triples.extend(
        GraphTriple(
            subject=post_id,
            predicate="uses_signifier",
            object=signifier.approved_id or signifier.form,
            evidence_ids=signifier.evidence_ids,
        )
        for signifier in signifiers
    )
    return triples


def project_timeline(
    metadata: MetadataFacts, *, label: str, entity_ids: Iterable[str] = ()
) -> TimelineEntry | None:
    """A post's publication date makes it a timeline entry; no date means no entry."""
    if not metadata.dated():
        return None
    return TimelineEntry(date=metadata.published_at, label=label, entity_ids=tuple(entity_ids))


def project_map(metadata: MetadataFacts, *, label: str) -> MapPoint | None:
    """Only a coordinate pair produces a map point: a place name would need a geocoder, which is elsewhere."""
    if metadata.latitude is None or metadata.longitude is None:
        return None
    return MapPoint(
        label=metadata.location_name or label,
        latitude=float(metadata.latitude),
        longitude=float(metadata.longitude),
    )


def projection_report(
    *, graph: Sequence[GraphTriple], timeline: TimelineEntry | None, point: MapPoint | None
) -> dict[str, object]:
    """What the extraction can and cannot become, stated rather than silently dropped."""
    missing: list[str] = []
    if timeline is None:
        missing.append("no publication date: the post cannot enter a timeline")
    if point is None:
        missing.append("no coordinates: the post cannot enter a map without geocoding")
    return {
        "graph_triples": len(graph),
        "timeline_entry": timeline is not None,
        "map_point": point is not None,
        "missing": missing,
    }
