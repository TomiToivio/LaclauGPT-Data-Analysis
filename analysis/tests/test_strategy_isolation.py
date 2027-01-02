"""Offline regression checks for #913. Run from repository root with unittest discover."""

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analysis.core_output import FIELDS, VERSION
from analysis.run import run


def synthetic(prompt, content):
    kind = "discourse_theory" if "Laclau and Mouffe" in prompt else "multimodality"
    prose = "A fictional speaker demands open access to a public service. " * 6
    if VERSION not in prompt:
        return prose
    fields = {name: [] for name in FIELDS[kind]}
    fields["demands" if kind == "discourse_theory" else "language"] = ["open access"]
    return json.dumps(dict(fields, analysis=prose, limitations=["Text only"]))


class Isolation(unittest.TestCase):
    def execute(self, root, project, **settings):
        items = [dict(project_id=project, source_id="fixture", text="We demand open access.")]
        result = run(items, analyze=synthetic, workdir=root, config=settings)
        self.assertEqual(result["failures"], [])
        return result

    def test_core_without_optional_package(self):
        for project in ("ai26", "ep24"):
            for structured in (False, True):
                with (
                    tempfile.TemporaryDirectory() as tmp,
                    patch.dict(sys.modules, {"phase_3": None}),
                ):
                    root = Path(tmp)
                    result = self.execute(root, project, structured_core=structured)
                    self.assertEqual(result["ran"], ["phase_1", "phase_2"])
                    self.assertEqual(result["phases"]["phase_3"], [])
                    self.assertFalse(list(root.rglob("phase_3")))
                    if structured:
                        for phase, step, field in [
                            (1, "social_semiotics", "language"),
                            (2, "discourse_analysis", "demands"),
                        ]:
                            with sqlite3.connect(root / VERSION / f"phase_{phase}.sqlite3") as db:
                                value = db.execute(
                                    "SELECT output FROM step_results WHERE step=?", (step,)
                                ).fetchone()[0]
                            self.assertEqual(
                                json.loads(value)["structured"][field], ["open access"]
                            )

    def test_failing_strategy_cannot_change_next_input(self):
        def broken(docs, signs):
            docs.clear()
            raise RuntimeError("sensitive source")

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("phase_3.build_discourse_network", broken),
            patch("phase_3.build_social_network", return_value={}) as sibling,
        ):
            result = self.execute(Path(tmp), "ai26", phase_3={"dna": True, "sna": True})
            self.assertEqual(result["optional_failures"], {"dna": "RuntimeError"})
            self.assertEqual(result["ran"], ["phase_1", "phase_2", "phase_3.sna"])
            self.assertEqual(len(sibling.call_args.args[0]), 1)
            self.assertNotIn("sensitive source", str(result))
