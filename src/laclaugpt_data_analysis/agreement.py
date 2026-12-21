"""Inter-coder agreement metrics in pure Python.

Implements Cohen's kappa (two coders) and Krippendorff's nominal alpha
(any number of coders) with no dependencies beyond the standard library, for
the long-term research-platform roadmap item on agreement metrics. The module
keeps human-coded and model-coded results separate: agreement is reported
within the human coder group and between each human and each model coder, never
as one pooled number that would hide which side drove the disagreement.

Missing labels are handled per-metric:

* Cohen's kappa compares a unit only when both coders coded it (pairwise
  deletion), which is the standard treatment for two-coder agreement.
* Krippendorff's alpha builds its coincidence matrix from the coders present on
  each unit, so a unit coded by ``m`` coders contributes ``m(m-1)`` ordered
  coincidences among the coders who actually coded it.

Disagreement records are retained as first-class output: each returned result
carries the (unit, coder, label) triples where the coders disagreed, so a
researcher can audit every disagreement instead of trusting a single summary
number.

Reference for the formula: Krippendorff's coincidence-matrix formulation,
α = 1 − Do/De with Do the observed disagreement and De the expected
disagreement under random assignment; nominal metric δ(c,k) = 0 when c == k
and 1 otherwise.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Collection, Iterable, Mapping

_MISSING = (None, "", "NA", "n/a", "ABSTAIN", "abstain")


@dataclass(frozen=True)
class Code:
    """One coding decision: a coder assigned a label to a unit.

    ``label`` uses ``None`` (and the documented missing spellings accepted on
    load) for a unit the coder did not code; those rows drive the missing-label
    handling in :func:`cohens_kappa` and :func:`krippendorff_alpha_nominal`.
    """

    unit: str
    coder: str
    label: str | None = None


@dataclass(frozen=True)
class Disagreement:
    """Two coders assigned different labels to one unit."""

    unit: str
    coder_a: str
    label_a: str | None
    coder_b: str
    label_b: str | None


@dataclass(frozen=True)
class KappaResult:
    """Cohen's kappa for one coder pair, with the evidence a reader can audit.

    ``kappa`` is ``None`` when the pair shares no unit (no data, no number).
    """

    coder_a: str
    coder_b: str
    kappa: float | None
    observed: float
    expected: float
    n_units: int
    disagreements: tuple[Disagreement, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict[str, Any]:
        return {
            "coders": [self.coder_a, self.coder_b],
            "kappa": None if self.kappa is None else round(self.kappa, 6),
            "observed_agreement": round(self.observed, 6),
            "expected_agreement": round(self.expected, 6),
            "n_units": self.n_units,
            "disagreements": [
                {
                    "unit": d.unit,
                    "coder_a": d.coder_a,
                    "label_a": d.label_a,
                    "coder_b": d.coder_b,
                    "label_b": d.label_b,
                }
                for d in self.disagreements
            ],
        }


@dataclass(frozen=True)
class AlphaResult:
    """Krippendorff's nominal alpha over a coder set.

    ``alpha`` is ``None`` when there is no pair of coders sharing any unit.
    """

    coders: tuple[str, ...]
    alpha: float | None
    observed_disagreement: float
    expected_disagreement: float
    n_coincidences: int
    units: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "coders": list(self.coders),
            "alpha": None if self.alpha is None else round(self.alpha, 6),
            "observed_disagreement": round(self.observed_disagreement, 6),
            "expected_disagreement": round(self.expected_disagreement, 6),
            "n_coincidences": self.n_coincidences,
            "units": self.units,
        }


def _is_missing(label: str | None) -> bool:
    if label is None:
        return True
    normalized = str(label).strip()
    return normalized == "" or normalized in _MISSING


def _clean_label(label: str | None) -> str | None:
    """Normalize a label for comparison; missing spellings become None."""
    if label is None:
        return None
    text = str(label).strip()
    return None if text == "" or text in _MISSING else text


def load_codes_csv(path: str | Path) -> list[Code]:
    """Load a codes CSV with ``unit,coder,label`` columns (header required).

    An optional ``kind`` column (values ``human``/``model``) is accepted and
    ignored here -- it is used by the reporting layer, not the metrics.
    """
    codes: list[Code] = []
    with Path(path).open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            unit = (row.get("unit") or "").strip()
            coder = (row.get("coder") or "").strip()
            if not unit or not coder:
                continue
            codes.append(Code(unit=unit, coder=coder, label=_clean_label(row.get("label"))))
    return codes


def _pair_labels(codes: Iterable[Code], coder_a: str, coder_b: str) -> list[tuple[str, str, str]]:
    """Return (unit, label_a, label_b) for every unit both coders coded."""
    by_unit: dict[str, dict[str, str]] = defaultdict(dict)
    for code in codes:
        if code.label is None:
            continue
        by_unit[code.unit][code.coder] = code.label
    pairs: list[tuple[str, str, str]] = []
    for unit, per_coder in by_unit.items():
        if coder_a in per_coder and coder_b in per_coder:
            pairs.append((unit, per_coder[coder_a], per_coder[coder_b]))
    return sorted(pairs)


def cohens_kappa(codes: Iterable[Code], coder_a: str, coder_b: str) -> KappaResult:
    """Cohen's kappa between two coders, ignoring units either coder missed.

    kappa = (po − pe) / (1 − pe), where po is observed agreement and pe is the
    expected agreement from the marginal label distributions of the two coders
    over the units both coded (listwise deletion for the pair).
    """
    pairs = _pair_labels(codes, coder_a, coder_b)
    n = len(pairs)
    if n == 0:
        return KappaResult(coder_a, coder_b, None, 0.0, 0.0, 0)
    agree = sum(1 for _, a, b in pairs if a == b)
    observed = agree / n

    def marginals(index: int) -> dict[str, int]:
        counts: dict[str, int] = defaultdict(int)
        for pair in pairs:
            counts[pair[index]] += 1
        return dict(counts)

    ma, mb = marginals(1), marginals(2)
    labels = set(ma) | set(mb)
    expected = sum((ma.get(label, 0) / n) * (mb.get(label, 0) / n) for label in labels)
    denom = 1.0 - expected
    kappa = (observed - expected) / denom if denom > 0 else 1.0 if observed == 1.0 else 0.0
    disagreements = tuple(
        Disagreement(unit, coder_a, a, coder_b, b) for unit, a, b in pairs if a != b
    )
    return KappaResult(
        coder_a=coder_a,
        coder_b=coder_b,
        kappa=kappa,
        observed=observed,
        expected=expected,
        n_units=n,
        disagreements=disagreements,
    )


def krippendorff_alpha_nominal(
    codes: Iterable[Code],
    coders: Collection[str] | None = None,
) -> AlphaResult:
    """Krippendorff's alpha for nominal labels over the given coders.

    Implementation follows the coincidence-matrix formulation. For each unit,
    every ordered pair of coders present on that unit contributes one
    coincidence; the nominal metric is 0 for equal labels and 1 otherwise:

        Do = (1/n) Σ_{c≠k} o_ck
        De = (1/(n(n−1))) Σ_c n_c (n − n_c),  with n_c the coincidence row sum
        α  = 1 − Do/De

    Pass ``coders`` to restrict the reliability set (e.g. humans only); by
    default every coder present in ``codes`` is included. Missing labels make
    a coder absent from a unit, so their absence shrinks that unit's
    coincidences instead of fabricating a label.
    """
    wanted = set(coders) if coders is not None else None
    observed_coders: set[str] = set()
    by_unit: dict[str, list[str]] = defaultdict(list)
    for code in codes:
        if code.label is None:
            continue
        if wanted is not None and code.coder not in wanted:
            continue
        observed_coders.add(code.coder)
        by_unit[code.unit].append(code.label)

    coincidence: dict[tuple[str, str], int] = defaultdict(int)
    for labels in by_unit.values():
        m = len(labels)
        for i in range(m):
            for j in range(m):
                if i == j:
                    continue
                coincidence[(labels[i], labels[j])] += 1

    n = sum(coincidence.values())
    if n == 0:
        selected = tuple(sorted(wanted)) if wanted else ()
        return AlphaResult(selected, None, 0.0, 0.0, 0, len(by_unit))

    observed = sum(count for (a, b), count in coincidence.items() if a != b) / n
    row_sums: dict[str, int] = defaultdict(int)
    for (a, _), count in coincidence.items():
        row_sums[a] += count
    expected = sum(count * (n - count) for count in row_sums.values()) / (n * (n - 1))
    alpha = 1.0 - observed / expected if expected > 0 else 1.0
    selected = tuple(sorted(wanted)) if wanted else tuple(sorted(observed_coders))
    return AlphaResult(
        coders=selected,
        alpha=alpha,
        observed_disagreement=observed,
        expected_disagreement=expected,
        n_coincidences=n,
        units=len(by_unit),
    )


def _is_model(coder: str, model_coders: Collection[str]) -> bool:
    if model_coders:
        return coder in model_coders
    return "model" in coder.lower()


def partition_coders(
    codes: Iterable[Code],
    model_coders: Collection[str] = (),
    *,
    kind_by_coder: Mapping[str, str] | None = None,
) -> tuple[list[str], list[str]]:
    """Split coder ids into ``(human, model)`` lists.

    Precedence: explicit ``model_coders``, then an optional ``kind_by_coder``
    map (the CSV ``kind`` column), then the documented heuristic (coder id
    contains the substring ``model``). Human and model ids never overlap.
    """
    all_coders = sorted({code.coder for code in codes})
    if model_coders:
        model = [c for c in all_coders if c in model_coders]
        return [c for c in all_coders if c not in model], model
    if kind_by_coder:
        human = [c for c in all_coders if kind_by_coder.get(c) == "human"]
        model = [c for c in all_coders if kind_by_coder.get(c) == "model"]
        if human and model:
            return human, model
    model = [c for c in all_coders if _is_model(c, ())]
    return [c for c in all_coders if c not in model], model


def agreement_report(
    codes: Iterable[Code],
    human_coders: Collection[str],
    model_coders: Collection[str] = (),
) -> dict[str, Any]:
    """Report human-human and human-model agreement without pooling the two.

    Returns a dict with two sections:

    * ``human_human``: pairwise kappas inside the human group plus one nominal
      alpha over all human coders.
    * ``human_model``: one pairwise kappa per (human, model) pair; model codes
      are never folded into the human alpha.

    ``model_coders`` may name the model explicitly; when empty, any coder whose
    id contains the substring ``model`` is treated as a model coder. Explicit
    values always win over the heuristic.
    """
    records = list(codes)
    human = [c for c in human_coders if any(code.coder == c for code in records)]

    human_pairs: dict[str, Any] = {}
    for i, first in enumerate(human):
        for second in human[i + 1 :]:
            human_pairs[f"{first}-{second}"] = cohens_kappa(records, first, second).as_dict()
    human_alpha = krippendorff_alpha_nominal(records, coders=human).as_dict()

    model_coders_list = [c for c in {code.coder for code in records} if _is_model(c, model_coders)]
    model_pairs: dict[str, Any] = {}
    for person in human:
        for model in model_coders_list:
            model_pairs[f"{person}-{model}"] = cohens_kappa(records, person, model).as_dict()

    return {
        "human_human": {
            "coders": human,
            "pairs": human_pairs,
            "alpha_nominal": human_alpha,
        },
        "human_model": {
            "coders": model_coders_list,
            "pairs": model_pairs,
            "note": "human and model codes are never pooled into a single "
            "alpha; each entry is one human-model pair.",
        },
    }


def codes_from_mapping(mapping: Mapping[str, Mapping[str, str | None]]) -> list[Code]:
    """Build codes from a ``{unit: {coder: label}}`` mapping (test convenience)."""
    return [
        Code(unit=unit, coder=coder, label=label)
        for unit, per_coder in mapping.items()
        for coder, label in per_coder.items()
    ]
