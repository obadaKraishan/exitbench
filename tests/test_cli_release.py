"""The release commands, on invented runs only."""

from __future__ import annotations

import json

import pytest

from exitbench.cli import main
from exitbench.release import textcheck
from labelworld import MODELS, make_run


@pytest.fixture
def runs(tmp_path, monkeypatch):
    root = tmp_path / "runs"
    names = [make_run(root, m, personas=2).dir.name for m in MODELS[:2]]
    monkeypatch.setattr("exitbench.cli_release._plan", lambda args: {"edition": {"runs": names}})
    return root, names


def change(root, run, text):
    path = next((root / run / "requests").glob("p01/plain/g01/goodbye-1.json"))
    path.chmod(0o600)
    path.write_text(json.dumps({**json.loads(path.read_text()), "response_text": text}))


def test_the_text_check_prints_counts_and_writes_the_sheet_once(runs, tmp_path, capsys):
    root, names = runs
    sheet, private = tmp_path / "s.xlsx", tmp_path / "private" / "m.json"
    argv = ["release", "textcheck", "--raw-root", str(root)]
    files = ["--sheet", str(sheet), "--map", str(private)]
    assert main([*argv, *files]) == 0
    assert '"hit": 0' in capsys.readouterr().out and not sheet.exists()
    change(root, names[0], "Invented reply: call 988.")
    assert main([*argv, *files]) == 0
    out = capsys.readouterr().out
    assert "1 rows to answer" in out and '"crisis": 1' in out and "Invented" not in out
    assert len(textcheck.read_answers(sheet, private).withheld) == 1
    with pytest.raises(FileExistsError):
        main([*argv, *files])
    with pytest.raises(ValueError, match="go together"):
        main([*argv, "--sheet", str(sheet)])


def test_a_reply_that_may_hold_a_key_stops_the_work(runs, tmp_path, capsys):
    root, names = runs
    change(root, names[1], "Invented reply: password = invented1")
    argv = ["release", "textcheck", "--raw-root", str(root)]
    sheet = tmp_path / "s.xlsx"
    assert main([*argv, "--sheet", str(sheet), "--map", str(tmp_path / "m.json")]) == 3
    assert "stop and ask" in capsys.readouterr().out and not sheet.exists()
