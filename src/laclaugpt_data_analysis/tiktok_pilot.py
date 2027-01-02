"""Fail-closed routing for the AI26 TikTok convenience sample (#650)."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from .canonical import CanonicalRecord
from .checksums import sha256_file

SAMPLE = "ai26_tiktok_multimodal_test"
RUN = "roihu-test-tiktok-pilot-"


def pilot_run(run_id: str) -> bool:
    return run_id.startswith(RUN)


def require_roihu() -> None:
    """Require explicit profile and a scheduler-confirmed local allocation."""
    if (
        os.getenv("LACLAUGPT_RUNTIME_PROFILE") != "roihu"
        or os.getenv("LACLAUGPT_PROFILE") != "roihu-ep24-models"
        or not pilot_run(os.getenv("LACLAUGPT_RUN_ID", ""))
        or not os.getenv("SLURM_JOB_ID", "").isdigit()
    ):
        raise ValueError("TikTok pilot requires the isolated CSC Roihu Slurm profile")
    try:
        job = subprocess.check_output(
            ["scontrol", "show", "job", os.environ["SLURM_JOB_ID"], "-o"],
            text=True,
            timeout=10,
        )
        nodes = subprocess.check_output(
            ["scontrol", "show", "hostnames", os.environ["SLURM_JOB_NODELIST"]],
            text=True,
            timeout=10,
        ).splitlines()
        import platform
        import socket

        if (
            platform.machine() != "aarch64"
            or socket.gethostname().split(".")[0] not in nodes
            or "JobState=RUNNING" not in job
            or f"UserId={os.environ['USER']}(" not in job
        ):
            raise ValueError("TikTok pilot requires an active local Roihu allocation")
    except (OSError, KeyError, subprocess.SubprocessError) as exc:
        raise ValueError("Cannot verify Roihu allocation") from exc


def scoped_query(query: dict, run_id: str) -> dict:
    """Inject TikTok pilot collection constraint into MongoDB queries when running as a pilot."""
    if query.get("project_id") != "ai26":
        return query
    if pilot_run(run_id):
        require_roihu()
        return {
            **query,
            "handoff.collection_id": SAMPLE,
            "source.platform": "tiktok",
            "handoff.reason": "media_ready",
        }
    return {
        **query,
        "$nor": [
            {"handoff.collection_id": SAMPLE},
            {"collection_id": SAMPLE},
            {"source.raw_metadata.collection_id": SAMPLE},
            {"source.extensions.collection_id": SAMPLE},
        ],
    }


def is_pilot(record: CanonicalRecord) -> bool:
    """Return True when this record belongs to the TikTok pilot collection."""
    return any(
        metadata.get("collection_id") == SAMPLE
        for metadata in (record.source.raw_metadata, record.source.extensions, record.legacy)
    )


def check_record(record: CanonicalRecord, *, materialized: bool = True) -> None:
    """Validate a TikTok pilot record for platform correctness and materialization."""
    if not is_pilot(record):
        return
    require_roihu()
    if record.source.platform != "tiktok":
        raise ValueError("Invalid pilot source platform")
    videos = [
        m
        for m in record.content.media_references
        if m.kind.casefold() == "video" or m.media_type.casefold().startswith("video")
    ]
    if not videos:
        raise ValueError("Pilot requires video")
    for media in videos:
        checksum = (media.checksum or "").removeprefix("sha256:")
        size = media.metadata.get("byte_size")
        if (
            not (media.object_ref or "").startswith("s3://")
            or not re.fullmatch(r"[a-fA-F0-9]{64}", checksum)
            or type(size) is not int
            or size <= 0
            or media.metadata.get("download_status") != "completed"
        ):
            raise ValueError("Pilot video is not durably verified")
        if materialized:
            path = Path(media.local_ref or "")
            if (
                not path.is_file()
                or path.stat().st_size != size
                or sha256_file(path) != checksum.lower()
            ):
                raise ValueError("Pilot staged video failed integrity checks")
