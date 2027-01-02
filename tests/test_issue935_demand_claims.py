"""Issue #935 — Stage 2 distinguishes democratic from popular demands, and says
whether a demand was met.

The locked Stage 2 model gains an optional `DemandClaim` on a demand candidate;
the active proposal surface and canonical projection carry `scope`,
`satisfaction`, `in_chain` and `addressee` only when the reading supplies them;
the #370 term map moves `democratic_demand` to fully carried and closes the
`popular_demand` gap.

No model is called and no network is touched: the locked schema and validator are
exercised directly, and the canonical projection runs through the existing
postprocess path with synthetic proposals.
"""

from __future__ import annotations

from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.stages.postprocess import postprocess_record
from laclaugpt_data_analysis.stages.proposals import DiscourseProposal, SummaryProposal

TEXT = (
    "The tenants' association demands that the council publish the rental "
    "contracts and freeze rent increases for two years."
)


def _record() -> CanonicalRecord:
    record = CanonicalRecord(source_url="https://example.org/rents")
    record.content.text = TEXT
    return record


def _proposal(demands: list[dict]) -> DiscourseProposal:
    return DiscourseProposal.model_validate({"demands": demands})


def test_demand_claim_not_decidable_round_trips_without_becoming_none():
    """Acceptance 1: explicit 'cannot tell' values survive a round trip."""
    import importlib.util
    import sys
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "discourse_theory" / "step_1_discourse_theory.py"
    spec = importlib.util.spec_from_file_location("step_1_discourse_theory", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    node = module.Candidate(
        id="d1",
        label="publish the contracts",
        kind="demand",
        interpretation="a demand",
        evidence_ids=["e1"],
        demand_claim=module.DemandClaim(
            scope="not_decidable",
            satisfaction="not_recorded",
            in_chain=False,
        ),
    )
    restored = module.Candidate.model_validate_json(node.model_dump_json())
    assert restored.demand_claim is not None
    assert restored.demand_claim.scope == "not_decidable"
    assert restored.demand_claim.satisfaction == "not_recorded"
    assert restored.demand_claim.in_chain is False


def test_demand_claim_observed_vs_claimed_source_round_trips():
    """The reported-vs-observed distinction survives a round trip and defaults to None."""
    import importlib.util
    import sys
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "discourse_theory" / "step_1_discourse_theory.py"
    spec = importlib.util.spec_from_file_location("step_1_discourse_theory", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    observed = module.Candidate(
        id="d1",
        label="freeze rents",
        kind="demand",
        interpretation="x",
        evidence_ids=["e1"],
        demand_claim=module.DemandClaim(
            scope="democratic",
            satisfaction="refused",
            satisfaction_source="observed",
            in_chain=False,
        ),
    )
    restored = module.Candidate.model_validate_json(observed.model_dump_json())
    assert restored.demand_claim.satisfaction_source == "observed"

    # Legacy absent source stays None — "never asked" is not collapsed into either value.
    legacy = module.Candidate(
        id="d2",
        label="fund the clinic",
        kind="demand",
        interpretation="x",
        evidence_ids=["e1"],
        demand_claim=module.DemandClaim(
            scope="democratic",
            satisfaction="pending",
            in_chain=False,
        ),
    )
    assert legacy.demand_claim.satisfaction_source is None


def test_demand_claim_rejected_on_a_non_demand_kind():
    """The claim is a demand property; a signifier must not carry one."""
    import importlib.util
    import sys
    from pathlib import Path

    import pydantic
    import pytest

    path = Path(__file__).resolve().parents[1] / "discourse_theory" / "step_1_discourse_theory.py"
    spec = importlib.util.spec_from_file_location("step_1_discourse_theory", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    with pytest.raises(pydantic.ValidationError):
        module.Candidate(
            id="s1",
            label="the people",
            kind="signifier",
            interpretation="a name",
            evidence_ids=["e1"],
            demand_claim=module.DemandClaim(
                scope="democratic", satisfaction="pending", in_chain=False
            ),
        )


def test_in_chain_and_demand_ids_disagreement_is_caught():
    """Acceptance 2: in_chain vs demand_ids disagreement downgrades the verdict.

    The demand list wins: where a demand declares in_chain=True but the chain
    list does not include it, the logic is marked insufficient_evidence rather
    than the reading silently overriding the chain.
    """
    import importlib.util
    import sys
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "discourse_theory" / "step_1_discourse_theory.py"
    spec = importlib.util.spec_from_file_location("step_1_discourse_theory", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    record = module.InputRecord.model_validate(
        {
            "source_id": "synthetic:demand-disagreement",
            "evidence": [
                {
                    "id": "e1",
                    "source_id": "synthetic:demand-disagreement",
                    "text": "Freeze rents.",
                    "locator": "t 0:01",
                    "kind": "source_text",
                }
            ],
        }
    )
    d_lonely = module.Candidate(
        id="d1",
        label="freeze rents",
        kind="demand",
        interpretation="a demand",
        evidence_ids=["e1"],
        demand_claim=module.DemandClaim(scope="popular", satisfaction="pending", in_chain=True),
    )
    # d1 is NOT in demand_ids: the reading claims it is in the chain, the list says it is not.
    analysis = module.DiscourseAnalysis(
        source_id="synthetic:demand-disagreement",
        nodes=[d_lonely],
        relations=[],
        signifier_roles=[],
        populist_logic=module.PopulistLogic(
            verdict="not_supported",
            explanation="synthetic",
            evidence_ids=["e1"],
            people_id=None,
            frontier_id=None,
            demand_ids=[],
        ),
        hegemonic_candidate=None,
        interpretation="synthetic",
        limitations=["synthetic"],
    )
    module.validate_analysis(record, analysis)
    assert analysis.populist_logic.verdict == "insufficient_evidence"
    assert "in_chain=True" in analysis.populist_logic.explanation


def test_canonical_demands_carry_scope_and_satisfaction_when_supplied():
    """Acceptance 3: analysis.demands items carry scope/satisfaction when the
    reading supplies them."""
    record = _record()
    proposal = _proposal(
        [
            {
                "label": "Publish the rental contracts",
                "evidence": [TEXT],
                "scope": "democratic",
                "satisfaction": "pending",
                "in_chain": False,
                "addressee": "the council",
            },
            {
                "label": "Freeze rent increases for two years",
                "evidence": [TEXT],
                "scope": "popular",
                "satisfaction": "refused",
                "in_chain": True,
                "addressee": "the council",
            },
        ]
    )
    result = postprocess_record(record, SummaryProposal(), proposal)

    by_label = {item.label: item for item in result.analysis.demands}
    assert by_label["Publish the rental contracts"].metadata["scope"] == "democratic"
    assert by_label["Publish the rental contracts"].metadata["satisfaction"] == "pending"
    assert by_label["Publish the rental contracts"].metadata["in_chain"] is False
    assert by_label["Publish the rental contracts"].metadata["addressee"] == "the council"
    assert by_label["Freeze rent increases for two years"].metadata["scope"] == "popular"
    assert by_label["Freeze rent increases for two years"].metadata["satisfaction"] == "refused"


def test_canonical_demands_carry_neither_key_when_not_supplied():
    """Acceptance 3: when the reading does not supply them, no key appears."""
    record = _record()
    proposal = _proposal(
        [
            {"label": "Publish the rental contracts", "evidence": [TEXT]},
        ]
    )
    result = postprocess_record(record, SummaryProposal(), proposal)
    demand = result.analysis.demands[0]
    assert "scope" not in demand.metadata
    assert "satisfaction" not in demand.metadata
    assert "in_chain" not in demand.metadata
    assert "addressee" not in demand.metadata
    # The explicit values are textual, not None: the model can say it could not tell.
    assert demand.metadata.get("corpus_validation_required") is False


def test_term_map_says_demands_are_fully_carried():
    """Acceptance 4: democratic_demand is fully_carried and popular_demand no
    longer declares a gap."""
    from phase2.glossary import field_map

    document = field_map.load_map()
    terms = {term["id"]: term for term in document["terms"]}
    assert terms["democratic_demand"]["status"] == "fully_carried"
    assert "gap" not in terms["democratic_demand"]
    assert terms["popular_demand"]["status"] == "fully_carried"
    assert "gap" not in terms["popular_demand"]
    assert field_map.check(document) == []


def test_ai26_invalid_satisfaction_is_not_silently_reinterpreted():
    """Synthetic #390 failure modes. Keep malformed JSON separate from enum errors."""
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError) as malformed:
        DiscourseProposal.model_validate_json('{"demands": [')
    assert malformed.value.errors()[0]["type"] == "json_invalid"

    with pytest.raises(ValidationError) as invalid:
        _proposal(
            [{"label": "rent freeze", "satisfaction": "unknown", "satisfaction_source": "unknown"}]
        )
    assert {error["loc"] for error in invalid.value.errors()} == {
        ("demands", 0, "satisfaction"),
        ("demands", 0, "satisfaction_source"),
    }
    demand = _proposal([{"label": "rent freeze", "satisfaction": "not_recorded"}]).demands[0]
    assert demand.satisfaction == "not_recorded"
    assert demand.satisfaction_source is None
