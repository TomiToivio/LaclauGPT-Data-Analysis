"""The docstring batches must not remove CLI surface (#1064).

The ``2f5a686`` docstring batch dropped six code lines together with the docstrings it
added: ``--out`` in ``ai26_items``, the ``root`` positional in ``bundle_audit``,
``--path`` in ``deploy_update``, the ``sub`` subparser object in
``ep24_reprocessing``, the local ``import sys`` in ``field_contract`` and
``root = Path(args.private_root)`` in ``freeze_run``. Three of those CLIs already
had tests that failed on main; this file covers the other three so the same class of
deletion fails locally next time.
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis import ai26_items, ep24_reprocessing, freeze_run


def test_ai26_items_help_still_offers_out(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exited:
        ai26_items.main(["--help"])
    assert exited.value.code == 0
    assert "--out" in capsys.readouterr().out


def test_ep24_reprocessing_builds_its_command_parser(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exited:
        ep24_reprocessing.main(["--help"])
    assert exited.value.code == 0
    out = capsys.readouterr().out
    assert "merge-codebooks" in out
    assert "export-dashboard" in out


def test_freeze_run_main_creates_the_private_root(tmp_path) -> None:
    args = [
        "--private-root",
        str(tmp_path / "private"),
        "--public-codebook",
        str(tmp_path / "missing-codebook.json"),
        "--analysis-config",
        str(tmp_path / "missing-analysis.yaml"),
        "--run-id",
        "cli-restore-test",
    ]
    with pytest.raises(Exception) as raised:
        freeze_run.main(args)
    assert not isinstance(raised.value, NameError)
    assert (tmp_path / "private").is_dir()
