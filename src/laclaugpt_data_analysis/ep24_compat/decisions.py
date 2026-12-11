"""The five decisions the owner took on 2026-12-10, as data and as rules (#866, #228).

These are not preferences to be re-derived by the next agent. Each one settles a question the review-only
contract could not answer, and each is written here in the form the code must obey:

1. **The legacy workbook is an approved roster.** A person may carry a canonical id and a display name when
   the identity comes from that workbook — with the roster named on the record, never implied.
2. **Party conflicts are resolved by country and/or European Parliament group.** Three known conflicts
   (Finnish SDP naming split, French socialist split, Irish `IndependentS 4 Change` typo) are fixtures here;
   a conflict that neither dimension separates stays ambiguous.
3. **Floating-signifier candidacy stays fuzzy and qualitative — and is not inferred.** The core floating and
   empty signifiers are predetermined in the codebooks. A role therefore comes from a codebook entry or it
   does not exist; no model may assign one.
4. **Three vocabularies, three sources.** *Affect* is the core Laclauian term; *sentiment* is what sentiment
   analysis measures; *emotion* is sometimes used in multimodal social semiotics. They are never interchanged,
   and the pipeline runs without waiting for them to be reconciled.
5. **The paper's themes are the theme vocabulary for now.** 122 themes from the workbook against the paper's
   127; the five-label discrepancy is recorded, not smoothed over.

Everything here is review-only and imported by nothing that runs in production.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence

DECISION_DATE = "2026-12-10"
OWNER = "Tomi Toivio"

# --------------------------------------------------------------------------- 1. the roster


@dataclass(frozen=True)
class ApprovedRoster:
    """A registry the owner has authorised for person identity."""

    roster_id: str
    description: str
    #: What the roster is allowed to establish, in the owner's words.
    establishes: str


LEGACY_WORKBOOK = ApprovedRoster(
    roster_id="legacy_workbook",
    description="The legacy EP24 workbook (entities.xlsx, persons.xlsx) after normalisation (LaclauGPT-Private#232).",
    establishes="party and country of every person, and therefore the identity of recognised public figures",
)

APPROVED_ROSTERS: dict[str, ApprovedRoster] = {LEGACY_WORKBOOK.roster_id: LEGACY_WORKBOOK}


def roster_or_refuse(roster_id: str) -> ApprovedRoster:
    """An identity without a named, approved roster is not an identity."""
    try:
        return APPROVED_ROSTERS[roster_id]
    except KeyError:
        raise ValueError(
            f"roster {roster_id!r} is not approved; approved: {sorted(APPROVED_ROSTERS)}"
        ) from None


# --------------------------------------------------------------------------- 2. party conflicts

PartyRef = dict[str, str]  # {"name": ..., "country": ..., "ep_group": ...}


@dataclass(frozen=True)
class PartyResolution:
    chosen: PartyRef | None
    reason: str
    used: tuple[str, ...] = ()

    @property
    def resolved(self) -> bool:
        return self.chosen is not None


def resolve_party_conflict(
    candidates: Sequence[PartyRef], *, country: str | None = None, ep_group: str | None = None
) -> PartyResolution:
    """Pick the party that the country and/or the European Parliament group identifies.

    The owner's rule, in order: a country match separates national parties that share a name; where two
    candidates share a country, the EP group separates them; where neither dimension separates them the
    conflict stays unresolved — a wrong party silently moves every mention under it.
    """
    if not candidates:
        return PartyResolution(None, "no candidate parties")
    if len(candidates) == 1:
        return PartyResolution(candidates[0], "single candidate")

    pool = list(candidates)
    if country:
        narrowed = [c for c in pool if c.get("country", "").casefold() == country.casefold()]
        if len(narrowed) == 1:
            return PartyResolution(narrowed[0], f"country={country}", ("country",))
        if not narrowed:
            return PartyResolution(None, f"no candidate belongs to country={country}", ("country",))
        pool = narrowed
        used: tuple[str, ...] = ("country",)
    else:
        used = ()

    if ep_group:
        narrowed = [c for c in pool if c.get("ep_group", "").casefold() == ep_group.casefold()]
        if len(narrowed) == 1:
            return PartyResolution(narrowed[0], f"ep_group={ep_group}", used + ("ep_group",))
        if not narrowed:
            return PartyResolution(
                None, f"no candidate belongs to ep_group={ep_group}", used + ("ep_group",)
            )
        pool = narrowed
        used = used + ("ep_group",)

    if len(pool) == 1:
        return PartyResolution(pool[0], "separated by the available dimension", used)
    return PartyResolution(
        None,
        f"{len(pool)} candidates remain after country and EP group; the conflict is not resolvable here",
        used,
    )


#: The three conflicts the owner named, as fixtures for the rule above.
KNOWN_PARTY_CONFLICTS: tuple[dict[str, object], ...] = (
    {
        "case": "finnish_sdp_naming_split",
        "candidates": (
            {"name": "Suomen Sosialidemokraattinen Puolue", "country": "FI", "ep_group": "S&D"},
            {"name": "SDP", "country": "FI", "ep_group": "S&D"},
        ),
        "country": "FI",
        "ep_group": "S&D",
        "expected": "unresolved_same_party_two_names",
    },
    {
        "case": "french_socialist_split",
        "candidates": (
            {"name": "Parti Socialiste", "country": "FR", "ep_group": "S&D"},
            {"name": "Place Publique", "country": "FR", "ep_group": "S&D"},
        ),
        "country": "FR",
        "ep_group": "S&D",
        "expected": "unresolved_two_distinct_parties",
    },
    {
        "case": "irish_independents_typo",
        "candidates": (
            {"name": "Independents 4 Change", "country": "IE", "ep_group": "GUE/NGL"},
            {"name": "IndependentS 4 Change", "country": "IE", "ep_group": "GUE/NGL"},
        ),
        "country": "IE",
        "ep_group": "GUE/NGL",
        "expected": "unresolved_spelling_variant",
    },
)

#: What the owner's rule must do with each case, stated so the fixture cannot be read as a success.
CONFLICT_EXPECTATIONS = {
    "finnish_sdp_naming_split": "two names for one party: keep both forms as aliases of one entity, do not choose between them",
    "french_socialist_split": "two distinct parties: authority belongs to country + EP group, and neither separates them",
    "irish_independents_typo": "a spelling variant: the typo is an alias, not a second party",
}


# --------------------------------------------------------------------------- 3. signifier roles

ROLES = ("empty", "floating", "nodal")
ROLE_SOURCE = Literal["codebook_entry", "manual_reviewer"]


@dataclass(frozen=True)
class SignifierRole:
    """A theoretical role is a codebook fact or a reviewer's decision — never a model's guess."""

    role: str
    source: str
    basis: str

    def __post_init__(self) -> None:
        if self.role not in ROLES:
            raise ValueError(f"role must be one of {ROLES}")
        if self.source not in ("codebook_entry", "manual_reviewer"):
            raise ValueError(
                "a signifier role comes from a codebook entry or a manual reviewer; "
                f"{self.source!r} is not a permitted source"
            )
        if not self.basis.strip():
            raise ValueError("a role must state its basis")


#: Owner's wording, kept because it decides what the code may and may not do.
SIGNIFIER_ROLE_POLICY = (
    "Floating-signifier candidacy stays fuzzy and qualitative for the time being: the core floating and "
    "empty signifiers are predetermined in the codebooks. No model assigns a role; a role exists only as a "
    "codebook entry or a reviewer's decision with a stated basis."
)


# --------------------------------------------------------------------------- 4. vocabulary


@dataclass(frozen=True)
class Term:
    name: str
    source: str
    used_for: str
    not_used_for: str


VOCABULARY: dict[str, Term] = {
    "affect": Term(
        name="affect",
        source="core Laclauian methodology (HSS; On Populist Reason)",
        used_for="the affective loading through which a signifier acquires political force",
        not_used_for="a sentiment score; an author's emotion",
    ),
    "sentiment": Term(
        name="sentiment",
        source="sentiment analysis (targeted polarity, e.g. NewsSentiment)",
        used_for="the polarity a text expresses towards a named target",
        not_used_for="Laclauian affect; a person's emotional state",
    ),
    "emotion": Term(
        name="emotion",
        source="multimodal social semiotics",
        used_for="what a participant displays in an artefact, recorded as a cue",
        not_used_for="a Laclauian category; a document-level score",
    ),
}

VOCABULARY_POLICY = (
    "Core Laclau methodology uses affect; sentiment comes from sentiment analysis; emotion is sometimes used "
    "in multimodal social semiotics. Keep the three fields separate and run without waiting for them to be "
    "reconciled — the empirical work decides the overlap later."
)


def check_vocabulary(field: str, term: str) -> None:
    """Refuse to label a field with the wrong vocabulary."""
    if field not in VOCABULARY:
        raise ValueError(f"unknown vocabulary field {field!r}")
    if term != field:
        raise ValueError(
            f"{field!r} may only carry {field!r}, not {term!r}: {VOCABULARY[field].not_used_for}"
        )


# --------------------------------------------------------------------------- 5. themes

THEME_VOCABULARY = {
    "id": "paper_themes_v1",
    "source": "Palonen et al. (2026), Anali 23(1), themes derived from themes.xlsx",
    "labels": 122,
    "paper_reports": 127,
    "discrepancy": (
        "The workbook collapses to 122 labels; the paper reports 127. The five-label gap is recorded as an "
        "open discrepancy and not smoothed over until the paper's own list is reconciled."
    ),
    "owner_decision": f"{DECISION_DATE}: use the paper's themes for the time being.",
}


def theme_id(label: str) -> str:
    """A paper theme id, so a theme is never a bare string that means whatever the last run thought."""
    cleaned = " ".join(label.strip().split()).casefold()
    if not cleaned:
        raise ValueError("a theme needs a label")
    return f"paper.theme.{cleaned.replace(' ', '_')}"
