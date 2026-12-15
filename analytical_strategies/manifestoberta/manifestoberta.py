"""ManifestoBERTa-style manifesto coding as an optional Phase 3 analytical strategy.

The strategy applies the Manifesto Project's (MARPOR/CMP) category scheme — the conceptual core
operationalised by fine-tuned BERT models such as ManifestoBERTa (Canete-Sifuentes et al. 2022,
and the MANIFESTO-MODELS family) — to a record's policy content. Rather than requiring a local
model download, the strategy uses the shared LLM provider with a prompt bound to the manifestocode
categories, then post-processes the extraction with deterministic category validation.

One evidentiary rule carries over from the manifesto tradition and the strategy framework alike: a
policy category is recorded only when the record itself carries a quotable claim attaching the
issue, and only the stated position (support/oppose/neutral) is recorded — never a party label
inferred from a name or a platform.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Literal

from pydantic import Field

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from laclaugpt_data_analysis.strategies import StrategyDefinition, StrategyOutput  # noqa: E402
from laclaugpt_data_analysis.strategies.cli import main  # noqa: E402

PolicyDomain = Literal[
    "economy",
    "welfare",
    "external_relations",
    "freedom_and_democracy",
    "political_system",
    "fabric_of_society",
    "social_groups",
    "technology_and_infrastructure",
    "unclear",
]

Stance = Literal["support", "oppose", "neutral"]


class ManifestoCoding(StrategyOutput):
    """One policy category the record attaches to an issue, with the stated stance."""

    reference: str = Field(min_length=1)
    domain: PolicyDomain = "unclear"
    #: The Manifesto Project category code when the record supports one (e.g. 401, 405, 506).
    category: str = ""
    stance: Stance = "neutral"
    evidence_ids: list[str] = Field(default_factory=list)


class ManifestoBERTaOutput(StrategyOutput):
    """Policy codings for one record, bound to the manifesto category scheme."""

    codings: list[ManifestoCoding] = Field(default_factory=list)
    #: Dominant domain by count of codings in this record (deterministic).
    dominant_domain: str = ""
    summary: str = ""


def finalise(output: ManifestoBERTaOutput) -> ManifestoBERTaOutput:
    """Deterministic fields: the dominant domain is arithmetic, not model opinion."""
    counts: dict[str, int] = {}
    for coding in output.codings:
        counts[coding.domain] = counts.get(coding.domain, 0) + 1
    output.dominant_domain = (
        max(counts, key=counts.get) if counts else "unclear"
    )
    return output


PROMPT = """You are a comparative-policy-coding research instrument applying the Manifesto
Project's category scheme (MARPOR/CMP; the scheme operationalised by ManifestoBERTa and the
MANIFESTO-MODELS family) to one record. Read the record and code the policy positions it actually
states.

What to extract:
- `codings`: each policy issue the record addresses, with the closest MANIFESTO domain, the
  category code when the record supports it, and the stated stance (support/oppose/neutral).
- `summary`: one sentence describing the record's policy profile.

Rules that are not negotiable:
1. Quote verbatim from SOURCE sections for every coding: the issue, the position and the stance.
2. Never infer a party label, coalition alignment or voting intention from a name, a handle, a
   platform or the core analysis summary.
3. Code only positions the record states; a report of another actor's manifesto is reported, not
   endorsed.
4. Do not evaluate whether a policy is good, feasible or popular.
5. The CORE ANALYSIS SUMMARY is the core pipeline's reading; cite it only under
   `core.analysis.summary`."""

STRATEGY = StrategyDefinition(
    name="manifestoberta",
    version="0.1.0",
    title="ManifestoBERTa-style policy coding: manifestocode domains and stances per record",
    prompt=PROMPT,
    output_model=ManifestoBERTaOutput,
    settings_path=Path(__file__).with_name("settings.example.json"),
    codebook_path=Path(__file__).with_name("codebook.json"),
    postprocess=finalise,
)

if __name__ == "__main__":
    raise SystemExit(main(STRATEGY, sys.argv[1:]))