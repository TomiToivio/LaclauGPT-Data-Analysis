import os
import unittest

from multimodality.context_graph import (
    GRAPH,
    load_seed,
    match_entity,
    project_analysis,
    render_context,
    retrieve,
    seed_graph,
)
from multimodality.step_4_social_semiotics import synthesize


class ContextTest(unittest.TestCase):
    def test_seed_and_fuzzy(self):
        data = load_seed()
        self.assertEqual(len(data["facts"]), 11)
        self.assertEqual(
            match_entity("EDUSKUNTA", data["entities"])["status"], "exact_candidate"
        )
        self.assertEqual(
            match_entity("Edusknta", data["entities"])["status"], "suggestion"
        )
        self.assertEqual(match_entity("Ed", data["entities"])["status"], "unknown")
        self.assertEqual(
            match_entity("Eduskunta", data["entities"], "person")["status"], "unknown"
        )
        self.assertFalse(retrieve("Edusknta")["facts"])
        self.assertEqual(len(retrieve("Eduskunta")["facts"]), 2)

    def test_ambiguity(self):
        items = [
            {"id": name, "name": name, "aliases": ["same"], "kind": "concept"}
            for name in ("one", "two")
        ]
        self.assertEqual(match_entity("same", items)["status"], "ambiguous")

    def test_step4_baseline(self):
        def analyser(system, user, model):
            return system, user

        base = synthesize(
            main_text="example", system_prompt="locked", analyser=analyser
        )
        augmented = synthesize(
            main_text="example",
            system_prompt="locked",
            analyser=analyser,
            background_context=render_context(retrieve("Eduskunta")),
        )
        self.assertEqual(base, ("locked", "MAIN TEXT\nexample"))
        self.assertEqual(augmented[0], base[0])
        self.assertIn("NOT SOURCE EVIDENCE", augmented[1])

    def test_privacy(self):
        for project in ("ep24", "ai26"):
            with self.assertRaises(ValueError):
                project_analysis(
                    None,
                    {
                        "project_id": project,
                        "approved_for_graph": True,
                        "public_role_verified": False,
                        "arena": "grassroots",
                    },
                )

    @unittest.skipUnless(
        os.getenv("TEST_FALKORDB_PORT"), "isolated real graph test opt-in"
    )
    def test_graph(self):
        from falkordb import FalkorDB

        graph = FalkorDB(port=int(os.environ["TEST_FALKORDB_PORT"])).select_graph(GRAPH)
        data = load_seed()
        seed_graph(graph, data)
        seed_graph(graph, data)
        self.assertEqual(
            graph.ro_query("MATCH (f:ContextFact) RETURN count(f)").result_set, [[11]]
        )
        self.assertEqual(
            retrieve("Eduskunta", graph=graph)["facts"], retrieve("Eduskunta")["facts"]
        )
        record = {
            "project_id": "ai26",
            "approved_for_graph": True,
            "public_role_verified": True,
            "arena": "parliamentary",
            "source_id": "synthetic-1",
            "run_id": "run-1",
            "model": "fixture",
            "prompt_sha256": "a" * 64,
            "output_sha256": "b" * 64,
            "codebook_revision": "fixture-v1",
        }
        self.assertEqual(
            project_analysis(graph, record), project_analysis(graph, record)
        )
        self.assertEqual(
            graph.ro_query("MATCH (a:ContextAnalysisRun) RETURN count(a)").result_set,
            [[1]],
        )


if __name__ == "__main__":
    unittest.main()
