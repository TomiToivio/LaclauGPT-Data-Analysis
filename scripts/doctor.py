#!/usr/bin/env python3
"""Say what this checkout can actually do, before the code is blamed (#675 dev setup).

Answers the four questions that waste the most time when something behaves oddly: is the interpreter the
virtualenv one, is the package importable, is the tooling installed, and are the two local services reachable
with the credentials in the environment. Read-only; a missing service is reported, never raised.
"""

from __future__ import annotations

import os
import sys


def _line(label: str, value: str) -> None:
    print(f"{label:<12} {value}")


def main() -> int:
    _line("python", f"{sys.version.split()[0]} ({sys.executable})")
    try:
        import laclaugpt_data_analysis as package
    except Exception as exc:  # noqa: BLE001 - the doctor reports, it does not raise
        _line("package", f"NOT IMPORTABLE: {type(exc).__name__}: {exc}")
    else:
        _line("package", package.__file__)

    try:
        from importlib.metadata import version

        _line("tooling", f"pytest {version('pytest')} | ruff {version('ruff')}")
    except Exception as exc:  # noqa: BLE001 - a distribution lookup can fail for a missing package
        _line("tooling", f"MISSING: {type(exc).__name__} — run `make venv`")

    uri = os.environ.get("LACLAUGPT_MONGODB_URI", "")
    if not uri:
        _line("mongodb", "not configured (LACLAUGPT_MONGODB_URI unset)")
    else:
        try:
            from pymongo import MongoClient

            client = MongoClient(uri, serverSelectionTimeoutMS=2000)
            hello = client.admin.command("hello")
            database = os.environ.get("LACLAUGPT_MONGODB_DATABASE", "")
            _line(
                "mongodb",
                f"reachable: set={hello.get('setName')} primary={hello.get('isWritablePrimary')} db={database}",
            )
            client.close()
        except Exception as exc:  # noqa: BLE001
            _line("mongodb", f"UNREACHABLE: {type(exc).__name__}: {str(exc)[:80]}")

    url = os.environ.get("LACLAUGPT_REDIS_URL", "")
    if not url:
        _line("redis", "not configured (LACLAUGPT_REDIS_URL unset)")
    else:
        try:
            import redis

            client = redis.from_url(url, socket_connect_timeout=2)
            _line(
                "redis",
                f"reachable: {client.info('server').get('redis_version')} ping={client.ping()}",
            )
            client.close()
        except Exception as exc:  # noqa: BLE001
            _line("redis", f"UNREACHABLE: {type(exc).__name__}: {str(exc)[:80]}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
