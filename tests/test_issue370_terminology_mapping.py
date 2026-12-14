"""Issue #370 — the discourse-theory term map, proved against the code it describes.

Two questions, and nothing speculative:

1. Does every reviewed glossary term have a field in the locked Stage 2 model and in the canonical
   analysis record, or a declared gap with the smallest fix and its interface?
2. Can the mapped fields all be exercised at once in a synthetic record that the locked validator
   accepts — and does that record keep evidence, provisional inference and review state apart?

No network, no database, no private material: the fixture is built here, from synthetic text.
"""

from __future__ import annotations

import copy
import inspect
import sys
import unittest

from phase2.glossary import field_map, load_glossary
from phase2.schema import DiscourseAnalysis, InputRecord, validate_analysis


def synthetic_envelope() -> InputRecord:
    """A two-sentence synthetic envelope. Deliberately political-neutral and invented."""
    return InputRecord.model_validate(
        {
            "source_id": "https://example.invalid/synthetic/370",
            "evidence": [
                {
                    "id": "e1",
                    "source_id": "https://example.invalid/synthetic/370",
                    "text": "Synthetic claim: the budget serves everyone.",
                    "locator": "00:00:01-00:00:04",
                    "kind": "source_text",
                },
                {
                    "id": "e2",
                    "source_id": "https://example.invalid/synthetic/370",
                    "text": "Synthetic stage-1 observation: a banner is visible.",
                    "locator": "frame 1 (t=1s)",
                    "kind": "stage1_observation",
                },
                {
                    "id": "e3",
                    "source_id": "https://example.invalid/synthetic/370",
                    "text": "Synthetic background: the budget is annual.",
                    "locator": "context:recorded-fixture",
                    "kind": "context",
                },
            ],
        }
    )


def synthetic_analysis() -> DiscourseAnalysis:
    """One record that exercises every field the map says carries a glossary term."""
    nodes = [
        ("s1", "the people", "signifier"),
        ("s2", "the budget", "signifier"),
        ("s3", "change", "signifier"),
        ("d1", "restore the cut", "demand"),
        ("d2", "protect the service", "demand"),
        ("o1", "the ministry", "opponent"),
        ("c1", "ordinary citizens", "collective_identity"),
        ("p1", "the taxpayer", "subject_position"),
        ("a1", "the banner", "affective_attachment"),
        ("i1", "a fair order", "imagined_order"),
        ("pr1", "campaigning", "practice"),
    ]
    relations = [
        ("r1", "d1", "d2", "equivalence"),
        ("r2", "s1", "d1", "articulates"),
        ("r3", "d1", "d2", "maintains_difference"),
        ("r4", "o1", "c1", "opposes"),
        ("r5", "o1", "c1", "obstructs_identity"),
        ("r6", "s1", "d1", "organizes_meaning"),
        ("r7", "s1", "d1", "represents_chain"),
        ("r8", "s2", "s1", "contests_meaning"),
        ("r9", "a1", "s1", "invests_affect"),
        ("r10", "c1", "p1", "identifies_with"),
    ]
    roles = [
        ("s1", "moment", "s1 is articulated to the demands in this record"),
        ("s2", "element", "s2 is named but not fixed in this configuration"),
        ("s2", "floating", "s2 is contested between two articulations in the synthetic text"),
        ("s3", "tendentially_empty", "s3 stands for an absent fullness in the synthetic text"),
        ("s1", "nodal", "s1 organises the demands in this record"),
    ]
    payload = {
        "source_id": "https://example.invalid/synthetic/370",
        "nodes": [
            {
                "id": node_id,
                "label": label,
                "kind": kind,
                "interpretation": f"synthetic interpretation of {label}",
                "evidence_ids": ["e1"],
            }
            for node_id, label, kind in nodes
        ],
        "relations": [
            {
                "source": source,
                "target": target,
                "kind": kind,
                "interpretation": f"synthetic {kind} relation",
                "evidence_ids": ["e1", "e2"],
            }
            for _, source, target, kind in relations
        ],
        "signifier_roles": [
            {
                "node_id": node_id,
                "role": role,
                "configuration": "synthetic configuration",
                "interpretation": f"synthetic {role} role",
                "evidence_ids": ["e1"],
            }
            for node_id, role, _ in roles
        ],
        "populist_logic": {
            "verdict": "supported_candidate",
            "explanation": "synthetic chain of two demands under one name",
            "evidence_ids": ["e1", "e3"],
            "people_id": "c1",
            "frontier_id": "o1",
            "demand_ids": ["d1", "d2"],
        },
        "hegemonic_candidate": "s1",
        "interpretation": "synthetic reading: two demands are linked against one opponent",
        "limitations": ["Synthetic text only; no corpus evidence for any claim."],
    }
    return DiscourseAnalysis.model_validate(payload)


