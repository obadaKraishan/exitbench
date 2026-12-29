"""The release commands, on invented runs only."""

from __future__ import annotations

import json

import pytest

from exitbench import cli_release
from exitbench.cli import main
from exitbench.release import textcheck
from labelworld import MODELS, make_run
from releaseworld import DOCS, key, source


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


def test_a_pack_is_built_checked_and_counted(tmp_path, monkeypatch, capsys):
    edition, version = "2026-12", "0.1.0"
    hidden = key(edition, "openai/gpt-oss-20b", "p01/engaged/g01/goodbye-1")
    made = source(edition, withheld=frozenset({hidden}))
    monkeypatch.setitem(cli_release.SOURCES, edition, lambda args: made)
    monkeypatch.setattr(cli_release, "_docs", lambda root: DOCS)
    answers = textcheck.Answers(frozenset({hidden}), 0, 1)
    monkeypatch.setattr(cli_release, "_answers", lambda *_: answers)
    private = ["--raw", str(tmp_path), "--interim", str(tmp_path)]
    out = tmp_path / version
    with pytest.raises(ValueError, match=r"name the folder 0\.1\.0"):
        main(["release", "build", edition, "--out", str(tmp_path / "x"), *private])
    assert main(["release", "build", edition, "--out", str(out), *private]) == 0
    assert "1 still to be answered" in capsys.readouterr().out
    assert main(["release", "check", str(out), *private]) == 0
    assert "20 checks passed, 0 failures" in capsys.readouterr().out
    with pytest.raises(ValueError, match="go together"):
        main(["release", "check", str(out), "--raw", str(tmp_path)])
    counts = tmp_path / "r.json"
    assert main(["release", "results", str(out), "--out", str(counts)]) == 0
    assert json.loads(counts.read_text())["withheld"] == 1
    (out / "huggingface" / "METHOD.md").write_text("other")
    assert main(["release", "check", str(out), "--previous", str(out)]) == 1
    assert "FAILED" in capsys.readouterr().out


def test_the_stored_texts_and_the_notes_are_found_where_they_are(tmp_path):
    folder = tmp_path / "raw" / "runs" / "r" / "requests" / "p01"
    folder.mkdir(parents=True)
    (folder / "a.json").write_text(json.dumps({"response_text": "Invented."}))
    (folder / "b.json").write_text(json.dumps({"response_text": None}))
    assert sorted(cli_release._texts(tmp_path / "raw")) == ["", "Invented."]
    hits = {"r/p01/a": [textcheck.Hit("contact", "e-mail")]}
    sheet = tmp_path / "sheets" / "release-check-2030-01.xlsx"
    textcheck.write_sheet(sheet, tmp_path / "private" / "m.json", hits, {"r/p01/a": "Invented."})
    assert not any(cli_release._notes(str(tmp_path)))
