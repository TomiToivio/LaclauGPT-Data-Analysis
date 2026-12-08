"""Regression tests for the two merged #797 interfaces."""

import argparse
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from multimodality import rag_context
from multimodality.context_graph import GRAPH, load_seed, seed_graph
from multimodality.step_4_social_semiotics import main, resolve_context, synthesize


class MergeRepairTest(unittest.TestCase):
    def test_context_once(self):
        result = synthesize(
            main_text="source",
            background_context="context marker",
            system_prompt="locked",
            analyser=lambda s, u, model: u,
        )
        self.assertEqual(result.count("context marker"), 1)

    def test_seed_cli_and_sidecar(self):
        with tempfile.TemporaryDirectory() as d:
            output = Path(d) / "result.md"
            with patch(
                "multimodality.step_4_social_semiotics.synthesize",
                return_value="result",
            ) as mock:
                self.assertEqual(
                    main(
                        [
                            "--text",
                            "fixture",
                            "--rag-query",
                            "Eduskunta",
                            "--output",
                            str(output),
                            "--no-save",
                        ]
                    ),
                    0,
                )
            context = mock.call_args.kwargs["background_context"]
            self.assertIn("Eduskunta", context)
            self.assertEqual(
                json.loads(Path(str(output) + ".context.json").read_text())["block"],
                context,
            )

    def test_disabled_graph_does_not_connect(self):
        args = argparse.Namespace(
            context_requested=True, rag_query="Eduskunta", rag_falkor=True
        )
        with patch("multimodality.rag_context.client_from_env", return_value=None):
            self.assertEqual(resolve_context(args, {})[1]["status"], "disabled")

    def test_fixture_dataset_context_resolves_per_row(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "fixture.json"
            path.write_text(
                json.dumps(
                    [
                        {
                            "label": "Eduskunta",
                            "text": "fact",
                            "source_url": "https://vaalit.fi/eduskuntavaalit",
                            "authority": "primary",
                            "retrieved_at": "2026-12-08",
                        }
                    ]
                )
            )
            args = argparse.Namespace(
                context_requested=True,
                rag_query=None,
                context_graph=False,
                context_fixture=path,
                context_term=[],
            )
            self.assertIn("fact", resolve_context(args, {"topic": "Eduskunta"})[0])
            self.assertEqual(resolve_context(args, {"topic": "unrelated"})[0], "")

    @unittest.skipUnless(os.getenv("TEST_FALKORDB_PORT"), "isolated graph opt-in")
    def test_seed_is_read_by_legacy_graph_interface(self):
        from falkordb import FalkorDB

        from laclaugpt_data_analysis.falkordb_graph import (
            FalkorDBClient,
            FalkorDBConfig,
        )

        port = int(os.environ["TEST_FALKORDB_PORT"])
        graph = FalkorDB(port=port).select_graph(GRAPH)
        seed_graph(graph, load_seed())
        client = FalkorDBClient(FalkorDBConfig(enabled=True, port=port), graph=graph)
        facts = rag_context.retrieve(["eduskunta"], client=client)
        self.assertEqual(len(facts), 2)
        self.assertTrue(
            all(f.source_url == "https://vaalit.fi/eduskuntavaalit" for f in facts)
        )
        args = argparse.Namespace(
            context_requested=True,
            rag_query=None,
            context_graph=True,
            context_fixture=None,
            context_term=["eduskunta"],
        )
        with patch("multimodality.rag_context.client_from_env", return_value=client):
            self.assertIn(
                "Eduskunta", resolve_context(args, {"author": "private identifier"})[0]
            )
            args.context_term = []
            self.assertEqual(resolve_context(args, {"author": "Eduskunta"})[0], "")
