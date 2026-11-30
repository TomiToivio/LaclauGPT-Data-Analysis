"""Read-only preflight for the shared, text-only AI26 Roihu worker."""

from __future__ import annotations

import os
from pathlib import Path

from .config import load_settings
from .distributed_worker import WorkerBinding, _load_project_config
from .storage import mongo_client, redis_client


def main() -> int:
    settings = load_settings()
    if (
        settings.project_id != "ai26"
        or settings.storage != "distributed"
        or settings.data_backend != "mongodb"
        or settings.cache_backend != "redis"
        or settings.object_backend != "local"
        or settings.object_store_required
        or not settings.mongo_url
        or not settings.redis_url
        or os.environ.get("LACLAUGPT_AI26_SHARED_LEASE") != "1"
    ):
        raise ValueError("shared Roihu worker requires AI26 MongoDB/Redis text-only settings")
    root = Path(os.environ["LACLAUGPT_PRIVATE_CONFIG_DIR"])
    binding = WorkerBinding.build(
        manifest_path=root / "run-manifest.json",
        private_root=root,
        private_config=root / "analysis.json",
        codebook=root / "codebook.json",
    )
    binding.validate_runtime_code()
    if binding.manifest.run_id != os.environ["LACLAUGPT_RUN_ID"]:
        raise ValueError("shared run ID does not match frozen manifest")
    if _load_project_config(binding.private_config).get("media_analysis_enabled") is True:
        raise ValueError("media-enabled configuration is not supported on AI26 Roihu")
    with mongo_client(settings.mongo_url) as mongo:
        mongo.admin.command("ping")
        names = settings.distributed_namespace
        for name in ("records", "analysis_results"):
            mongo[settings.mongo_database][names.mongo_collection(name)].find_one(
                {"project_id": "ai26"}, {"_id": 1}
            )
    redis_client(settings.redis_url).ping()
    print("AI26 shared preflight passed (MongoDB, Redis, frozen manifest, text-only)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
