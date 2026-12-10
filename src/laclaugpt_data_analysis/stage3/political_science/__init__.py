"""Optional parliamentary political-science strategy (#833).

Multilingual entity resolution first, classification later. Mentions are occurrences; entities are identities;
linking is a separate, reviewable, reversible step. Disabled by default; no locked core is touched.
"""

from __future__ import annotations

from .adapters import (
    AdapterRefused,
    CachedAdapter,
    FixtureAdapter,
    ReferenceCandidate,
    assert_only_names,
    assert_project_may_use_external_adapters,
)
from .entities import (
    EntityRecord,
    EntityRegistry,
    ExternalId,
    Mention,
    MergeRecord,
    RegistryScopeError,
    assert_registry_scope,
)
from .evaluation import (
    LinkReport,
    SpanScore,
    evaluate,
    score_links,
    score_spans,
    summarise,
)
from .linking import Candidate, LinkResult, coverage, fold, link_mentions, link_one, review_queue

__all__ = [
    "AdapterRefused",
    "CachedAdapter",
    "Candidate",
    "EntityRecord",
    "EntityRegistry",
    "ExternalId",
    "FixtureAdapter",
    "LinkReport",
    "LinkResult",
    "Mention",
    "MergeRecord",
    "ReferenceCandidate",
    "RegistryScopeError",
    "SpanScore",
    "assert_registry_scope",
    "assert_only_names",
    "assert_project_may_use_external_adapters",
    "coverage",
    "evaluate",
    "fold",
    "link_mentions",
    "link_one",
    "review_queue",
    "score_links",
    "score_spans",
    "summarise",
]
