"""Frozen run manifest, worker binding and the runtime/config verification helpers the worker relies on."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import socket
import subprocess
import traceback
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

from .. import roihu_profile
from ..canonical import SCHEMA_VERSION
from ..checksums import sha256_file
from ..config import Settings
from ..llm.base import (
    generation_fingerprint,
)
from ..llm.ollama import (
    LLM_ENDPOINT_ENV_ALIAS,
    LLM_HOST_ENV,
    configured_llm_modes,
)
from ..llm.structured_output import effective_structured_options
from ..task_queue import (
    TaskEnvelope,
)

AI26_MODEL = "gemma4:12b"

#: The prompt identity the worker's stages run under. It must match the default of
#: ``stages.runner.run_canonical_pipeline``; a changed prompt version invalidates resume.
# #458 / D6: bumped because the evidence instruction changed what the model is asked
# for. A run recorded as v1 was made under the paraphrase-tolerant instruction, so the
# two must never be pooled when evidence quality is measured.
AI26_PROMPT_VERSION = "canonical-pipeline-v2"

_SOURCE_TREE_ROOTS = ("src",)

_SOURCE_TREE_SUFFIXES = (".py",)


def exception_site(exc: BaseException) -> str:
    """Name where an exception was raised, without quoting its message.

    ``module.py:function:line`` is enough to find a failing write; exception text can carry
    private source material, so it is never logged (#515, #553).
    """
    frames = traceback.extract_tb(exc.__traceback__)
    if not frames:
        return "unknown"
    frame = frames[-1]
    return f"{Path(frame.filename).name}:{frame.name}:{frame.lineno}"


def ai26_generation_fingerprint(
    *, model: str = AI26_MODEL, prompt_version: str = AI26_PROMPT_VERSION
) -> str:
    """Fingerprint of the generation settings this worker will actually use.

    Covers the model, the configured mode, every effective generation option (merged
    defaults plus the structured-output budgets, read from the environment) and the
    prompt version. Read-only and network-free: it never probes the endpoint.
    """
    configured = configured_llm_modes()
    mode = configured[0][1] if configured else "local"
    return generation_fingerprint(
        model=model,
        options=effective_structured_options(),
        mode=mode,
        prompt_version=prompt_version,
    )


def _sha256(path: Path) -> str:
    """Hash a frozen input file with the repository's shared checksum helper.

    Preserve this worker-local entry point for existing manifest-validation callers.
    """
    return sha256_file(path)


def _load_project_config(path: Path) -> dict[str, Any]:
    """Read the frozen private project configuration, failing closed on invalid input."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"private project config is unreadable or malformed: {path}") from exc
    if not isinstance(payload, dict):
        raise ValueError("private project config must be a JSON object")
    return payload


def _inside(root: Path, path: Path) -> Path:
    root = root.resolve()
    resolved = path.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"private runtime file must be inside {root}") from exc
    if not resolved.is_file():
        raise ValueError(f"private runtime file does not exist: {resolved}")
    return resolved


def _runtime_public_git_sha() -> str:
    """Resolve the checked-out public code revision without leaking repository data."""
    explicit = os.environ.get("LACLAUGPT_PUBLIC_GIT_SHA", "").strip()
    if explicit:
        return explicit
    repo_root = Path(__file__).resolve().parents[3]
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_root,
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError(
            "cannot determine public Git SHA; set LACLAUGPT_PUBLIC_GIT_SHA explicitly"
        ) from exc
    sha = completed.stdout.strip()
    if not sha:
        raise ValueError("cannot determine public Git SHA")
    return sha


def collection_records_name(settings: Settings) -> str:
    """Collection's published Mongo handoff lives in the project ``records`` collection."""
    return settings.distributed_namespace.mongo_collection("records")


@dataclass(frozen=True, slots=True)
class FrozenRunManifest:
    project_id: str
    run_id: str
    schema_version: str
    config_sha256: str
    codebook_sha256: str
    model: str
    public_git_sha: str
    source_tree_sha256: str = ""
    # Which effective codebook produced the analysis, and what it was assembled
    # from. Absent in manifests frozen before issue #459; the layer list is then
    # empty and the merged identity still comes from the loaded codebook.
    codebook_fingerprint: str = ""
    codebook_id: str = ""
    codebook_version: str = ""
    codebook_layers: tuple[dict[str, Any], ...] = ()

    @classmethod
    def load(cls, path: str | Path) -> FrozenRunManifest:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        known = {field.name for field in fields(cls)}
        return cls(**{key: value for key, value in payload.items() if key in known})


