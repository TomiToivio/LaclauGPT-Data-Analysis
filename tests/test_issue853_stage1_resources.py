import hashlib
from pathlib import Path

import pytest

from laclaugpt_data_analysis.prompt_library import load_prompt
from laclaugpt_data_analysis.stage1_v2_resources import STEP_IDS, render_stage1_v2

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("step", sorted(STEP_IDS))
def test_approved_resource_matches_proposal(step):
    name = STEP_IDS[step]
    source = ROOT / "multimodality/system_prompts/stage1_v2" / f"{step:02}_{name}.md"
    expected = source.read_text(encoding="utf-8").split("\n", 2)[2].split("\n## ")[0]
    resource = load_prompt(f"stage1.{name}", version="v2")
    assert resource.text.strip() == expected.strip()
    text, provenance = render_stage1_v2(step, project_description="Synthetic study")
    assert "Synthetic study" in text
    assert "Never invent timestamps" in text
    assert provenance["rendered_prompt_sha256"] == hashlib.sha256(text.encode()).hexdigest()
    assert len(provenance["prompt_resources"]) == 2


def test_common_resource_matches_proposal():
    source = ROOT / "multimodality/system_prompts/stage1_v2/00_common.md"
    expected = source.read_text(encoding="utf-8").split("\n", 2)[2].split("\n## ")[0]
    expected = expected.replace("{{project_description}}", "{project_description}")
    expected = expected.replace("{{additional_context}}", "{additional_context}")
    assert load_prompt("stage1.common", version="v2").text.strip() == expected.strip()


def test_empty_project_is_refused():
    with pytest.raises(ValueError):
        render_stage1_v2(1, project_description=" ")
