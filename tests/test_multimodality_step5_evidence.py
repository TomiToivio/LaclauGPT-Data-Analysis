"""Offline Step 5 regressions; no external model or database."""

import json
import unittest

from multimodality.qwencloud import QwenCloudError
from multimodality.step_5_postprocess import postprocess


class Step5Tests(unittest.TestCase):
    def test_exact_host_copy(self):
        text = '  Ääni: "kyllä"\n00:01\n'
        result = postprocess(text, analyser=lambda *a, **k: '{"analysis":"changed"}')
        self.assertEqual(result, {"analysis": text})

    def test_wrong_envelope(self):
        for raw in ("{}", '{"analysis":null}', '{"analysis":"x","extra":1}'):
            with self.subTest(raw=raw), self.assertRaises(QwenCloudError):
                postprocess("x", analyser=lambda *a, raw=raw, **k: raw)

    def test_evidence_links(self):
        manifest = {
            "assets": [
                {
                    "id": "t",
                    "kind": "transcript",
                    "origin": "synthetic",
                    "status": "available",
                }
            ],
            "evidence": [
                {
                    "id": "e",
                    "asset_id": "t",
                    "kind": "speech",
                    "locator": "turn 1",
                    "timing": "untimed",
                    "description": "Everyone agreed",
                }
            ],
        }
        analysis = "Everyone agreed.\n"
        payload = {
            "observations": [
                {
                    "id": "o",
                    "mode": "speech",
                    "text": "Everyone agreed",
                    "evidence_ids": ["e"],
                }
            ],
            "readings": [],
            "limitations": [],
            "unmapped": [],
        }

        def fake(*a, **k):
            return json.dumps(payload)

        result = postprocess(analysis, analyser=fake, manifest=manifest)
        self.assertEqual(result["analysis"], analysis)
        self.assertEqual(result["schema_version"], "stage1.multimodal/1")
        self.assertEqual(result["observations"][0]["evidence_ids"], ["e"])
        payload["observations"][0]["evidence_ids"] = ["missing"]
        with self.assertRaises(QwenCloudError):
            postprocess(analysis, analyser=fake, manifest=manifest)
        payload["observations"][0]["evidence_ids"] = ["e"]
        manifest["assets"][0]["status"] = "inaccessible"
        with self.assertRaises(QwenCloudError):
            postprocess(analysis, analyser=fake, manifest=manifest)
