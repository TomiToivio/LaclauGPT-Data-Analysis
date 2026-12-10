"""Classifier comparison against the keyword baseline (#273).

The harness answers one question with numbers a researcher can act on: **does an optional classifier
find the relevant posts the keyword baseline misses, and at what cost in precision?** Recall is
prioritised on purpose — a missed relevant post is an invisible hole in the corpus, while a false
positive is a post a human can later drop.

Inputs:

* a **labelled split** — JSONL with `source_id`, `label` (`relevant` / `irrelevant`), optional
  `language`. The labels are the researcher's; nothing here invents them.
* a **baseline** — the keyword/signifier matcher, i.e. Stage 0 without a model.
* an **adapter** — any callable `(text) -> score in [0, 1]`, e.g. an encoder, SetFit or a decision
  model.

Outputs: precision, recall, F1, accuracy, counts, and per-language recall. The threshold is a
parameter, not a magic number, so the recall/precision trade-off is visible instead of assumed.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

LABELS = {"relevant", "irrelevant"}


@dataclass(frozen=True)
class LabelledItem:
    source_id: str
    text: str
    label: str
    language: str = "und"


@dataclass(frozen=True)
class Scores:
    name: str
    tp: int
    fp: int
    fn: int
    tn: int

    @property
    def precision(self) -> float:
        total = self.tp + self.fp
        return self.tp / total if total else 0.0

    @property
    def recall(self) -> float:
        total = self.tp + self.fn
        return self.tp / total if total else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0

    @property
    def accuracy(self) -> float:
        total = self.tp + self.fp + self.fn + self.tn
        return (self.tp + self.tn) / total if total else 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "precision": round(self.precision, 3),
            "recall": round(self.recall, 3),
            "f1": round(self.f1, 3),
            "accuracy": round(self.accuracy, 3),
            "tp": self.tp,
            "fp": self.fp,
            "fn": self.fn,
            "tn": self.tn,
        }


def load_split(path: str | Path) -> list[LabelledItem]:
    items: list[LabelledItem] = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        if row.get("label") not in LABELS:
            raise ValueError(f"{path}:{number}: label must be one of {sorted(LABELS)}")
        items.append(
            LabelledItem(
                source_id=str(row.get("source_id") or ""),
                text=str(row.get("text") or ""),
                label=row["label"],
                language=str(row.get("language") or "und"),
            )
        )
    if not items:
        raise ValueError(f"{path}: the split is empty")
    return items


def score(
    items: Sequence[LabelledItem], predict: Callable[[LabelledItem], bool], *, name: str
) -> Scores:
    tp = fp = fn = tn = 0
    for item in items:
        positive = item.label == "relevant"
        predicted = bool(predict(item))
        if positive and predicted:
            tp += 1
        elif positive and not predicted:
            fn += 1
        elif not positive and predicted:
            fp += 1
        else:
            tn += 1
    return Scores(name=name, tp=tp, fp=fp, fn=fn, tn=tn)


def per_language_recall(
    items: Sequence[LabelledItem], predict: Callable[[LabelledItem], bool]
) -> dict[str, float]:
    by_language: dict[str, list[LabelledItem]] = {}
    for item in items:
        by_language.setdefault(item.language, []).append(item)
    out: dict[str, float] = {}
    for language, group in by_language.items():
        positives = [item for item in group if item.label == "relevant"]
        if not positives:
            continue
        found = sum(1 for item in positives if predict(item))
        out[language] = round(found / len(positives), 3)
    return out


def _surfaces(entries: Iterable[Mapping[str, Any]]) -> list[str]:
    """Every approved surface form in a codebook entry, in both languages."""
    surfaces: list[str] = []
    for entry in entries:
        for language in ("english", "finnish"):
            block = entry.get(language) or {}
            signifiers = block.get("signifiers") or {}
            for value in signifiers.values() if isinstance(signifiers, Mapping) else signifiers:
                if isinstance(value, str):
                    surfaces.append(value)
                elif isinstance(value, list | tuple):
                    surfaces.extend(str(item) for item in value)
    return [surface for surface in surfaces if surface]


def keyword_baseline(signifier_terms: Iterable[str]) -> Callable[[LabelledItem], bool]:
    """The deterministic baseline: any approved signifier surface present in the text."""
    terms = tuple(term.casefold() for term in signifier_terms if term)

    def predict(item: LabelledItem) -> bool:
        text = item.text.casefold()
        return any(term in text for term in terms)

    return predict


def adapter_at(adapter: Callable[[str], float], threshold: float) -> Callable[[LabelledItem], bool]:
    def predict(item: LabelledItem) -> bool:
        return adapter(item.text) >= threshold

    return predict


def compare(
    items: Sequence[LabelledItem],
    *,
    baseline: Callable[[LabelledItem], bool],
    adapter: Callable[[LabelledItem], bool] | None = None,
    baseline_name: str = "keyword-signifiers",
    adapter_name: str = "adapter",
) -> dict[str, Any]:
    report: dict[str, Any] = {
        "items": len(items),
        "positives": sum(1 for item in items if item.label == "relevant"),
        "baseline": score(items, baseline, name=baseline_name).as_dict(),
        "baseline_recall_by_language": per_language_recall(items, baseline),
    }
    if adapter is not None:
        report["adapter"] = score(items, adapter, name=adapter_name).as_dict()
        report["adapter_recall_by_language"] = per_language_recall(items, adapter)
        report["recall_gain"] = round(report["adapter"]["recall"] - report["baseline"]["recall"], 3)
        report["precision_change"] = round(
            report["adapter"]["precision"] - report["baseline"]["precision"], 3
        )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compare a classifier against the keyword baseline (#273)"
    )
    parser.add_argument(
        "--split", type=Path, required=True, help="JSONL: source_id, text, label, language"
    )
    parser.add_argument(
        "--signifiers", type=Path, required=True, help="shared codebook YAML (kind: sign)"
    )
    parser.add_argument("--threshold", type=float, default=0.5, help="adapter decision threshold")
    parser.add_argument("--adapter", default="", help="module:callable returning a score in [0,1]")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    from laclaugpt_data_analysis.stage0.ai26_screen import load_signifiers

    items = load_split(args.split)
    entries, _version = load_signifiers(str(args.signifiers))
    baseline = keyword_baseline(_surfaces(entries))

    adapter = None
    if args.adapter:
        module_name, _, attribute = args.adapter.partition(":")
        if not attribute:
            parser.error("--adapter must be module:callable")
        module = __import__(module_name, fromlist=[attribute])
        adapter = adapter_at(getattr(module, attribute), args.threshold)

    report = compare(items, baseline=baseline, adapter=adapter)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
