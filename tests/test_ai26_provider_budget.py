"""Provider budget defaults from the 2027-01-02 provider comparison (Laskin).

The Qwen Cloud leg is the most verbose model in the pipeline. At the shared 4 096-token first
structured budget about a third of first calls stopped at ``finish_reason=length`` and the
ladder retried the same call at 8 192 (34 first-call truncations in the 2027-01-02 worker
log, median 41.5 s between the truncation warning and the next event). The answer content is
the same either way -- the retry is the same prompt and model at the wider rung -- so the
wrapper now starts the Qwen Cloud ladder at 8 192 and leaves an explicit
``LACLAUGPT_STRUCTURED_NUM_PREDICT`` in charge.

On the legacy ``analysis/run.py`` path the completion cap was still 4 096. On the two probe
items gemma4:12b's phase-2 output hit ``finish_reason=length`` on both at 4 096 (ValueError)
and finished unchanged at 8 192, so the adapter default is 8 192 (still overridable with
``LACLAUGPT_PHASE1_MAX_TOKENS``).
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "scripts" / "run_ai26_laskin.sh").read_text(encoding="utf-8")


def test_qwen_cloud_branch_starts_the_structured_ladder_at_8192():
    qwen_branch = SCRIPT.split('if [[ "${LACLAUGPT_LLM_ALLOW_QWENCLOUD:-0}" == "1" ]]; then', 2)[1]
    assert (
        'export LACLAUGPT_STRUCTURED_NUM_PREDICT="${LACLAUGPT_STRUCTURED_NUM_PREDICT:-8192}"'
        in qwen_branch
    )


def test_structured_budget_default_is_not_set_outside_the_qwen_cloud_branch():
    head = SCRIPT.split("# Qwen Cloud override", 1)[0]
    assert "LACLAUGPT_STRUCTURED_NUM_PREDICT" not in head


def test_legacy_inference_default_max_tokens_is_8192():
    from analysis.phase_1.social_semiotics.inference import DEFAULT_MAX_TOKENS

    assert DEFAULT_MAX_TOKENS == 8192
