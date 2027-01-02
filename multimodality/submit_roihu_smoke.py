"""Submit the Roihu connectivity smoke job from an authorized workstation.

Use an explicit receipt to prevent blind resubmission after an ambiguous error.
No research records, tokens or database connection strings enter job arguments.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

API = "https://api.roihu.csc.fi/v1"
TEMPLATE = Path(__file__).with_name("roihu_connectivity.slurm")


class TokenAuth:
    def get_access_token(self) -> str:
        token = os.environ.get("FIRECREST_TOKEN")
        if not token:
            raise RuntimeError("FirecREST token not configured")
        return token


def render(account: str, partition: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", account):
        raise ValueError("invalid account")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", partition):
        raise ValueError("invalid partition")
    return TEMPLATE.read_text(encoding="utf-8").replace(
        "#SBATCH --job-name=multimodality-connectivity",
        f"#SBATCH --account={account}\n#SBATCH --partition={partition}\n"
        "#SBATCH --job-name=multimodality-connectivity",
        1,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True)
    parser.add_argument("--partition", required=True)
    parser.add_argument("--system", choices=("cpu", "gpu"), default="cpu")
    parser.add_argument("--work-dir", required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--submit", action="store_true", help="Actually submit one smoke job")
    args = parser.parse_args(argv)
    script = render(args.account, args.partition)
    env = {"CSC_ENV_INIT_NON_INTERACTIVE": "yes"}
    for key in ("STAGE1_CHECKOUT", "STAGE1_PYTHON", "STAGE1_REVISION", "STAGE1_ENV_FILE"):
        if not os.getenv(key):
            parser.error(f"{key} must be configured")
        env[key] = os.environ[key]
    if not args.submit:
        print("dry_run: job prepared; no submission")
        return 0
    if not os.getenv("FIRECREST_TOKEN"):
        parser.error("configure FirecREST token privately on authorized workstation")
    from firecrest.v2 import Firecrest

    # Reserve the receipt before the network call. An unknown submission outcome
    # requires operator reconciliation using job_info, not automatic retry.
    os.umask(0o077)
    args.receipt.parent.mkdir(parents=True, exist_ok=True)
    try:
        with args.receipt.open("x", encoding="utf-8") as handle:
            json.dump({"state": "submitting", "system": args.system}, handle)
    except FileExistsError:
        print("receipt exists; reconcile previous attempt before resubmitting")
        return 1
    try:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "connectivity.slurm"
            path.write_text(script, encoding="utf-8")
            client = Firecrest(firecrest_url=API, authorization=TokenAuth())
            job = client.submit(
                system_name=args.system,
                working_dir=args.work_dir,
                script_local_path=str(path),
                env_vars=env,
            )
        job_id = str(job["jobId"])
        args.receipt.write_text(
            json.dumps({"state": "submitted", "system": args.system, "job_id": job_id}),
            encoding="utf-8",
        )
    except Exception as exc:
        print(f"submission outcome uncertain: {type(exc).__name__}; reconcile receipt")
        return 1
    print(f"submitted job_id={job_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
