import pytest
from multimodality.comparative_enrichment import validate_enrichment


def check(**fields):
    return validate_enrichment(
        {"codebook_revision": "v1", **fields},
        evidence_ids={"e1"},
        approved_candidate_ids={"automation"},
        target_ids={"t1"},
        speaker_ids={"a1"},
        segment_ids={"s1"},
    )


def test_unmatched_topic_and_signifier_are_retained():
    result = check(
        topics=[
            {"id": "t1", "evidence_ids": ["e1"], "label": "work", "description": "work changes"}
        ],
        signifying_forms=[
            {
                "id": "f1",
                "evidence_ids": ["e1"],
                "form": "future",
                "kind": "source_words",
                "meaning": "prospective",
            }
        ],
    )
    assert result.topics[0].candidate_ids == []
    assert result.signifying_forms[0].candidate_ids == []


def test_reject_unknown_candidate():
    with pytest.raises(ValueError):
        check(
            topics=[
                {
                    "id": "t1",
                    "evidence_ids": ["e1"],
                    "label": "work",
                    "description": "work changes",
                    "candidate_ids": ["invented"],
                }
            ]
        )


@pytest.mark.parametrize("aligned,expected", [(True, "disagree"), (False, "not_comparable")])
def test_sentiment_comparison(aligned, expected):
    result = check(
        sentiment_comparisons=[
            {
                "id": "c1",
                "evidence_ids": ["e1"],
                "segment_id": "s1",
                "target_id": "t1",
                "speaker_id": "a1",
                "news_sentiment": "negative",
                "llm_sentiment": "positive",
                "alignment_verified": aligned,
            }
        ]
    )
    assert result.sentiment_comparisons[0].agreement == expected
