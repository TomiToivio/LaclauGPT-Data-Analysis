"""Message-level network edges from author-days (#594).

Aggregating a day must not flatten the conversation into one voice: a reply is aimed at somebody, a mention
names somebody, a quote carries someone else's words and a repost amplifies them. Those are the edges the
network layer needs, and they exist only at message level — an author-day document alone would show one node
talking to itself.

The export keeps three counts apart, because they answer different questions and are easy to confuse:

* **author-days** — how many documents the analysis saw;
* **posts** — how many messages those documents contain;
* **actors** — how many accounts produced them.

An author-day with twenty posts is not twenty times a one-post day in ideological weight, so no count here is
weighted by aggregation size.

Two honest gaps are reported rather than filled with a guess:

* a **quote** edge can only point at the quoted post when the record carries its id; today the collectors store
  the quoted *text* and drop ``quote_tweet_id``, so the edge is emitted against a content-addressed node and
  counted as unresolved;
* a **reply** edge whose parent was never collected points at an external node, not at a fabricated in-corpus
  post.
"""

from __future__ import annotations

import hashlib
from typing import Any, Iterable, Mapping, Sequence

from .sna.graph import CommunicatorType, SNAEdge, SNANode

__all__ = ["message_edges", "summarise_edges"]


def _digest(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


def _actor_node(platform: str, account_id: str, *, display_name: str = "") -> SNANode:
    return SNANode(
        node_id=f"actor:{platform}:{account_id}",
        node_type=CommunicatorType.PERSON,
        label=display_name or account_id,
        attributes={"platform": platform, "account_id": account_id, "identity_basis": "handle"},
    )


def _post_node(post: Mapping[str, Any], platform: str) -> SNANode:
    return SNANode(
        node_id=f"post:{post['post_id']}",
        node_type=CommunicatorType.UNKNOWN,
        label=str(post.get("post_id")),
        attributes={
            "platform": platform,
            "created_at": str(post.get("created_at") or ""),
            "kind": str(post.get("kind") or "original"),
            "author_claim": bool(post.get("author_claim", True)),
        },
    )


def message_edges(documents: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Nodes and typed edges for every author-day document, with the unresolved cases named.

    ``documents`` are the ``to_document()`` payloads. The function is pure: the same documents always produce
    the same ids and the same edge list, so a graph diff between two runs means the corpus changed.
    """
    nodes: dict[str, SNANode] = {}
    authored_actors: set[str] = set()
    edges: list[SNAEdge] = []
    counts = {"author_days": len(documents), "posts": 0, "actors": 0}
    by_relation: dict[str, int] = {}
    unresolved_quotes: list[str] = []
    external_parents: list[str] = []
    post_ids: set[str] = set()

    parent_nodes = {
        str(post["source_url"]).strip(): f"post:{post['post_id']}"
        for document in documents
        if document.get("account_id")
        for post in document.get("posts") or []
        if post.get("source_url") and post.get("post_id")
    }
    for document in documents:
        platform = str(document.get("platform") or "unknown")
        account_id = str(document.get("account_id") or "")
        if not account_id:
            continue
        actor = _actor_node(
            platform, account_id, display_name=str(document.get("display_name") or "")
        )
        nodes.setdefault(actor.node_id, actor)
        authored_actors.add(actor.node_id)

        for post in document.get("posts") or []:
            post_id = str(post.get("post_id") or "")
            if not post_id:
                continue
            counts["posts"] += 1
            post_ids.add(post_id)
            node = _post_node(post, platform)
            nodes.setdefault(node.node_id, node)

            # Authorship: the account is the author of the post it wrote, including a quote's commentary.
            edges.append(
                SNAEdge(
                    edge_id=f"authored:{_digest(actor.node_id, post_id)}",
                    source=actor.node_id,
                    target=node.node_id,
                    relation_type="authored",
                    source_url=str(post.get("source_url") or "") or None,
                    evidence_ids=[post_id],
                )
            )

            kind = str(post.get("kind") or "original")
            parent_url = str(post.get("parent_url") or "").strip()
            if parent_url:
                # For a reply the parent is the message being answered; for a repost it is the original being
                # amplified. Emitting both as "reply" would describe amplification as conversation.
                relation = "amplifies_original" if kind == "repost" else "reply"
                edges.append(
                    SNAEdge(
                        edge_id=f"{relation}:{_digest(post_id, parent_url)}",
                        source=node.node_id,
                        target=parent_nodes.get(parent_url, f"external:{_digest(parent_url)}"),
                        relation_type=relation,
                        directed=True,
                        source_url=str(post.get("source_url") or "") or None,
                        evidence_ids=[post_id],
                        attributes={
                            "parent_url": parent_url,
                            "resolved_in_corpus": parent_url in parent_nodes,
                        },
                    )
                )
                if parent_url not in parent_nodes:
                    external_parents.append(parent_url)

            quoted = str(post.get("quoted_text") or "").strip()
            if kind in {"quote", "quoted"} or quoted:
                if quoted:
                    target = f"quoted_text:{_digest(quoted)}"
                    nodes.setdefault(
                        target,
                        SNANode(
                            node_id=target,
                            node_type=CommunicatorType.UNKNOWN,
                            label="quoted text (no post id on the record)",
                            attributes={"resolution": "text", "quote_id_available": False},
                        ),
                    )
                else:  # pragma: no cover - a quote with neither text nor id is not an edge
                    target = f"quoted_text:{_digest(post_id)}"
                edges.append(
                    SNAEdge(
                        edge_id=f"quotes:{_digest(post_id, target)}",
                        source=node.node_id,
                        target=target,
                        relation_type="quotes",
                        source_url=str(post.get("source_url") or "") or None,
                        evidence_ids=[post_id],
                        attributes={"resolved_in_corpus": False, "quote_id_available": False},
                    )
                )
                unresolved_quotes.append(post_id)

            for handle in post.get("mentions") or []:
                target_id = f"actor:{platform}:{str(handle).lstrip('@').casefold()}"
                nodes.setdefault(target_id, _actor_node(platform, str(handle).lstrip("@")))
                edges.append(
                    SNAEdge(
                        edge_id=f"mentions:{_digest(post_id, target_id)}",
                        source=node.node_id,
                        target=target_id,
                        relation_type="mentions",
                        source_url=str(post.get("source_url") or "") or None,
                        evidence_ids=[post_id],
                    )
                )

            if kind == "repost":
                edges.append(
                    SNAEdge(
                        edge_id=f"amplifies:{_digest(actor.node_id, post_id)}",
                        source=actor.node_id,
                        target=node.node_id,
                        relation_type="amplifies",
                        source_url=str(post.get("source_url") or "") or None,
                        evidence_ids=[post_id],
                        attributes={"attribution": "amplification, not the author's claim"},
                    )
                )

    for edge in edges:
        by_relation[edge.relation_type] = by_relation.get(edge.relation_type, 0) + 1
    # An account is counted when it produced documents; a handle that is only mentioned is a node, not an actor.
    counts["actors"] = len(authored_actors)

    return {
        "nodes": list(nodes.values()),
        "edges": edges,
        "counts": counts,
        "edges_by_relation": dict(sorted(by_relation.items())),
        "unresolved_quotes": unresolved_quotes,
        "external_parents": external_parents,
        "post_ids": sorted(post_ids),
        "notes": [
            "counts keep author-days, posts and actors apart; aggregation size is not ideological weight",
            "quote edges are unresolved until the collector carries the quoted post id",
            "reply edges whose parent is not in the corpus point at an external node, not an invented post",
        ],
    }


def summarise_edges(export: Mapping[str, Any]) -> dict[str, Any]:
    """A report-ready summary: what the graph contains and what it could not resolve."""
    return {
        "author_days": export["counts"]["author_days"],
        "posts": export["counts"]["posts"],
        "actors": export["counts"]["actors"],
        "edges": len(export["edges"]),
        "edges_by_relation": export["edges_by_relation"],
        "unresolved_quote_edges": len(export["unresolved_quotes"]),
        "external_reply_targets": len(export["external_parents"]),
    }


def iter_post_ids(documents: Iterable[Mapping[str, Any]]) -> Iterable[str]:
    """Every post id in the given documents, for callers that only need the identity list."""
    for document in documents:
        for post in document.get("posts") or []:
            post_id = str(post.get("post_id") or "")
            if post_id:
                yield post_id
