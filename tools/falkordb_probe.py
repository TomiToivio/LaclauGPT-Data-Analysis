#!/usr/bin/env python3
"""Opt-in, read-only FalkorDB health probe (issue #173 prototype).

Exits 2 while the client is disabled, 1 on a failed connection/query, 0 on success. The output never
contains a password or row data.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from laclaugpt_data_analysis.falkordb_graph import (  # noqa: E402
    FalkorDBClient,
    FalkorDBConfig,
    FalkorDBDisabled,
    FalkorQueryError,
    RowLimitExceeded,
    UnsafeQueryError,
)


def main() -> int:
    config = FalkorDBConfig.from_env()
    if not config.enabled:
        print("FalkorDB prototype is disabled (set LACLAUGPT_FALKORDB_ENABLED=1 after approval)")
        return 2
    client = FalkorDBClient(config)
    try:
        status = client.health()
    except FalkorDBDisabled:
        print("disabled")
        return 2
    except (FalkorQueryError, RowLimitExceeded, UnsafeQueryError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(status, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