def _source_tree_sha256(repo_root: Path | None = None) -> str:
    root = repo_root or Path(__file__).resolve().parents[3]
    digest = hashlib.sha256()
    files: list[Path] = []
    for top in _SOURCE_TREE_ROOTS:
        base = root / top
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if path.is_file() and path.suffix in _SOURCE_TREE_SUFFIXES:
                files.append(path)
    for path in sorted(files, key=lambda item: item.as_posix()):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class WorkerBinding:
    manifest: FrozenRunManifest
    manifest_path: Path
    private_config: Path
    codebook: Path
    worker_id: str

    @classmethod
    def build(
        cls,
        *,
        manifest_path: str | Path,
        private_root: str | Path,
        private_config: str | Path,
        codebook: str | Path,
        worker_id: str | None = None,
    ) -> WorkerBinding:
        root = Path(private_root)
        if not root.exists() or not root.is_dir():
            raise ValueError("LACLAUGPT_PRIVATE_CONFIG_DIR must name an existing directory")
        manifest_file = _inside(root, Path(manifest_path))
        config_path = _inside(root, Path(private_config))
        codebook_path = _inside(root, Path(codebook))
        manifest = FrozenRunManifest.load(manifest_file)
        binding = cls(
            manifest=manifest,
            manifest_path=manifest_file,
            private_config=config_path,
            codebook=codebook_path,
            worker_id=worker_id or f"{socket.gethostname()}-{os.getpid()}",
        )
        binding.validate_files()
        return binding

    def validate_files(self) -> None:
        manifest = self.manifest
        if manifest.project_id != "ai26":
            raise ValueError("AI26 integration worker requires project_id=ai26")
        if manifest.schema_version != SCHEMA_VERSION:
            raise ValueError(
                f"schema mismatch: manifest={manifest.schema_version} runtime={SCHEMA_VERSION}"
            )
        roihu_profile.validate_run(manifest.run_id)
        # In QWENCLOUD/external-LLM mode the manifest model differs from the local pin.
        _qwen_cloud = (
            os.environ.get("LACLAUGPT_LLM_ALLOW_QWENCLOUD", "0") == "1"
            or os.environ.get("LACLAUGPT_LLM_MODE", "") == "qwen-cloud"
        )
        if not _qwen_cloud:
            expected_model = roihu_profile.model_for("discourse", AI26_MODEL)
            if manifest.model != expected_model:
                raise ValueError(f"AI26 distributed test requires model {expected_model}")
        if _sha256(self.private_config) != manifest.config_sha256:
            raise ValueError("private config hash does not match frozen run manifest")
        if _sha256(self.codebook) != manifest.codebook_sha256:
            raise ValueError("codebook hash does not match frozen run manifest")

    def validate_runtime_code(self) -> None:
        frozen_tree = (self.manifest.source_tree_sha256 or "").strip()
        if frozen_tree:
            runtime_tree = _source_tree_sha256()
            if runtime_tree == frozen_tree:
                return
            raise ValueError(
                "analysed source tree has changed since the run was frozen: "
                f"manifest={frozen_tree} runtime={runtime_tree}. "
                "Re-freeze the run with laclaugpt-freeze-ai26 before analysing."
            )
        runtime_sha = _runtime_public_git_sha()
        if runtime_sha != self.manifest.public_git_sha:
            raise ValueError(
                "public Git SHA does not match frozen run manifest: "
                f"manifest={self.manifest.public_git_sha} runtime={runtime_sha}. "
                "Re-freeze the run with laclaugpt-freeze-ai26 before analysing."
            )

    def validate_task(self, task: TaskEnvelope) -> None:
        manifest = self.manifest
        checks = {
            "project_id": (task.project_id, manifest.project_id),
            "run_id": (task.run_id, manifest.run_id),
            "schema_version": (task.schema_version, manifest.schema_version),
            "config_revision": (task.config_revision, manifest.config_sha256),
            "codebook_revision": (task.codebook_revision, manifest.codebook_sha256),
        }
        mismatches = [name for name, pair in checks.items() if pair[0] != pair[1]]
        if mismatches:
            raise ValueError("task/run manifest mismatch: " + ", ".join(mismatches))
        if task.task_type != "analyze-record":
            raise ValueError(f"unsupported task type: {task.task_type}")

    def task_from_handoff(self, handoff: dict[str, Any]) -> TaskEnvelope:
        if str(handoff.get("status") or "") != "ready":
            raise ValueError("only ready Collection handoffs may be queued")
        source_url = str(handoff.get("source_url") or "")
        handoff_key = str(handoff.get("handoff_key") or "")
        # Collection run_id identifies the ingestion/capture run, not the frozen
        # analysis run. Task identity is always assigned from the analysis manifest.
        # Existing browser captures must not be mutated to make them seedable.
        if not source_url or not handoff_key:
            raise ValueError("ready handoff needs source_url and handoff_key")
        task = TaskEnvelope(
            task_id=f"analysis:{handoff_key}",
            idempotency_key=handoff_key,
            project_id=self.manifest.project_id,
            run_id=self.manifest.run_id,
            task_type="analyze-record",
            record_ref=source_url,
            schema_version=self.manifest.schema_version,
            config_revision=self.manifest.config_sha256,
            codebook_revision=self.manifest.codebook_sha256,
        )
        task.validate()
        return task

    def provenance(self) -> dict[str, str]:
        manifest = self.manifest
        return {
            "run_id": manifest.run_id,
            "worker_id": self.worker_id,
            "model": manifest.model,
            "public_git_sha": manifest.public_git_sha,
            "schema_version": manifest.schema_version,
            "config_sha256": manifest.config_sha256,
            "codebook_sha256": manifest.codebook_sha256,
        }


