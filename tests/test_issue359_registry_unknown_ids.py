"""The real resolver's behaviour for unknown IDs and contradictory identities (#359).

The checklist asks for the *unknown IDs* synthetic case. The existing runner/resolver tests (from #929/#940)
drive an adapter against a **fake** registry, so they prove the adapter passes answers through — they do not
prove what the real `MergeRegistry` answers. These tests pin the real class:

* an alias absent from the registry abstains with status `unresolved` and invents no canonical id;
* an entry scoped to one country is *not* evidence for another country — scope is not a suggestion;
* two equally-specific, contradictory decisions surface as `review`, never as a silent winner;
* a higher revision supersedes a lower one; `superseded` entries never decide;
* a programmer error (unknown category) fails loudly instead of guessing;
* sentiment needs its polarity to agree before a settled decision.

Each of those is a place where identity resolution could quietly *merge* two people or *invent* an id, which
is worse than abstaining — and the abstention is the value the ontology layers require.

Fixtures are synthetic registry lines only; no corpus content and no real identifiers.
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.merge_registry import (
    MergeRegistry,
    RegistryEntry,
    RegistryUnavailable,
    registry_from_env,
)

SHA = "sha256:" + "b" * 64


def _entry(**kwargs) -> RegistryEntry:
    base = dict(
        category="entity",
        alias="Synthetic Person",
        canonical="",
        status="proposed",
        revision=1,
    )
    base.update(kwargs)
    return RegistryEntry(**base)


def _registry(*entries: RegistryEntry) -> MergeRegistry:
    return MergeRegistry(list(entries), sha256=SHA)


def test_an_unknown_alias_abstains_and_invents_no_canonical_id():
    result = _registry().resolve("entity", "Nobody In The Registry")
    assert result.status == "unresolved"
    assert result.canonical_label == "Nobody In The Registry"
    assert result.canonical_id == ""


def test_an_unknown_alias_stays_unresolved_under_any_scope_context():
    register = _registry()
    for stem in ("entity", "person", "theme", "topic"):
        result = register.resolve(stem, "Unknown", country="fi", language="fi", source="instagram")
        assert result.status == "unresolved"
        assert result.canonical_id == ""


def test_a_settled_alias_resolves_with_id_and_registry_revision():
    register = _registry(
        _entry(
            category="person",
            alias="Li Andersson",
            canonical="Li Andersson",
            status="approved",
            canonical_id="synthetic-id-1",
            country="fi",
            revision=3,
        )
    )
    result = register.resolve("person", "li andersson", country="fi")
    assert result.status == "approved"
    assert result.canonical_label == "Li Andersson"
    assert result.canonical_id == "synthetic-id-1"
    assert result.registry_sha256 == SHA


def test_a_scoped_entry_is_not_evidence_for_another_scope():
    register = _registry(_entry(canonical="Synthetic", status="approved", country="fi"))
    result = register.resolve("entity", "Synthetic Person", country="pt")
    assert result.status == "unresolved", (
        "a Finland-scoped entry must not decide a Portugal question"
    )


def test_a_contradiction_surfaces_as_review_not_a_silent_winner():
    register = _registry(
        _entry(canonical="Contact A", status="approved", canonical_id="id-a", revision=1),
        _entry(canonical="Contact B", status="approved", canonical_id="id-b", revision=1),
    )
    result = register.resolve("entity", "Synthetic Person")
    assert result.status == "review"
    assert result.canonical_id == ""


def test_the_higher_revision_wins_and_the_lower_one_is_history():
    register = _registry(
        _entry(canonical="Old Label", status="approved", canonical_id="id-old", revision=1),
        _entry(canonical="New Label", status="approved", canonical_id="id-new", revision=2),
    )
    result = register.resolve("entity", "Synthetic Person")
    assert result.status == "approved"
    assert result.canonical_label == "New Label"
    assert result.canonical_id == "id-new"


def test_superseded_entries_never_decide():
    register = _registry(
        _entry(canonical="Superseded Label", status="superseded", canonical_id="id-old", revision=1)
    )
    result = register.resolve("entity", "Synthetic Person")
    assert result.status == "unresolved"


def test_an_unknown_category_raises_instead_of_guessing():
    with pytest.raises(ValueError, match="unknown category"):
        _registry().resolve("party", "Synthetic Person")


def test_sentiment_requires_its_polarity_before_settling():
    register = _registry(
        _entry(
            alias="negatiivinen",
            category="sentiment",
            canonical="negative",
            status="approved",
            polarity="negative",
        )
    )
    assert register.resolve("sentiment", "negatiivinen", polarity="negative").status == "approved"
    assert register.resolve("sentiment", "negatiivinen", polarity="positive").status == "unresolved"


def test_latest_returns_none_for_unknown_and_contradictory_aliases():
    register = _registry()
    assert register.latest("entity", "Nobody") is None
    contradictory = _registry(
        _entry(canonical="A", status="approved", canonical_id="a", revision=1),
        _entry(canonical="B", status="approved", canonical_id="b", revision=1),
    )
    assert contradictory.latest("entity", "Synthetic Person") is None


def test_registry_load_fails_closed_on_checksum_mismatch(tmp_path):
    path = tmp_path / "registry.jsonl"
    path.write_text(
        '{"category": "entity", "alias": "X", "canonical": "Y", "status": "approved", "revision": 1}\n',
        encoding="utf-8",
    )
    environ = {
        "LACLAUGPT_MERGE_REGISTRY": str(path),
        "LACLAUGPT_MERGE_REGISTRY_SHA256": "sha256:" + "f" * 64,
    }
    with pytest.raises(RegistryUnavailable, match="checksum mismatch"):
        registry_from_env(environ)


def test_registry_load_rejects_an_empty_registry(tmp_path):
    path = tmp_path / "empty.jsonl"
    path.write_text("", encoding="utf-8")
    with pytest.raises(RegistryUnavailable, match="empty"):
        MergeRegistry.load(path)
