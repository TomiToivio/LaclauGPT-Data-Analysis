"""Agreement metrics tests (roadmap backlog item 4).

A small synthetic double-coded sample (two human coders, one model coder) with
labels X/Y/Z over six units, the sixth unit missing one human label. Expected
values are hand-computed from the definitions -- see the inline comments -- and
pinned exactly, so a regression in either metric is caught, not re-derived.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from laclaugpt_data_analysis.agreement import (
    Code,
    agreement_report,
    codes_from_mapping,
    cohens_kappa,
    krippendorff_alpha_nominal,
    load_codes_csv,
    partition_coders,
)

ROOT_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"

# u1..u6; A/B are human coders, M is the model coder. On u6, B is missing.
SAMPLE = {
    "u1": {"A": "X", "B": "X", "M": "X"},
    "u2": {"A": "X", "B": "X", "M": "Y"},
    "u3": {"A": "Y", "B": "Y", "M": "Y"},
    "u4": {"A": "Y", "B": "Y", "M": "Z"},
    "u5": {"A": "X", "B": "Y", "M": "X"},
    "u6": {"A": "Y", "B": None, "M": "Y"},
}
CODES = codes_from_mapping(SAMPLE)


def pair(codes, a, b):
    return cohens_kappa(codes, a, b)


# --- Cohen's kappa ---------------------------------------------------------


def test_kappa_human_human_hand_computed():
    result = pair(CODES, "A", "B")
    # Units both coded: u1..u5 (u6 excluded because B missed it).
    # Observed agreement: u1,u2,u3,u4 agree, u5 differs -> 4/5 = 0.8
    # Marginals A: X=3,Y=2 -> 0.6/0.4; B: X=2,Y=3 -> 0.4/0.6
    # pe = 0.6*0.4 + 0.4*0.6 = 0.48
    # kappa = (0.8 - 0.48) / (1 - 0.48) = 0.615384...
    assert result.n_units == 5
    assert result.observed == pytest.approx(4 / 5)
    assert result.expected == pytest.approx(0.48)
    assert result.kappa == pytest.approx(8 / 13)


def test_kappa_human_model_hand_computed():
    result = pair(CODES, "A", "M")
    # All six units: u1,u3,u5,u6 agree; u2 (X vs Y), u4 (Y vs Z) differ -> 4/6
    # Marginals A: X=3,Y=3; M: X=2,Y=3,Z=1 -> pe = (3/6)(2/6)+(3/6)(3/6)=0.4166..
    # kappa = (2/3 - 5/12) / (1 - 5/12) = 3/7
    assert result.n_units == 6
    assert result.kappa == pytest.approx(3 / 7)


def test_kappa_missing_label_excludes_unit():
    result = pair(CODES, "B", "M")
    # B missed u6, so only u1..u5 are compared: u1,u3 agree; u2(YvsM X),u4(YvsZ),
    # u5(YvsX) differ -> po = 2/5; B marginals X=2,Y=3; M marginals X=2,Y=2,Z=1
    # pe = (2/5)(2/5) + (3/5)(2/5) + (0)(1/5) = 4/25+6/25 = 0.4
    # kappa = (0.4 - 0.4) / (1 - 0.4) = 0
    assert result.n_units == 5
    assert result.observed == pytest.approx(0.4)
    assert result.expected == pytest.approx(0.4)
    assert result.kappa == pytest.approx(0.0)


def test_kappa_single_unit_agreement_is_one():
    trivial = [Code("q1", "A", "X"), Code("q1", "B", "X")]
    result = pair(trivial, "A", "B")
    assert result.kappa == 1.0


def test_kappa_no_shared_units_is_none():
    disjoint = [Code("q1", "A", "X"), Code("q2", "B", "X")]
    result = pair(disjoint, "A", "B")
    assert result.kappa is None
    assert result.n_units == 0


def test_kappa_retains_disagreement_records():
    result = pair(CODES, "A", "B")
    assert [(d.unit, d.label_a, d.label_b) for d in result.disagreements] == [("u5", "X", "Y")]
    model_result = pair(CODES, "A", "M")
    assert {(d.unit, d.label_a, d.label_b) for d in model_result.disagreements} == {
        ("u2", "X", "Y"),
        ("u4", "Y", "Z"),
    }


# --- Krippendorff's nominal alpha -----------------------------------------


def test_alpha_two_humans_hand_computed():
    result = krippendorff_alpha_nominal(CODES, coders=["A", "B"])
    # Coincidence pairs over u1..u5 (u6 has only one human -> no coder pair):
    #   u1,u2: (X,X); u3,u4: (Y,Y); u5: (X,Y) and (Y,X)
    # since each unit with two coders contributes both orders:
    #   o_XX=4, o_YY=4, o_XY=1, o_YX=1,  n = 10
    # Do = (o_XY + o_YX)/n = 2/10 = 0.2
    # row sums: n_X = o_XX + o_XY = 5, n_Y = o_YX + o_YY = 5
    # De = [n_X(n-n_X) + n_Y(n-n_Y)] / [n(n-1)] = [5*5 + 5*5]/90 = 50/90 = 5/9
    # alpha = 1 - Do/De = 1 - 0.2/(5/9) = 1 - 0.36 = 0.64 = 16/25
    assert result.alpha == pytest.approx(16 / 25)
    # u6 has only one human coder (B missed it), so it is data but contributes
    # no coder pair: 6 units are observed, 5 of them yield coincidences.
    assert result.units == 6
    assert result.n_coincidences == 10
    assert result.coders == ("A", "B")


def test_alpha_three_coders_including_missing_label():
    result = krippendorff_alpha_nominal(CODES)
    # All three coders on u1..u5 (6 ordered pairs per unit), u6 has A and M
    # (2 ordered pairs). Total n = 5*6 + 2 = 32 coincidences.
    assert result.coders == ("A", "B", "M")
    assert result.n_coincidences == 32
    assert result.alpha is not None
    assert -1.0 <= result.alpha <= 1.0
    # The missing human on u6 does not fabricate a pair: u6 contributes
    # exactly the A-M pair twice, never a B pair.
    assert result.units == 6


def test_alpha_no_pairs_is_none():
    disjoint = [Code("q1", "A", "X"), Code("q2", "B", "X")]
    result = krippendorff_alpha_nominal(disjoint)
    assert result.alpha is None


def test_alpha_perfect_agreement_is_one():
    perfect = [Code(f"u{n}", "A", "X") for n in range(1, 4)] + [
        Code(f"u{n}", "B", "X") for n in range(1, 4)
    ]
    result = krippendorff_alpha_nominal(perfect)
    assert result.alpha == pytest.approx(1.0)


# --- Report separation: human codes vs model codes -------------------------


def test_report_keeps_human_and_model_results_separate():
    report = agreement_report(CODES, human_coders=["A", "B"], model_coders=["M"])
    human_human = report["human_human"]
    human_model = report["human_model"]
    # Human-human: only the two humans, with a pooled alpha over humans alone.
    assert set(human_human["coders"]) == {"A", "B"}
    assert set(human_model["coders"]) == {"M"}
    assert set(human_model["pairs"]) == {"A-M", "B-M"}
    # The human-only alpha must equal the hand-computed two-human value: it was
    # computed over humans only, never over the model.
    assert human_human["alpha_nominal"]["alpha"] == pytest.approx(16 / 25)
    # The model is not in the human alpha's coder list.
    assert "M" not in human_human["alpha_nominal"]["coders"]


# --- CSV loading and partition ---------------------------------------------


def test_load_codes_csv_normalizes_missing_and_kind(tmp_path):
    path = tmp_path / "codes.csv"
    path.write_text(
        "unit,coder,label,kind\nu1,A,X,human\nu2,A,,human\nu3,M,Y,model\n",
        encoding="utf-8",
    )
    codes = load_codes_csv(path)
    by_unit_coder = {(code.unit, code.coder): code.label for code in codes}
    assert by_unit_coder[("u1", "A")] == "X"
    assert by_unit_coder[("u2", "A")] is None  # empty label -> missing
    assert by_unit_coder[("u3", "M")] == "Y"
    assert partition_coders(codes, model_coders=["M"]) == (["A"], ["M"])


def test_partition_heuristic_detects_model_substring():
    codes = [Code("u1", "human-1", "X"), Code("u1", "model-7b", "Y")]
    human, model = partition_coders(codes)
    assert human == ["human-1"]
    assert model == ["model-7b"]


def test_partition_explicit_model_coders_override_heuristic():
    codes = [Code("u1", "claude", "X"), Code("u1", "claude-2", "Y")]
    human, model = partition_coders(codes, model_coders=["claude-2"])
    assert human == ["claude"]
    assert model == ["claude-2"]


def test_matrix_values_round_trip():
    for result in (pair(CODES, "A", "B"), pair(CODES, "A", "M"), pair(CODES, "B", "M")):
        payload = result.as_dict()
        assert json.dumps(payload)  # serializable
        assert payload["n_units"] == result.n_units


# --- CLI end-to-end --------------------------------------------------------


def _write_sample_csv(path, model_coder="M"):
    lines = ["unit,coder,label"]
    for unit, per_coder in SAMPLE.items():
        for coder, label in per_coder.items():
            lines.append(f"{unit},{coder},{label or ''}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_cli_reports_human_human_and_human_model(tmp_path, capsys):
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "agreement_report", ROOT_SCRIPTS / "agreement_report.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    csv_path = _write_sample_csv(tmp_path / "codes.csv")
    code = module.main(["--codes", str(csv_path), "--model-coders", "M"])
    assert code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["coders"] == {"human": ["A", "B"], "model": ["M"]}
    assert report["human_human"]["pairs"]["A-B"]["kappa"] == pytest.approx(8 / 13, abs=1e-6)
    assert report["human_human"]["alpha_nominal"]["alpha"] == pytest.approx(16 / 25, abs=1e-6)
    assert set(report["human_model"]["pairs"]) == {"A-M", "B-M"}
    assert report["human_model"]["pairs"]["A-M"]["kappa"] == pytest.approx(3 / 7, abs=1e-6)


def test_cli_rejects_missing_codes_file(tmp_path, capsys):
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "agreement_report", ROOT_SCRIPTS / "agreement_report.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    code = module.main(["--codes", str(tmp_path / "absent.csv")])
    assert code == 2
    assert "cannot read codes CSV" in capsys.readouterr().err
