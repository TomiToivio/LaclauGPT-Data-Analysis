from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from laclaugpt_data_analysis.task_queue.leased_queue import LEASE_SECONDS, LeasedRedisStreamQueue
from laclaugpt_data_analysis.task_queue.models import TaskEnvelope

ROOT = Path(__file__).resolve().parents[1]
SUBMIT = ROOT / "scripts/roihu_submit_ai26_all.sh"


class RedisDouble:
    def __init__(self):
        self.keys = {}
        self.acks = []

    def set(self, key, token, *, nx, ex):
        assert nx and ex == LEASE_SECONDS
        if key in self.keys:
            return False
        self.keys[key] = token
        return True

    def xack(self, stream, group, message_id):
        self.acks.append(message_id)

    def eval(self, script, count, key, stream, token, group, message_id):
        assert count == 2
        if self.keys.get(key) == token:
            self.xack(stream, group, message_id)
            del self.keys[key]


def queue(redis, stream="ai26:tasks"):
    q = LeasedRedisStreamQueue.__new__(LeasedRedisStreamQueue)
    q.redis = redis
    q.stream = stream
    q.group = "analysis"
    q._leases = {}
    return q


def payload():
    task = TaskEnvelope(
        task_id="task-1",
        idempotency_key="handoff-1",
        project_id="ai26",
        run_id="run-1",
        task_type="analyze-record",
        record_ref="https://example.invalid/record",
        schema_version="1",
        config_revision="config",
        codebook_revision="codebook",
    )
    return {"task": json.dumps(task.to_dict())}


def test_duplicate_deliveries_cannot_run_simultaneously():
    redis = RedisDouble()
    a, b = queue(redis), queue(redis)
    assert a._decode_or_quarantine("1-0", payload()) is not None
    assert b._decode_or_quarantine("2-0", payload()) is None
    assert b._decode_or_quarantine("1-0", payload()) is None
    assert redis.acks == []
    a.ack("1-0")
    assert b._decode_or_quarantine("2-0", payload()) is not None


def test_expiry_and_delayed_release_does_not_delete_successor():
    redis = RedisDouble()
    a, b = queue(redis), queue(redis)
    assert a._decode_or_quarantine("1-0", payload())
    redis.keys.clear()  # Simulate Redis TTL after the hard worker deadline.
    assert b._decode_or_quarantine("2-0", payload())
    a.ack("1-0")
    assert len(redis.keys) == 1
    assert redis.acks == []


def test_distinct_run_stream_has_independent_lease():
    redis = RedisDouble()
    assert queue(redis)._decode_or_quarantine("1-0", payload())
    assert queue(redis, "other:tasks")._decode_or_quarantine("2-0", payload())


def test_dry_run_and_project_guard(tmp_path):
    config = tmp_path / "roihu.env"
    config.write_text(
        "LACLAUGPT_PROJECT_ID=ai26\n"
        "LACLAUGPT_RUN_ID=shared-run\n"
        "LACLAUGPT_PRIVATE_CONFIG_DIR=/unused\n"
        "LACLAUGPT_MONGODB_URI=mongodb://example.invalid\n"
        "LACLAUGPT_MONGODB_DATABASE=example\n"
        "LACLAUGPT_REDIS_URL=redis://example.invalid\n"
        "CSC_PROJECT=example\n"
        "LACLAUGPT_ROIHU_OLLAMA_BIN=/unused\n"
        "LACLAUGPT_AI26_SHARED_LEASE=1\n"
    )
    config.chmod(0o600)
    env = {**os.environ, "LACLAUGPT_ROIHU_ENV_FILE": str(config)}
    run = subprocess.run(
        ["bash", str(SUBMIT), "--dry-run"], env=env, capture_output=True, text=True
    )
    assert run.returncode == 0
    assert "no submission" in run.stdout
    assert "mongodb://example.invalid" not in run.stdout
    config.write_text(config.read_text().replace("PROJECT_ID=ai26", "PROJECT_ID=other"))
    run = subprocess.run(
        ["bash", str(SUBMIT), "--dry-run"], env=env, capture_output=True, text=True
    )
    assert run.returncode != 0
