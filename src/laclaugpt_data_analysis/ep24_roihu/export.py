"""CSV export of the EP24 Roihu state (#1049).

`export` writes finland.csv, poland.csv, combined.csv, failures.csv and
legacy_comparison.csv into the private data directory and delegates the Phase 2
exports, returning the output paths.
"""

from __future__ import annotations

from pathlib import Path

from ..ep24_phase2 import export_phase2
from .state import EP24State


def export(state: EP24State, paths: dict[str, Path], *, phase2_fingerprint: str) -> dict[str, str]:
    import pandas as pd

    rows = state.rows()
    frame = pd.DataFrame(rows)
    outputs: dict[str, str] = {}
    for code, name in (("FI", "finland.csv"), ("PL", "poland.csv")):
        path = paths["data"] / name
        frame.loc[frame["ep24_country"] == code].to_csv(path, index=False)
        outputs[code] = str(path)
    combined = paths["data"] / "combined.csv"
    frame.to_csv(combined, index=False)
    outputs["combined"] = str(combined)
    with state.connect() as db:
        failures = [dict(row) for row in db.execute("SELECT * FROM failures")]
    failure_path = paths["data"] / "failures.csv"
    pd.DataFrame(failures).to_csv(failure_path, index=False)
    outputs["failures"] = str(failure_path)
    comparison = [
        {
            "ep24_record_id": row["ep24_record_id"],
            "country": row["ep24_country"],
            "legacy_json": row.get("ep24_postprocess_json", ""),
            "analysis_json": row.get("ep24_analysis_json", ""),
            "preanalysis_json": row.get("ep24_preanalysis_json", ""),
        }
        for row in rows
    ]
    comparison_path = paths["data"] / "legacy_comparison.csv"
    pd.DataFrame(comparison).to_csv(comparison_path, index=False)
    outputs["legacy_comparison"] = str(comparison_path)
    outputs.update(export_phase2(state.path, paths, fingerprint=phase2_fingerprint))
    return outputs
