"""Message-level edges survive aggregation, and the unresolved cases say so (#594).

An author-day document alone shows one account talking to itself. The edges live at message level — reply,
mention, quote, repost — and the export must keep them while refusing to invent the ones the corpus cannot
resolve.
"""

from __future__ import annotations

from laclaugpt_data_analysis.author_day_edges import message_edges, summarise_edges


def documents() -> list[dict]:
    return [
        {
            "platform": "x",
            "account_id": "acct-a",
            "display_name": "Account A",
            "posts": [
                {
                    "post_id": "p1",
                    "source_url": "https://example.invalid/1",
                    "created_at": "2026-11-30T08:00:00Z",
                    "kind": "original",
                    "author_claim": True,
                    "text": "A claim about AI.",
                },
                {
                    "post_id": "p2",
                    "source_url": "https://example.invalid/2",
                    "created_at": "2026-11-30T09:00:00Z",
                    "kind": "quote",
                    "author_claim": True,
                    "quoted_text": "someone else's words",
                    "mentions": ["@someone"],
                },
                {
                    "post_id": "p3",
                    "source_url": "https://example.invalid/3",
                    "created_at": "2026-11-30T10:00:00Z",
                    "kind": "repost",
                    "author_claim": False,
                    "parent_url": "https://example.invalid/original-post",
                },
            ],
        },
        {
            "platform": "x",
            "account_id": "acct-b",
            "posts": [
                {
                    "post_id": "p4",
                    "source_url": "https://example.invalid/4",
                    "created_at": "2026-11-30T11:00:00Z",
                    "kind": "reply",
                    "author_claim": True,
                    "parent_url": "https://example.invalid/1",
                }
            ],
        },
    ]


class TestCounts:
    def test_author_days_posts_and_actors_are_counted_separately(self):
        export = message_edges(documents())

        assert export["counts"] == {"author_days": 2, "posts": 4, "actors": 2}

    def test_no_count_is_weighted_by_aggregation_size(self):
        # Two authors with 1 and 3 posts are two actors, not four documents.
        export = message_edges(documents())

        assert export["counts"]["actors"] == 2
        assert export["counts"]["posts"] == 4


class TestEdges:
    def test_every_post_keeps_its_own_authorship_edge(self):
        export = message_edges(documents())

        authored = [edge for edge in export["edges"] if edge.relation_type == "authored"]
        assert len(authored) == 4
        assert all(edge.evidence_ids for edge in authored)

    def test_a_mention_points_at_the_named_account(self):
        export = message_edges(documents())

        mention = next(edge for edge in export["edges"] if edge.relation_type == "mentions")
        assert mention.target == "actor:x:someone"

    def test_a_repost_is_an_amplification_edge_not_an_authored_claim(self):
        export = message_edges(documents())

        assert any(edge.relation_type == "amplifies" for edge in export["edges"])
        repost_node = next(node for node in export["nodes"] if node.node_id == "post:p3")
        assert repost_node.attributes["author_claim"] is False

    def test_a_reply_without_its_parent_in_the_corpus_points_outside_it(self):
        export = message_edges(documents())

        reply = next(edge for edge in export["edges"] if edge.relation_type == "reply")
        assert reply.target.startswith("external:")
        assert reply.attributes["resolved_in_corpus"] is False
        # The reposted original is an amplification target, not a conversation partner.
        amplified = next(
            edge for edge in export["edges"] if edge.relation_type == "amplifies_original"
        )
        assert amplified.attributes["parent_url"] == "https://example.invalid/original-post"
        assert sorted(export["external_parents"]) == [
            "https://example.invalid/1",
            "https://example.invalid/original-post",
        ]


class TestUnresolvedQuotes:
    def test_a_quote_is_exported_against_its_text_and_counted_as_unresolved(self):
        export = message_edges(documents())

        quote = next(edge for edge in export["edges"] if edge.relation_type == "quotes")
        assert quote.target.startswith("quoted_text:")
        assert quote.attributes["quote_id_available"] is False
        assert export["unresolved_quotes"] == ["p2"]

    def test_the_summary_reports_what_could_not_be_resolved(self):
        summary = summarise_edges(message_edges(documents()))

        assert summary["unresolved_quote_edges"] == 1
        assert summary["external_reply_targets"] == 2
        assert summary["edges_by_relation"]["authored"] == 4


class TestDeterminism:
    def test_the_same_documents_produce_the_same_ids(self):
        first = message_edges(documents())
        second = message_edges(documents())

        assert [edge.edge_id for edge in first["edges"]] == [
            edge.edge_id for edge in second["edges"]
        ]
        assert [node.node_id for node in first["nodes"]] == [
            node.node_id for node in second["nodes"]
        ]

    def test_a_document_without_an_account_is_skipped_rather_than_attributed_to_nobody(self):
        export = message_edges([{"platform": "x", "account_id": "", "posts": [{"post_id": "p9"}]}])

        assert export["edges"] == []
        assert export["counts"]["posts"] == 0