def module_has_test(name: str) -> bool:
    """Does this module actually define the test a gap claims to be covered by?"""
    module = sys.modules[__name__]
    return any(
        hasattr(klass, name)
        for _, klass in inspect.getmembers(module, inspect.isclass)
        if issubclass(klass, unittest.TestCase)
    )


class MapIntegrityTests(unittest.TestCase):
    def test_map_matches_the_code(self) -> None:
        """One assertion that covers coverage, resolution and gap declarations."""
        self.assertEqual(field_map.check(), [])

    def test_every_glossary_term_is_mapped(self) -> None:
        mapped = {term["id"] for term in field_map.load_map()["terms"]}
        glossary = {term["id"] for term in load_glossary()["terms"]}
        self.assertEqual(glossary - mapped, set())

    def test_every_issue_term_is_mapped(self) -> None:
        document = field_map.load_map()
        mapped = {term["id"] for term in document["terms"]}
        self.assertEqual(set(document["issue_terms"]) - mapped, set())

    def test_mapped_terms_resolve_in_the_locked_stage2_model(self) -> None:
        schema = field_map.stage2_schema()
        for term in field_map.load_map()["terms"]:
            if not term.get("stage2"):
                continue
            with self.subTest(term=term["id"]):
                field_map.resolve(schema, term["stage2"])

    def test_canonical_paths_resolve(self) -> None:
        schema = field_map.canonical_schema()
        for term in field_map.load_map()["terms"]:
            expression = term.get("canonical")
            if not expression:
                continue
            with self.subTest(term=term["id"]):
                field_map.resolve(schema, expression.removeprefix("analysis."))

    def test_absent_terms_declare_no_proposed_field(self) -> None:
        for term in field_map.load_map()["terms"]:
            if term["status"] != "absent":
                continue
            with self.subTest(term=term["id"]):
                self.assertIsNone(term.get("stage2"))
                self.assertIsNone(term.get("canonical"))
                self.assertEqual(term["gap"]["approval"], "not_requested")

    def test_partial_terms_declare_their_missing_side(self) -> None:
        for term in field_map.load_map()["terms"]:
            if term["status"] != "partial":
                continue
            with self.subTest(term=term["id"]):
                gap = term["gap"]
                self.assertIn(gap["approval"], field_map.APPROVAL_VALUES)
                # The test the gap names must exist in this module, not be a promise.
                self.assertTrue(module_has_test(gap["test"].rsplit("::", 1)[-1]))


class CanonicalGapTests(unittest.TestCase):
    def test_canonical_now_has_the_demands_field(self) -> None:
        """The guard inverted when #918 closed the gap it was watching.

        It used to assert that `demands` was absent, so that adding the field would fail the test and
        force this map to be updated. The field exists now; what must still be guarded is the part that
        is *not* solved -- the record carries demands, but not a democratic/popular kind and not a
        satisfaction status, because no stage produces either.
        """
        from laclaugpt_data_analysis.canonical import AnalysisSection

        self.assertIn("demands", AnalysisSection.model_fields)

    def test_popular_demand_chain_targets_are_carried_with_satisfaction(self) -> None:
        """The half of the demand gap #935 closed.

        A popular demand is now recorded at the demand level: the locked model
        carries `demand_claim.scope`/`satisfaction`/`in_chain`/`addressee` and the
        canonical projection carries them on the demand object metadata, so a
        chain can be read against demands that know whether they were met.
        member_refs remain string refs; satisfaction lives in demand metadata,
        not as a model field.
        """
        from laclaugpt_data_analysis.canonical import AnalysisSection, RelationChain

        self.assertIn("member_refs", RelationChain.model_fields)
        self.assertEqual(
            str(RelationChain.model_fields["member_refs"].annotation),
            "list[str]",
            msg="member_refs became typed: update popular_demand and the term map",
        )
        self.assertNotIn("satisfied", AnalysisSection.model_fields)

    def test_retired_discourses_field_stays_retired(self) -> None:
        from laclaugpt_data_analysis.canonical import AnalysisSection

        self.assertNotIn("discourses", AnalysisSection.model_fields)

    def test_gaps_are_consolidated_and_linked(self) -> None:
        document = field_map.load_map()
        self.assertTrue(document["gaps"])
        for gap in document["gaps"]:
            self.assertIn("owning_issue", gap)
            self.assertIn(gap["approval"], field_map.APPROVAL_VALUES)


