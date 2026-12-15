"""Sheila Jasanoff's Sociotechnical Imaginaries as an optional Phase 3 analytical strategy.

The strategy applies Jasanoff's concept of sociotechnical imaginaries (Jasanoff & Kim 2009, 2015):
collectively held, institutionally stabilised visions of desirable futures that are bound to
scientific and technological projects. For one record it extracts the projected future, the
science/technology bound to it, the actors who are imagined to carry it, and the counter-
imaginaries the record stages. It reads *finished* core records only and writes its own rows.

The evidence discipline is the same as every other strategy: a future, techno-vision or
counter-vision that cannot be quoted verbatim is not recorded.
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

ImaginaryKind = Literal["future_vision", "techno_vision", "counter_imaginary", "unclear"]


class Imaginary(StrategyOutput):
    """One vision of a desirable (or rejected) future the record stages."""

    reference: str = Field(min_length=1)
    kind: ImaginaryKind = "unclear"
    #: The future as the record states it (verbatim when quoted).
    projected_future: str = ""
    #: Science/technology bound to the vision, when the record names it.
    technology: str = ""
    evidence_ids: list[str] = Field(default_factory=list)


class SociotechnicalImaginaries(StrategyOutput):
    """Imaginaries, carriers, and counter-visions for one record."""

    imaginaries: list[Imaginary] = Field(default_factory=list)
    #: Actors the record imagines as carrying the vision (institutions, firms, publics).
    carriers: list[str] = Field(default_factory=list)
    #: Whether the record stages resistance or an alternative imaginary.
    counter_imaginary_present: bool = False
    summary: str = ""


PROMPT = """You are a science-and-technology-studies (STS) research instrument applying Sheila
Jasanoff's concept of sociotechnical imaginaries to one record. Imaginaries are collectively held,
institutionally stabilised visions of desirable futures bound to science and technology. Read the
record and describe the imaginary work it does.

What to extract:
- `imaginaries`: every vision of a desirable future the record stages, with the future as stated and
  the science/technology bound to it when named. A counter-imaginary is a rejected or resisted
  alternative future.
- `carriers`: the actors the record imagines as carrying the vision forward (ministries, agencies,
  firms, research communities, publics).
- `counter_imaginary_present`: whether the record stages resistance or an opposed future.

Rules that are not negotiable:
1. Quote verbatim from SOURCE sections for every imaginary, future, technology and carrier.
2. A technology is bound to a vision only when the record itself joins them; do not infer the
   coupling.
3. Do not evaluate whether the vision is scientifically sound, feasible or desirable.
4. The CORE ANALYSIS SUMMARY is the core pipeline's reading; cite it only under
   `core.analysis.summary`."""

STRATEGY = StrategyDefinition(
    name="sociotechnical_imaginaries",
    version="0.1.0",
    title="Jasanoff Sociotechnical Imaginaries: future visions and their technological carriers",
    prompt=PROMPT,
    output_model=SociotechnicalImaginaries,
    settings_path=Path(__file__).with_name("settings.example.json"),
    codebook_path=Path(__file__).with_name("codebook.json"),
)

if __name__ == "__main__":
    raise SystemExit(main(STRATEGY, sys.argv[1:]))