def enforce_local_model(manifest: FrozenRunManifest) -> None:
    """Refuse to start a worker that cannot honestly serve every task.

    These checks run before the first claim, so a misconfigured worker exits without
    taking work it cannot finish. The provider dependency is one of them: without the
    ``ollama`` package every call raises lazily *after* the task has been claimed, which
    turns one configuration error into a claimed-then-failed task (issue #372, upstream
    #292/#293: the preflight must name the missing dependency, not discover it mid-run).
    """
    roihu_profile.validate_run(manifest.run_id)
    # Explicit Qwen Cloud override — bypasses all local-mode checks
    qwencloud_flag = os.environ.get("LACLAUGPT_LLM_ALLOW_QWENCLOUD", "").strip().casefold()
    if qwencloud_flag in {"1", "true", "yes", "on"}:
        api_key = os.environ.get("LACLAUGPT_QWENCLOUD_API_KEY") or os.environ.get(
            "DASHSCOPE_API_KEY", ""
        )
        if not api_key:
            raise ValueError(
                "Qwen Cloud mode requires LACLAUGPT_QWENCLOUD_API_KEY or DASHSCOPE_API_KEY"
            )
        base_url = os.environ.get("LACLAUGPT_QWENCLOUD_BASE_URL") or os.environ.get(
            "DASHSCOPE_BASE_URL", ""
        )
        if not base_url:
            raise ValueError(
                "Qwen Cloud mode requires LACLAUGPT_QWENCLOUD_BASE_URL or DASHSCOPE_BASE_URL"
            )
        model = os.environ.get("LACLAUGPT_QWENCLOUD_MODEL", "qwen3.8-flash")
        os.environ["LLM_MODE"] = "external"
        os.environ["LACLAUGPT_LLM_MODE"] = "qwen-cloud"
        os.environ["LACLAUGPT_LLM_MODEL"] = model
        os.environ["LLM_ALLOW_CLOUD_FALLBACK"] = "0"
        return  # Skip remaining local-mode enforcement
    expected_model = roihu_profile.model_for("discourse", AI26_MODEL)
    if manifest.model != expected_model:
        raise ValueError(f"AI26 distributed test requires model {expected_model}")
    if importlib.util.find_spec("ollama") is None:
        raise ValueError(
            "the ollama package is required for the AI26 worker; "
            "install it with pip install -e '.[ollama]' before claiming tasks"
        )
    for name, mode in configured_llm_modes():
        if mode != "local":
            raise ValueError(
                f"AI26 distributed test forbids cloud/external Ollama mode: {name}={mode}"
            )
    fallback = os.environ.get("LLM_ALLOW_CLOUD_FALLBACK", "").strip().casefold()
    if fallback in {"1", "true", "yes", "on"}:
        raise ValueError("AI26 distributed test forbids cloud fallback")
    configured_model = (
        os.environ.get("LACLAUGPT_LLM_MODEL")
        or os.environ.get("LACLAUGPT_OLLAMA_MODEL")
        or os.environ.get("OLLAMA_MODEL")
        or expected_model
    )
    if configured_model != expected_model:
        raise ValueError(f"configured Ollama model must be {expected_model}")
    os.environ["LLM_MODE"] = "local"
    os.environ["LACLAUGPT_LLM_MODE"] = "local-ollama"
    os.environ["LLM_ALLOW_CLOUD_FALLBACK"] = "0"
    os.environ["LACLAUGPT_LLM_MODEL"] = expected_model
    os.environ["LACLAUGPT_OLLAMA_MODEL"] = expected_model
    endpoint = os.environ.get(LLM_ENDPOINT_ENV_ALIAS, "").strip()
    if endpoint and not os.environ.get(LLM_HOST_ENV, "").strip():
        os.environ[LLM_HOST_ENV] = endpoint


def _int_env(name: str, default: int) -> int:
    raw = os.environ.get(f"LACLAUGPT_{name}", "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default
