"""Loading and selecting the EP24 dashboard rows (#1049).

`load_rows` reads a CSV with pandas as strings (keeping empty cells empty) and adds the
1-based input row number; `select_rows` returns the smoke / pilot / full row selection
balanced across Finland and Poland.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .records import clean


def load_rows(path: Path) -> list[dict[str, Any]]:
    import pandas as pd

    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    rows = []
    for index, raw in frame.iterrows():
        row = {str(key): clean(value) for key, value in raw.to_dict().items()}
        row["ep24_input_row"] = int(index) + 2
        rows.append(row)
    return rows


def select_rows(fi: list[dict[str, Any]], pl: list[dict[str, Any]], mode: str, n: int):
    if mode == "smoke":
        n = 2
    if mode in {"smoke", "pilot"}:
        return [*[("FI", row) for row in fi[:n]], *[("PL", row) for row in pl[:n]]]
    return [*[("FI", row) for row in fi], *[("PL", row) for row in pl]]