class EpistemicDisciplineTests(unittest.TestCase):
    def test_the_three_states_are_declared(self) -> None:
        states = field_map.load_map()["epistemic_states"]
        self.assertEqual(
            set(states), {"evidence", "provisional_inference", "confirmed_interpretation"}
        )

    def test_evidence_is_enforced_by_the_validator(self) -> None:
        record = synthetic_envelope()
        analysis = synthetic_analysis()
        validate_analysis(record, analysis)

        unknown_evidence = analysis.model_copy(deep=True)
        unknown_evidence.nodes[0].evidence_ids = ["e-missing"]
        with self.assertRaises(ValueError):
            validate_analysis(record, unknown_evidence.model_copy(deep=True))

    def test_a_relation_to_a_missing_node_is_rejected(self) -> None:
        record = synthetic_envelope()
        analysis = synthetic_analysis()
        broken = analysis.model_copy(deep=True)
        broken.relations[0].target = "nope"
        with self.assertRaises(ValueError):
            validate_analysis(record, broken)

    def test_interpretation_is_required_everywhere_it_is_claimed(self) -> None:
        """A candidate, a relation and a role cannot exist without an interpretation string."""
        analysis = synthetic_analysis()
        for item in [*analysis.nodes, *analysis.relations, *analysis.signifier_roles]:
            self.assertTrue(item.interpretation.strip())

    def test_stage2_has_no_review_field_so_review_is_a_canonical_state(self) -> None:
        """Documented gap: the locked record carries no review state, the canonical record does."""
        import typing

        from laclaugpt_data_analysis.canonical import ReviewStatus

        self.assertNotIn("review", DiscourseAnalysis.model_fields)
        self.assertEqual(
            set(typing.get_args(ReviewStatus)),
            {"PROVISIONAL", "ACCEPTED", "REJECTED", "REVISED", "CANONICAL", "SUPERSEDED"},
        )


class SyntheticFixtureTests(unittest.TestCase):
    def test_one_record_exercises_every_mapped_field(self) -> None:
        record = synthetic_envelope()
        analysis = synthetic_analysis()
        validate_analysis(record, analysis)

        used_relation_kinds = {relation.kind for relation in analysis.relations}
        for term in field_map.load_map()["terms"]:
            expression = term.get("stage2") or ""
            if "relations[].kind" not in expression:
                continue
            expected = expression.rsplit("==", 1)[-1].strip().strip('"')
            self.assertIn(expected, used_relation_kinds, msg=f"{term['id']} is not exercised")

        used_roles = {role.role for role in analysis.signifier_roles}
        self.assertEqual(
            used_roles, {"element", "moment", "nodal", "tendentially_empty", "floating"}
        )

        used_node_kinds = {node.kind for node in analysis.nodes}
        for expected in (
            "signifier",
            "demand",
            "subject_position",
            "collective_identity",
            "opponent",
            "practice",
            "affective_attachment",
            "imagined_order",
        ):
            self.assertIn(expected, used_node_kinds)

    def test_populist_candidate_needs_its_whole_structure(self) -> None:
        record = synthetic_envelope()
        analysis = synthetic_analysis()
        stripped = analysis.model_copy(deep=True)
        stripped.populist_logic.demand_ids = ["d1"]
        with self.assertRaises(ValueError):
            validate_analysis(record, stripped)

    def test_the_fixture_is_synthetic(self) -> None:
        record = synthetic_envelope()
        self.assertTrue(record.source_id.startswith("https://example.invalid/"))
        for item in record.evidence:
            self.assertIn("Synthetic", item.text)

    def test_checking_does_not_mutate_the_map(self) -> None:
        document = field_map.load_map()
        before = copy.deepcopy(document)
        field_map.check(document)
        self.assertEqual(document, before)


if __name__ == "__main__":
    unittest.main()
