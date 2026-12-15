"""The EP24 compatibility profile must give the historical record back unchanged (#359).

Synthetic records only: this is the public repository, and the fixtures below are hand-written to look like
EP24 rows (multilingual text, historical field names, mixed types) without containing any corpus content or
real identifier.

The tests that matter are the ones a naive implementation fails:

* a round trip that is *equal but not identical* — ``1`` to ``1.0``, ``True`` to ``1`` — must fail;
* an unknown field, a null and an empty list must survive, because "we did not know this column" is itself
  part of the historical record;
* the payload must be copied, not aliased, or the envelope silently rewrites itself when a dataframe is
  mutated after being read.
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.ep24_compat.roundtrip import (
    PROFILE,
    SCHEMA_VERSION,
    RoundTripError,
    to_core,
    to_legacy,
    verify_roundtrip,
)


def _ep24_row() -> dict:
    """A synthetic row shaped like the legacy workbook: Finnish, historical names, unknown extras."""
    return {
        "post_id": "synthetic-0001",
        "author": "synteettinen_käyttäjä",
        "text": "Maahanmuutto ja työmarkkinat — kuka puhuu? 🇫🇮",
        "theme": "maahanmuutto",
        "topic": "työmarkkinat",
        "sentiment": "negatiivinen",
        "language": "fi",
        "date": "2019-04-01",
        "likes": 12,
        "shares": None,
        "unknown_historical_column": "preserved",
        "empty_list": [],
    }


def test_a_representative_row_round_trips_exactly():
    row = _ep24_row()
    assert to_legacy(to_core(row, source_id="synthetic")) == row
    verify_roundtrip(row)


def test_the_envelope_declares_its_own_version_and_profile():
    core = to_core(_ep24_row(), source_id="synthetic")
    assert core["schema"] == SCHEMA_VERSION
    assert core["profile"] == PROFILE
    assert core["source_id"] == "synthetic"


def test_the_core_adds_no_inferred_field():
    """Only the envelope's own keys exist; nothing is derived, renamed or filled in."""
    core = to_core(_ep24_row(), source_id="synthetic")
    assert set(core) == {"schema", "profile", "source_id", "assertions", "legacy"}
    assert core["assertions"] == []


def test_unknown_fields_and_nulls_survive():
    row = _ep24_row()
    exported = to_legacy(to_core(row, source_id="synthetic"))
    assert exported["unknown_historical_column"] == "preserved"
    assert exported["shares"] is None
    assert exported["empty_list"] == []


def test_types_are_preserved_not_coerced():
    row = {
        "count_int": 1,
        "count_float": 1.0,
        "flag": True,
        "epoch": 1554069600,
        "iso": "2019-04-01T00:00:00Z",
    }
    exported = to_legacy(to_core(row, source_id="synthetic"))
    assert type(exported["count_int"]) is int
    assert type(exported["count_float"]) is float
    assert type(exported["flag"]) is bool
    assert type(exported["epoch"]) is int
    assert type(exported["iso"]) is str


def test_a_bool_that_becomes_an_int_is_a_detected_loss():
    """``1 == True`` in Python; the guard must still fail, or a boolean quietly becomes a count."""
    core = to_core({"flag": True}, source_id="synthetic")
    core["legacy"]["flag"] = 1
    with pytest.raises(RoundTripError) as exc:
        verify_roundtrip_from_envelope(core, {"flag": True})
    assert "type bool became int" in str(exc.value)


def verify_roundtrip_from_envelope(envelope: dict, original: dict) -> None:
    """Local helper: compare an already-built envelope against the original, as a reviewer would."""
    from laclaugpt_data_analysis.ep24_compat.roundtrip import _first_difference

    difference = _first_difference(original, to_legacy(envelope))
    if difference is not None:
        raise RoundTripError(f"lossy round trip: {difference}")


def test_a_float_that_becomes_a_string_is_reported_with_its_path():
    core = to_core({"nested": {"value": 2.5}}, source_id="synthetic")
    core["legacy"]["nested"]["value"] = "2.5"
    with pytest.raises(RoundTripError) as exc:
        verify_roundtrip_from_envelope(core, {"nested": {"value": 2.5}})
    assert "nested.value" in str(exc.value)


def test_the_payload_is_copied_not_aliased():
    row = {"tags": ["a"], "meta": {"k": 1}}
    core = to_core(row, source_id="synthetic")
    row["tags"].append("mutated-after-read")
    row["meta"]["k"] = 99
    assert to_legacy(core)["tags"] == ["a"]
    assert to_legacy(core)["meta"]["k"] == 1


def test_exporting_does_not_leak_back_into_the_envelope():
    core = to_core({"tags": ["a"]}, source_id="synthetic")
    exported = to_legacy(core)
    exported["tags"].append("written-by-caller")
    assert to_legacy(core)["tags"] == ["a"]


def test_an_empty_record_is_refused_by_name():
    with pytest.raises(RoundTripError, match="empty"):
        to_core({}, source_id="synthetic")


def test_a_record_supplying_an_envelope_key_is_refused_by_name():
    with pytest.raises(RoundTripError, match="legacy"):
        to_core({"legacy": {"sneaky": True}, "text": "hello"}, source_id="synthetic")


def test_a_non_mapping_is_refused():
    with pytest.raises(RoundTripError, match="mapping"):
        to_core(["not", "a", "row"], source_id="synthetic")  # type: ignore[arg-type]


def test_an_envelope_without_payload_cannot_be_exported():
    with pytest.raises(RoundTripError, match="no 'legacy' payload"):
        to_legacy({"schema": SCHEMA_VERSION, "profile": PROFILE, "source_id": "synthetic"})


def test_a_blank_source_id_is_refused():
    with pytest.raises(RoundTripError, match="source_id"):
        to_core({"text": "hello"}, source_id="   ")


def test_round_trip_is_idempotent():
    row = _ep24_row()
    once = to_legacy(to_core(row, source_id="synthetic"))
    twice = to_legacy(to_core(once, source_id="synthetic"))
    assert once == twice == row


def test_a_language_outside_the_ai26_pair_still_round_trips():
    """EP24 is multilingual; the compatibility profile must not filter by language."""
    row = {"language": "pt", "text": "A democracia e a tecnocracia"}
    assert to_legacy(to_core(row, source_id="synthetic")) == row
