"""Check approved MongoDB and Redis access from a worker, without source data."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from uuid import uuid4


def mongo_probe(uri: str, database: str, *, write: bool) -> None:
    from pymongo import MongoClient

    with MongoClient(
        uri, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000, socketTimeoutMS=5000
    ) as client:
        client.admin.command("ping")
        if not write:
            return
        collection = client[database]["multimodality_connectivity_probe"]
        key = uuid4().hex
        try:
            collection.insert_one({"_id": key, "checked_at": datetime.now(timezone.utc)})
            if collection.find_one({"_id": key}) is None:
                raise RuntimeError("probe read failed")
        finally:
            collection.delete_one({"_id": key})


def redis_probe(uri: str, *, write: bool) -> None:
    from redis import Redis

    with Redis.from_url(uri, socket_connect_timeout=5, socket_timeout=5) as client:
        if not client.ping():
            raise RuntimeError("ping failed")
        if write:
            key = "laclaugpt:multimodality:probe:" + uuid4().hex
            try:
                if not client.set(key, "ok", nx=True, ex=60):
                    raise RuntimeError("probe write failed")
                if client.get(key) != b"ok":
                    raise RuntimeError("probe read failed")
            finally:
                client.delete(key)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write-test",
        action="store_true",
        help="Use a dedicated temporary test record/key, then remove it",
    )
    args = parser.parse_args(argv)
    mongo = os.getenv("LACLAUGPT_MONGODB_URI")
    database = os.getenv("LACLAUGPT_MONGODB_DB", "laclaugpt")
    redis = os.getenv("LACLAUGPT_REDIS_URL") or os.getenv("REDIS_URL")
    checks = [
        ("mongo", mongo, lambda uri: mongo_probe(uri, database, write=args.write_test)),
        ("redis", redis, lambda uri: redis_probe(uri, write=args.write_test)),
    ]
    failed = False
    for name, uri, check in checks:
        if not uri:
            print(f"{name}=not_configured", flush=True)
            failed = True
            continue
        try:
            check(uri)
        except Exception as exc:
            # Connection errors may include addresses or credentials.
            print(f"{name}=failed error={type(exc).__name__}", flush=True)
            failed = True
        else:
            print(f"{name}=ok mode={'read_write' if args.write_test else 'ping'}", flush=True)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
