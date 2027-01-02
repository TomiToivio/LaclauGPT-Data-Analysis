"""Bounded multimodal object staging from object storage (CSC Allas / S3).

Before a multimodal stage can call a model, every object the record references
must exist locally. This package owns that step:

- resolve canonical ``s3://`` (or local) object references from a record;
- reuse a verified local cache hit instead of re-downloading;
- download missing objects into a bounded, private cache area;
- verify size and, where the record supplies one, the SHA-256 checksum;
- report a retriable failure separately from a permanently missing object, and a
  permanently unusable reference separately from a retriable transport failure;
- keep object identity and staging outcome in provenance without credentials;
- prune the cache by age/size so a server disk cannot grow forever;
- never mutate or delete the canonical remote object.

The remote object stays the source of truth. Staging is a local performance and
availability concern, not a research-data operation. Implementations live in the
sibling modules (models, references, stager); this package re-exports the surface
the old single module exposed so existing imports keep working.
"""

from __future__ import annotations

from .models import (
    ObjectCorruptError,
    ObjectMissingError,
    ObjectStore,
    ObjectUnavailableError,
    StagedObject,
    StagingError,
    StagingPolicy,
    StagingReport,
)
from .references import (
    MEDIA_REFERENCE_FIELDS,
    OBJECT_REF_FIELDS,
    _digest,
    _dotted,
    object_references,
)
from .stager import (
    MediaStager,
)

__all__ = [
    "MEDIA_REFERENCE_FIELDS",
    "MediaStager",
    "OBJECT_REF_FIELDS",
    "ObjectCorruptError",
    "ObjectMissingError",
    "ObjectStore",
    "ObjectUnavailableError",
    "StagedObject",
    "StagingError",
    "StagingPolicy",
    "StagingReport",
    "_digest",
    "_dotted",
    "object_references",
]
