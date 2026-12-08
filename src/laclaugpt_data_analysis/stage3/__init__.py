"""Optional, read-only Stage 3 post-processing.

Stage 3 consumes completed Stage 1/2 records.  It never writes back into the
canonical record, never changes a Stage 1/2 prompt, and is disabled by default.
"""

from __future__ import annotations

from .config import Stage3Config

__all__ = ["Stage3Config"]
