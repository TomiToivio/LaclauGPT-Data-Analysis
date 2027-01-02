"""Run with python -m unittest -v in this directory (Pydantic v2)."""

import unittest

from stage1_proposal import validate_handoff


def fixture(modes):
    assets, evidence, observations = [], [], []
    for mode, media, kind, words in [
        ("speech", "transcript", "speech", "Everyone agreed"),
        ("writing", "image", "image_region", "Vote: 4–3"),
        ("music_and_sound", "audio", "sound", "Applause"),
    ]:
        if mode not in modes:
            continue
        assets.append(dict(id=media, kind=media, origin="synthetic", status="available"))
        evidence.append(
            dict(
                id=kind,
                asset_id=media,
                kind=kind,
                locator={"speech": "turn 1", "image_region": "caption", "sound": "14.0 s"}[kind],
                timing="supplied" if kind == "sound" else "untimed",
                start_ms=14000 if kind == "sound" else None,
                description=words,
            )
        )
        observations.append(dict(id="o-" + mode, mode=mode, text=words, evidence_ids=[kind]))
    readings = []
    if {"speech", "writing"} <= modes:
        readings.append(
            dict(
                id="tension",
                kind="multimodal_discourse",
                claim="The tally challenges the claim of unanimity.",
                observation_ids=["o-speech", "o-writing"],
            )
        )
    prose = "\n".join([o["text"] for o in observations] + [r["claim"] for r in readings])
    return dict(
        schema_version="stage1.multimodal/1",
        analysis=prose,
        assets=assets,
        evidence=evidence,
        observations=observations,
        readings=readings,
        limitations=[],
        unmapped=[],
    )


class ProposalTests(unittest.TestCase):
    def test_available_modes(self):
        for modes in (
            {"speech", "writing", "music_and_sound"},
            {"speech"},
            {"speech", "music_and_sound"},
            {"writing"},
            set(),
        ):
            with self.subTest(modes=modes):
                record = fixture(modes)
                result = validate_handoff(record, record["analysis"])
                self.assertEqual(len(result.readings), int({"speech", "writing"} <= modes))
                self.assertEqual({o.mode for o in result.observations}, modes)

    def test_invalid_handoffs(self):
        for defect in ("cycle", "missing", "inaccessible", "untimed", "duplicate", "changed prose"):
            with self.subTest(defect=defect), self.assertRaises(ValueError):
                record = fixture({"speech"})
                approved = record["analysis"]
                item = record["evidence"][0]
                if defect == "cycle":
                    item["derived_from"] = [item["id"]]
                elif defect == "missing":
                    record["observations"][0]["evidence_ids"] = ["absent"]
                elif defect == "inaccessible":
                    record["assets"][0]["status"] = "inaccessible"
                elif defect == "untimed":
                    item["start_ms"] = 0
                elif defect == "duplicate":
                    record["assets"].append(record["assets"][0])
                else:
                    record["analysis"] += " "
                validate_handoff(record, approved)
