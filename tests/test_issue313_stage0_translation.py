"""Issue #313 — Stage 0 translation assist and the EU parliamentary arena policy.

Synthetic text only; no corpus, no network, no model. Each test is one rule the feature must not
lose: the original is never replaced, a gloss is not a translation, an uncovered language is said
so, and the arena policy admits every EP24 language while keeping the AI26 policy unchanged.
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

from laclaugpt_data_analysis.stage0 import (
    GlossaryTranslator,
    Stage0Config,
    TranslationConfig,
    run_stage0,
)

ROOT = Path(__file__).resolve().parents[1]
EP24_POLICY = ROOT / "config" / "stage0" / "ep24.eu-parliamentary.example.yaml"
AI26_POLICY = ROOT / "config" / "stage0" / "ai26.yaml"

GLOSSARY = {
    "fi": {"tekoäly": "artificial intelligence", "vaalit": "elections"},
    "de": {"klima": "climate"},
}


def _translator(mode: str = "glossary", glossary=GLOSSARY) -> GlossaryTranslator:
    return GlossaryTranslator(TranslationConfig(mode=mode, target_language="en", glossary=glossary))


def test_original_text_is_never_the_gloss() -> None:
    text = "Tekoäly ja vaalit."
    outcome = _translator().translate(text, "fi")
    assert outcome.status == "glossary"
    assert "artificial intelligence" in outcome.gloss
    assert "tekoäly" not in outcome.gloss.lower()
    # The caller still holds the original; the outcome is a derivation.
    assert outcome.gloss != text


def test_gloss_is_partial_and_coverage_is_recorded() -> None:
    outcome = _translator().translate("Tekoäly ja vaalit ovat täällä.", "fi")
    assert outcome.tokens_total > 0
    assert 0 < outcome.tokens_glossed < outcome.tokens_total
    assert 0 < outcome.coverage < 1
    assert set(outcome.matched_terms) == {"tekoäly", "vaalit"}


def test_longer_terms_win_over_shorter_ones() -> None:
    translator = GlossaryTranslator(
        TranslationConfig(
            mode="glossary",
            target_language="en",
            glossary={
                "fi": {"Euroopan": "European", "Euroopan parlamentti": "European Parliament"}
            },
        )
    )
    outcome = translator.translate("Euroopan parlamentti kokoontuu.", "fi")
    assert "European Parliament" in outcome.gloss
    assert outcome.gloss.count("European Parliament") == 1


def test_language_without_a_glossary_is_reported_not_passed_through() -> None:
    outcome = _translator().translate("Bok i glasanje.", "hr")
    assert outcome.status == "no_glossary"
    assert outcome.gloss == ""
    assert outcome.coverage == 0.0


def test_target_language_is_not_glossed_onto_itself() -> None:
    outcome = _translator().translate("Artificial intelligence and elections.", "en")
    assert outcome.status == "no_glossary"


def test_mode_off_means_no_translation_step() -> None:
    outcome = _translator(mode="off").translate("Tekoäly ja vaalit.", "fi")
    assert outcome.status == "off"
    assert outcome.gloss == ""


def test_runner_attaches_translation_and_keeps_routing() -> None:
    config = Stage0Config(
        project_id="ep24",
        mode="enrich_only",
        policy_version="test-1",
        translation_mode="glossary",
        translation_target="en",
        translation_glossary=GLOSSARY,
    )
    [result] = run_stage0([{"source_id": "s1", "text": "Tekoäly ja vaalit."}], config=config)
    assert result.translation.status == "glossary"
    assert result.translation.target_language == "en"
    assert "artificial intelligence" in result.translation.gloss
    assert result.routing == "approved"  # enrich_only forwards everything


def test_default_config_has_no_translation() -> None:
    config = Stage0Config()
    assert config.translation_mode == "off"
    [result] = run_stage0([{"source_id": "s1", "text": "Tekoäly ja vaalit."}], config=config)
    assert result.translation.status == "off"


def test_ep24_parliamentary_policy_loads_and_admits_all_ep24_languages() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    from run_stage0 import build_config  # type: ignore[import-not-found]

    config, registry, taxonomy = build_config(EP24_POLICY)
    assert config.project_id == "ep24"
    assert set(config.language_allow) == {
        "en",
        "fi",
        "sv",
        "fr",
        "de",
        "es",
        "pl",
        "pt",
        "hu",
        "bg",
        "hr",
    }
    assert len(taxonomy) >= 12  # the permanent EP24 theme set
    assert len(registry) >= 4  # EU institutions
    assert config.translation_mode == "glossary"
    assert "fi" in config.translation_glossary


def test_ep24_policy_keeps_the_aI26_policy_unchanged() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    from run_stage0 import build_config  # type: ignore[import-not-found]

    ai26, _, _ = build_config(AI26_POLICY)
    assert ai26.project_id == "ai26"
    assert ai26.translation_mode == "off"
    # AI26's language policy is not widened by this change.
    assert ai26.language_allow == []


def test_ep24_policy_matches_multilingual_text_without_a_model() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    from run_stage0 import build_config  # type: ignore[import-not-found]

    config, registry, taxonomy = build_config(EP24_POLICY)
    config = config.model_copy(update={"mode": "topic_only"})
    items = [
        {
            "source_id": "de1",
            "text": "Die Wahl und der Wahltag sind wichtig; die Ergebnisse kommen.",
            "language": "de",
        },
        {
            "source_id": "pl1",
            "text": "Wybory i dzień wyborów są ważne; wyniki są blisko.",
            "language": "pl",
        },
        {
            "source_id": "bg1",
            "text": "Избори и изборен ден са важни; резултати идват.",
            "language": "bg",
        },
    ]
    results = run_stage0(items, config=config, registry=registry, taxonomy=taxonomy)
    for result in results:
        assert result.topics, result.source_id
        assert any(topic.topic_id == "elections" for topic in result.topics), result.source_id
        assert result.translation.status in {"glossary", "no_glossary"}


def test_policy_yaml_is_valid_and_versioned() -> None:
    data = yaml.safe_load(EP24_POLICY.read_text(encoding="utf-8"))
    assert data["version"]
    assert data["policy_version"]
    assert data["language"]["allow"]
    assert set(data) >= {"language", "topics", "entities", "translation"}
