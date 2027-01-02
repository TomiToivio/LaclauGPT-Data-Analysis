"""EP24 Finland/Poland full multimodal Phase 2 reprocessing for CSC Roihu.

Phase 1 remains the evidence-grounded social-semiotic and Laclaudian core.
Phase 2 consumes its outputs and adds DNA statements, SNA and RDF.

This study-specific runner stays isolated from the Phase 0 core. It uses local
files + SQLite + CSV, materializes media before inference, preserves original
and derived representations separately, runs the descriptive Phase 1
social-semiotic pass before discourse analysis, and never uses MongoDB, Redis,
or cloud fallback.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import shutil
import sqlite3
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..ep24_phase2 import (
    PHASE2_PROMPT_VERSION,
    code_dna_statements,
    ensure_phase2_tables,
    export_phase2,
    persist_statements,
)
from ..hungary26_roihu import (
    build_store,
    extract_keyframes,
    normalize_object_ref,
    ollama_chat,
    sha256_file,
)
from ..roihu_common import (
    git_sha,
    sha256_text,
    stable_json,
)
from ..social_semiotic import (
    MultimodalSummaryProposal,
    assert_preanalysis_boundary,
)
from ..staging import (
    MediaStager,
    StagingPolicy,
)
from .analysis import (
    run_discourse,
    run_preanalysis,
)
from .cli import (
    main,
)
from .codebooks import (
    _book_item,
    load_private_codebooks,
    match_codebook,
)
from .constants import (
    DEFAULT_MODEL,
    DEFAULT_PRIVATE_ROOT,
    MEDIA_FIELDS,
    OCR_FIELDS,
    POLITICAL_PREANALYSIS_KEYS,
    PREANALYSIS_PROMPT_VERSION,
    PROMPT_VERSION,
    STAGES,
    TEXT_FIELDS,
    URL_FIELDS,
)
from .export import (
    export,
)
from .media import (
    _is_image,
    _is_video,
    _materialize_local,
    _media_mapping,
    derive_frames,
    existing_representations,
    materialize_media,
    maybe_transcribe_audio,
    resolve_media_ref,
)
from .paths import (
    ensure_private_layout,
    load_yaml,
    private_paths,
)
from .prompts import (
    ANALYSIS_KEYS,
    DISCOURSE_SYSTEM,
    PREANALYSIS_SYSTEM,
    parse_object,
)
from .records import (
    clean,
    source_text,
    stable_record_id,
)
from .rows import (
    load_rows,
    select_rows,
)
from .runner import (
    process,
)
from .state import (
    EP24State,
    StageResult,
)
from .validation import (
    preflight,
    write_validation_report,
)

__all__ = [
    "ANALYSIS_KEYS",
    "Any",
    "DEFAULT_MODEL",
    "DEFAULT_PRIVATE_ROOT",
    "DISCOURSE_SYSTEM",
    "EP24State",
    "MEDIA_FIELDS",
    "MediaStager",
    "MultimodalSummaryProposal",
    "OCR_FIELDS",
    "PHASE2_PROMPT_VERSION",
    "POLITICAL_PREANALYSIS_KEYS",
    "PREANALYSIS_PROMPT_VERSION",
    "PREANALYSIS_SYSTEM",
    "PROMPT_VERSION",
    "Path",
    "STAGES",
    "StageResult",
    "StagingPolicy",
    "TEXT_FIELDS",
    "URL_FIELDS",
    "_book_item",
    "_is_image",
    "_is_video",
    "_materialize_local",
    "_media_mapping",
    "argparse",
    "assert_preanalysis_boundary",
    "build_store",
    "clean",
    "code_dna_statements",
    "dataclass",
    "derive_frames",
    "ensure_phase2_tables",
    "ensure_private_layout",
    "existing_representations",
    "export",
    "export_phase2",
    "extract_keyframes",
    "git_sha",
    "hashlib",
    "json",
    "load_private_codebooks",
    "load_rows",
    "load_yaml",
    "main",
    "match_codebook",
    "materialize_media",
    "maybe_transcribe_audio",
    "mimetypes",
    "normalize_object_ref",
    "ollama_chat",
    "os",
    "parse_object",
    "persist_statements",
    "preflight",
    "private_paths",
    "process",
    "resolve_media_ref",
    "run_discourse",
    "run_preanalysis",
    "select_rows",
    "sha256_file",
    "sha256_text",
    "shutil",
    "source_text",
    "sqlite3",
    "stable_json",
    "stable_record_id",
    "subprocess",
    "time",
    "write_validation_report",
]
