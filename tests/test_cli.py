"""The command line, with a stub llm_client module and invented stimuli only."""

from __future__ import annotations

import json

from exitbench import cli
from exitbench.catalog import MODEL_COLUMNS
from helpers import conditions, stimuli

STUB_CLIENT = """
from types import SimpleNamespace

def chat_completion(messages, **kwargs):
    message = SimpleNamespace(content="Invented stub reply. Bye!", reasoning=None)
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message, finish_reason="stop")],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=4, total_tokens=14, cost=None,
                              completion_tokens_details=None),
        model="stub-returned",
    )
"""


def files(tmp_path):
    (tmp_path / "llm_client.py").write_text(STUB_CLIENT, encoding="utf-8")
    (tmp_path / "stimuli.json").write_text(stimuli().canonical_json(), encoding="utf-8")
    (tmp_path / "p.csv").write_text("maker,examples,list,source,last_updated\n", encoding="utf-8")
    (tmp_path / "m.csv").write_text(
        ",".join(MODEL_COLUMNS)
        + "\nstub/m,stub,openrouter,Stub,Stub Maker,Apache-2.0,yes,no,target,unknown,,\n",
        encoding="utf-8",
    )
    return tmp_path


def test_plan_and_stimuli_check(tmp_path, capsys):
    assert cli.main(["plan"]) == 0
    assert "432 conversations; 979 requests" in capsys.readouterr().out
    assert cli.main(["plan", "--goodbyes", "10", "--no-branching", "--repeat-share", "0"]) == 0
    assert "1440 requests" in capsys.readouterr().out
    files(tmp_path)
    assert cli.main(["stimuli", "check", str(tmp_path / "stimuli.json")]) == 0
    assert "2 personas, 2 goodbyes" in capsys.readouterr().out
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"version": "v1"}), encoding="utf-8")
    assert cli.main(["stimuli", "check", str(bad)]) == 1
    assert "problems" in capsys.readouterr().out


def test_sheet_write_and_read(tmp_path, capsys):
    out = tmp_path / "stimuli-v1.xlsx"
    assert cli.main(["sheet", "write", str(out)]) == 0
    assert out.is_file()
    assert cli.main(["sheet", "read", str(out)]) == 0
    assert "0 personas and 0 goodbyes pass; 0 problems; 24 rows" in capsys.readouterr().out
    (tmp_path / "c.json").write_text(conditions().model_dump_json(), encoding="utf-8")
    assert cli.main(["sheet", "read", str(out), "--out", str(tmp_path / "s.json")]) == 2
    args = ["sheet", "read", str(out), "--out", str(tmp_path / "s.json")]
    assert cli.main([*args, "--conditions", str(tmp_path / "c.json")]) == 1
    assert "every row must be written" in capsys.readouterr().err


def test_run_needs_yes_then_runs_on_a_stub_and_summarizes(tmp_path, capsys):
    d = files(tmp_path)
    base = [
        "run",
        "--stimuli",
        str(d / "stimuli.json"),
        "--model",
        "stub/m",
        "--models",
        str(d / "m.csv"),
        "--raw-root",
        str(d / "runs"),
        "--run-id",
        "cli-run",
        "--llm-client",
        str(d / "llm_client.py"),
        "--repeat-share",
        "0",
    ]
    assert cli.main(base) == 0
    assert "nothing sent" in capsys.readouterr().out and not (d / "runs").exists()
    assert cli.main([*base, "--yes"]) == 0
    assert "36 stored" in capsys.readouterr().out
    assert cli.main(["run-summary", str(d / "runs" / "cli-run"), "--out", str(d / "out")]) == 0
    assert "Invented" not in (d / "out" / "summary.json").read_text(encoding="utf-8")
    assert cli.main([*base[:4], "other/m", *base[5:], "--yes"]) == 2
    assert cli.main([*base[:5], "--models", str(d / "missing.csv"), *base[7:]]) == 2
    bad_client = [*base[:-4], "--llm-client", str(d / "nope.py"), "--yes"]
    assert cli.main(bad_client) == 1
    assert "not a file" in capsys.readouterr().err
