"""One unparseable record must not stop the others, and a resume must not redo finished work (#359).

The owner decision of 2026-12-17 settles the policy: *absent input and optional-method failure only* are
non-blocking; **core output that stays invalid after the bounded repair/retry is an operational failure for
that record**, recorded with a sanitized reason, retried within a budget, then quarantined — while the other
records continue. The same decision asks for this verification at the queue level, using the existing runner
and with no change to locked logic.

So these tests drive the real `TaskWorker` against the in-memory queue and store, which is the same code path
the distributed worker uses, and measure four properties:

1. **Isolation** — a record whose handler raises does not prevent its neighbours from completing.
2. **Bounded retry, then dead-letter** — the attempt ceiling is respected; the failure is recorded with its
   exception class, never converted into a fabricated result.
3. **Resume** — re-publishing finished work yields `duplicate`, not a second analysis; the stored result is
   neither duplicated nor overwritten.
4. **No fabricated fields** — a failed task leaves a failure record and no result row, so a downstream reader
   cannot mistake an operational failure for a completed analysis.

Nothing here is a scientific abstention: an abstention is a schema-conforming output, and the decision says
plainly that it is not a substitute for unparseable text.
"""

from __future__ import annotations

from laclaugpt_data_analysis.task_queue.memory import InMemoryTaskQueue, InMemoryTaskStore
from laclaugpt_data_analysis.task_queue.models import TaskEnvelope
from laclaugpt_data_analysis.task_queue.worker import TaskWorker

PROVENANCE = {"worker": "synthetic", "model": "gemma4:test", "prompt_version": "synthetic-v1"}


def _task(n: int, *, attempt: int = 1) -> TaskEnvelope:
    return TaskEnvelope(
        task_id=f"task-{n}",
        idempotency_key=f"https://example.invalid/synthetic/{n}",
        project_id="synthetic",
        run_id="run-1",
        task_type="analysis",
        record_ref=f"https://example.invalid/synthetic/{n}",
        schema_version="canonical-1",
        config_revision="cfg-1",
        codebook_revision="cb-1",
        attempt=attempt,
    )


class UnparseableOutput(RuntimeError):
    """Stands in for a model whose structured output could not be repaired."""


def _handler(fail_on: set[str]):
    seen: list[str] = []

    def handle(task: TaskEnvelope):
        seen.append(task.idempotency_key)
        if task.idempotency_key in fail_on:
            raise UnparseableOutput(
                "structured parse failed after bounded repair: Expecting property name in double quotes"
            )
        return {"summary": f"analysis of {task.record_ref}", "stages": ["summary", "discourse"]}

    handle.seen = seen  # type: ignore[attr-defined]
    return handle


def _worker(queue, store, handler, *, max_attempts: int = 3) -> TaskWorker:
    return TaskWorker(
        queue=queue,
        durable_store=store,
        handler=handler,
        worker_id="worker-synthetic",
        provenance=PROVENANCE,
        max_attempts=max_attempts,
    )


def _drain(worker: TaskWorker, *, limit: int = 50) -> list[str]:
    outcomes: list[str] = []
    for _ in range(limit):
        outcome = worker.run_once()
        if outcome == "idle":
            break
        outcomes.append(outcome)
    return outcomes


def test_a_failing_record_does_not_stop_its_neighbours():
    queue, store = InMemoryTaskQueue(), InMemoryTaskStore()
    for n in (1, 2, 3):
        queue.publish(_task(n))
    bad = _task(2).idempotency_key
    outcomes = _drain(_worker(queue, store, _handler({bad})))

    assert outcomes.count("completed") == 2, (
        f"expected the two good records to complete, got {outcomes}"
    )
    assert set(store.results) == {_task(1).idempotency_key, _task(3).idempotency_key}
    assert bad not in store.results, "a failed record must not gain a result row"


def test_the_failure_is_recorded_with_its_class_and_no_invented_fields():
    queue, store = InMemoryTaskQueue(), InMemoryTaskStore()
    bad = _task(2).idempotency_key
    queue.publish(_task(2))
    _drain(_worker(queue, store, _handler({bad}), max_attempts=1))

    assert len(store.failures) == 1
    failure = store.failures[0]
    assert failure["error"].startswith("UnparseableOutput"), failure["error"]
    assert failure["provenance"] == PROVENANCE, (
        "a failure must carry the provenance that produced it"
    )
    assert "result" not in failure, "an operational failure is not a completed analysis"


def test_retry_stops_at_the_attempt_ceiling_and_dead_letters():
    queue, store = InMemoryTaskQueue(), InMemoryTaskStore()
    bad = _task(2).idempotency_key
    queue.publish(_task(2))
    outcomes = _drain(_worker(queue, store, _handler({bad}), max_attempts=3))

    assert outcomes == ["retry", "retry", "dead-letter"], outcomes
    assert len(queue.dead_letters) == 1
    assert queue.dead_letters[0]["error"].startswith("UnparseableOutput")
    assert not store.results
    attempts = [f["task"]["attempt"] for f in store.failures]
    assert attempts == [1, 2, 3], f"each attempt must be recorded once, got {attempts}"


def test_a_retried_record_goes_to_the_back_and_does_not_monopolise_the_queue():
    """A failing record must not starve its neighbours: the retry is republished at the tail.

    Measured order for one bad first record and two good ones with a two-attempt budget:
    retry (bad #1) -> completed (#2) -> completed (#3) -> dead-letter (bad #1, second attempt).
    The bad record is not retried in a tight loop ahead of the others, which is the isolation the owner
    asked to verify; and once its budget is spent the queue is empty rather than blocked.
    """
    queue, store = InMemoryTaskQueue(), InMemoryTaskStore()
    for n in (1, 2, 3):
        queue.publish(_task(n))
    bad = _task(1).idempotency_key
    outcomes = _drain(_worker(queue, store, _handler({bad}), max_attempts=2))

    assert outcomes == ["retry", "completed", "completed", "dead-letter"], outcomes
    assert queue.dead_letters and not queue.pending
    assert set(store.results) == {_task(2).idempotency_key, _task(3).idempotency_key}


def test_resume_republishes_finished_work_as_duplicate_not_a_second_analysis():
    queue, store = InMemoryTaskQueue(), InMemoryTaskStore()
    for n in (1, 3):
        queue.publish(_task(n))
    handler = _handler(set())
    _drain(_worker(queue, store, handler))
    first_pass_calls = len(handler.seen)

    for n in (1, 3):
        queue.publish(_task(n))
    outcomes = _drain(_worker(queue, store, handler))

    assert outcomes == ["duplicate", "duplicate"], outcomes
    assert len(handler.seen) == first_pass_calls, (
        "a resumed run must not re-analyse finished records"
    )
    assert len(store.results) == 2


def test_a_resumed_failed_record_is_retried_from_its_own_attempt_count():
    """Resume must continue the attempt budget rather than reset it to the first try."""
    queue, store = InMemoryTaskQueue(), InMemoryTaskStore()
    bad = _task(2).idempotency_key
    queue.publish(_task(2))
    _drain(_worker(queue, store, _handler({bad}), max_attempts=1))
    assert store.failures, "precondition: the first attempt failed"

    queue.publish(_task(2, attempt=2))
    outcomes = _drain(_worker(queue, store, _handler(set()), max_attempts=1))

    assert outcomes == ["completed"], outcomes
    assert bad in store.results
