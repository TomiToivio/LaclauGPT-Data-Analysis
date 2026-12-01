"""The report's verdict must follow from its cases, not from a sentence (#675).

The header of a model-output report said, unconditionally, *"It is evidence that the pipeline and the prompts
behave"*. That sentence was printed for the historical run whose video cases described an unrelated still — the
one run it was least true of. A claim that cannot be false is not evidence.

`verdict_lines` derives the verdict from the cases: a passing run says the fixtures were verified; a run with
any failed check says NOT acceptance evidence and names the cases.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import model_outputs  # noqa: E402


def case(name: str, *, checks=(), failed=()) -> dict:
    return {
        "case": name,
        "steps": {},
        "modes": {"text": True},
        "analysis": "x",
        "checks": list(checks),
        "failed": list(failed),
    }


def header(cases: list[dict]) -> str:
    return model_outputs.render(
        {
            "generated_at": "now",
            "model": "a-model",
            "endpoint_host": "localhost",
            "prompt_digest": "deadbeef",
            "cases": cases,
        }
    )


def test_a_clean_run_says_its_fixtures_were_verified():
    text = header([case("text", checks=[("no phase-2 vocabulary", True, "")])])

    assert "Fixtures verified" in text
    assert "NOT acceptance evidence" not in text


def test_a_failed_check_makes_the_run_not_evidence_and_names_the_case():
    text = header(
        [
            case("text", checks=[("no phase-2 vocabulary", True, "")]),
            case(
                "video", checks=[("fixture provenance", False, "the keyframe came from elsewhere")]
            ),
        ]
    )

    verdict = next(line for line in text.splitlines() if "NOT acceptance evidence" in line)
    assert "(video)" in verdict, verdict
    assert "Fixtures verified" not in text


def test_a_failed_step_also_disqualifies_the_run():
    text = header(
        [case("text", checks=[("analysis produced", None, "")], failed=["model unreachable"])]
    )

    assert "NOT acceptance evidence" in text


def test_a_check_that_did_not_run_is_reported_as_incomplete():
    """``None`` means "not run": neither a pass nor a fault, and never sold as verified."""
    text = header(
        [case("text", checks=[("analysis produced", None, "the step failed or returned nothing")])]
    )

    assert "**Incomplete:**" in text
    assert "Fixtures verified" not in text
    assert "NOT acceptance evidence" not in text
    assert "PASS" not in text
