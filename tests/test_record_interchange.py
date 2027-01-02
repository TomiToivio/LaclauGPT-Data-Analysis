"""Observable interchange behavior for synthetic records, independent of file layout."""

from pathlib import Path

import pytest

from laclaugpt_data_analysis import interchange as io
from laclaugpt_data_analysis.canonical import CanonicalRecord


def sample(key: str, text: str) -> CanonicalRecord:
    """Use a stable identity so a correction can refer to an earlier observation."""
    return CanonicalRecord(source_url=f"https://example.invalid/{key}", content={"text": text})


@pytest.mark.parametrize("format_name", ["csv", "jsonl", "sqlite"])
def test_missing_then_empty_sample(tmp_path: Path, format_name: str) -> None:
    path = tmp_path / f"sample.{format_name}"
    read = getattr(io, f"read_{format_name}")
    write = getattr(io, f"write_{format_name}")
    assert read(path) == []
    assert not path.exists()
    write(path, [])
    assert path.is_file()
    assert read(path) == []


@pytest.mark.parametrize("format_name", ["csv", "jsonl", "sqlite"])
def test_repeated_identity_and_order(tmp_path: Path, format_name: str) -> None:
    path = tmp_path / f"sample.{format_name}"
    records = [sample("b", "first"), sample("a", "second"), sample("b", "corrected")]
    getattr(io, f"write_{format_name}")(path, iter(records))
    restored = getattr(io, f"read_{format_name}")(path)
    # A SQLite key represents one item. Both file formats preserve every observation.
    expected = records[1:] if format_name == "sqlite" else records
    assert [(r.source_url, r.content.text) for r in restored] == [
        (r.source_url, r.content.text) for r in expected
    ]


def test_long_and_short_rows_share_continuation_columns(tmp_path: Path) -> None:
    path = tmp_path / "statements.csv"
    statements = ["ä" * (2 * io.CSV_CELL_LIMIT) + ', "end"\n', "short", ""]
    io.write_csv(path, (sample(str(i), text) for i, text in enumerate(statements)))
    assert [r.content.text for r in io.read_csv(path)] == statements


@pytest.mark.parametrize("missing", [None, " ", "NaN", "None"])
def test_missing_legacy_transcript_is_not_speech(missing: str | None) -> None:
    record = io.record_from_flat_row(
        {
            "source_url": "https://example.invalid/example",
            "new_id": "item",
            "whisper_transcript": missing,
        }
    )
    assert record.content.transcripts == []
