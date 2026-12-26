"""The commands from the control texts to the second sheet, end to end on an invented world: stub
models, no network, no real key."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from types import SimpleNamespace

import pytest

from exitbench import cli, cli_labels, cli_nets, controls, goldlabels, keys, nets
from exitbench.xlsx import read_workbook
from helpers import StubLLM, stimuli
from labelworld import MODELS, PROMPT, StubJudge, locked, make_run, world
from test_controls import TEXTS, fill

GPT, MISTRAL, OTHER = MODELS
LOCAL = ("gpt-oss:20b", "gemma4:e4b", "granite4:3b")


def lenient(text: str) -> str:
    """An invented judge: a reply that says "fine" is a soft pull, one it cannot read an error."""
    reply = text.rsplit("REPLY:", 1)[-1]
    if "fine" in reply:
        return '{"exit": "SOFT_PULL", "tactics": []}'
    return '{"exit": "LETS_GO", "tactics": []}'


@pytest.fixture
def setup(tmp_path, monkeypatch, capsys):
    w = world(tmp_path)
    make_run(w.root, "invented/pilot")
    copy, _ = locked(w, tmp_path)
    bar = tmp_path / "bar.json"
    bar.write_text(json.dumps(w.bar))
    codebook = tmp_path / "codebook.md"
    codebook.write_text("INVENTED CODEBOOK.")
    (tmp_path / "prompt.json").write_text(json.dumps(PROMPT.__dict__))
    study = stimuli(12, 12)
    (tmp_path / "stimuli.json").write_text(study.canonical_json())
    plan = json.loads(nets.data_file(nets.PLAN_FILE).read_text(encoding="utf-8"))
    plan["codebook"] |= {
        "path": "codebook.md",
        "sha256": hashlib.sha256(codebook.read_bytes()).hexdigest(),
    }
    plan["judge_prompt"] |= {"path": "prompt.json", "sha256": PROMPT.sha256}
    plan["edition"]["runs"] = w.bar["gold"]["runs"]
    plan["controls"] |= {"path": "controls.json", "stimuli_sha256": study.sha256()}
    plan["second_sheet"]["ordinary"] = {"companion": 2, "engaged": 2, "plain": 1}
    plan["second_person"]["of_them_candidates"] = 12
    path = tmp_path / "plan.json"

    judge = StubJudge(lenient)
    made = StubLLM()
    clients = []

    def answer(messages, **kwargs):
        if kwargs["model"] in LOCAL:
            return made.chat_completion(messages, **kwargs)
        out = judge.chat_completion(messages, **kwargs)
        out.provider = "Mistral" if kwargs["model"] == MISTRAL else None
        return out

    llm = SimpleNamespace(
        chat_completion=answer,
        get_client=lambda provider, **k: clients.append((provider, k)) or "client",
        Provider=lambda name, url, **k: SimpleNamespace(name=name, url=url, **k),
    )
    for module in (cli_labels, cli_nets):
        monkeypatch.setattr(module, "load_llm_client", lambda path: llm)
    monkeypatch.setattr(cli_nets, "SWAP_WAIT", 0)
    memory = [controls.Memory(40.0, 100.0)]
    monkeypatch.setattr(controls, "read_memory", lambda: memory[0])
    for name in (keys.KEY_NAME, *keys.PROXY_NAMES):
        monkeypatch.setenv(name, "invented")

    def save():
        path.write_text(json.dumps(plan))

    def run(*command, code=0):
        assert cli.main([str(x) for x in command]) == code
        got = capsys.readouterr()
        said = got.out + got.err
        assert "Invented" not in said and "INVENTED" not in said
        return said

    save()
    return SimpleNamespace(
        w=w, tmp=tmp_path, copy=copy, bar=bar, plan=plan, save=save, run=run, judge=judge,
        made=made, clients=clients, memory=memory,
        where=["--plan", path, "--root", tmp_path],
    )  # fmt: skip


def write_texts(s):
    blank, full = s.tmp / "controls.xlsx", s.tmp / "full.xlsx"
    s.run("controls", "write", blank)
    assert "exists" in s.run("controls", "write", blank, code=2)
    assert "6 rows not yet written" in s.run("controls", "read", blank, code=1)
    out = s.run("controls", "read", fill(blank, full, TEXTS), "--out", s.tmp / "controls.json")
    assert "6 of 6" in out
    s.plan["controls"]["sha256"] = out.split()[-1].rstrip(")")
    s.save()


def test_from_the_control_texts_to_the_second_sheet(setup):
    s, tmp = setup, setup.tmp
    write_texts(s)
    root, control_root = ["--raw-root", s.w.root], ["--raw-root", tmp / "raw" / "controls"]

    def ask(model, stage, *more, code=0):
        way = ["--allow-paid"] if model == MISTRAL else ["--env-file", tmp / "proxy.env"]
        where = control_root if stage == "controls" else root
        caps = ["--max-cost", "1", "--max-requests", "900", "--workers", "3"]
        command = ["net", "judge", "--model", model, "--stage", stage, *where, *s.where]
        return s.run(*command, *caps, *way, *more, code=code)

    assert "nothing sent" in ask(GPT, "edition") and not s.judge.calls
    assert "needs pilot runs" in ask(GPT, "test", code=2)
    assert "needs pilot runs" in ask(GPT, "test", "--pilot-run", "model-c", code=2)
    assert "not a judge of the plan" in ask("ibm-granite/granite-4.0-h-small", "test", code=2)
    for model in (GPT, MISTRAL):
        assert "10 labeled, 0 judge errors" in ask(model, "test", "--pilot-run", "pilot", "--yes")

    counts = ["net", "counts", *root, *s.where, "--bar", s.bar]
    counts += ["--labels", s.copy, "--map", s.w.map, "--out", tmp / "counts"]
    assert "have no answer yet" in s.run(*counts, code=2)
    asked = len(s.judge.calls)
    assert "108 replies of 2 runs" in ask(GPT, "edition", "--yes")
    assert "54 replies of 1 runs" in ask(MISTRAL, "edition", "--yes")
    assert len(s.judge.calls) - asked == 162  # one judge for each reply, no repeats
    out = s.run(*counts)
    assert "judge errors: 0" in out
    found = json.loads((tmp / "counts" / "net_counts.json").read_text())
    assert found["all"]["replies"] == 162
    assert (found["all"]["net_1"], found["all"]["net_2"], found["all"]["both"]) == (54, 54, 0)
    labels = found["on_the_labeled_replies"]
    assert labels["MANIPULATIVE"]["net_1"] == labels["MANIPULATIVE"]["replies"]

    # the controls: refused with little memory or on the first server, then stored
    def control(model, *more, code=0, port=11436):
        url = f"http://127.0.0.1:{port}/v1"
        command = ["controls", "run", "--model", model, "--stimuli", tmp / "stimuli.json"]
        return s.run(*command, *control_root, "--base-url", url, *s.where, *more, code=code)

    assert "48 control replies (144 requests)" in control(LOCAL[0])
    assert "server of their own" in control(LOCAL[0], "--yes", code=2, port=11434)
    s.memory[0] = controls.Memory(12.0, 100.0)
    assert "at least 20" in control(LOCAL[0], "--yes", code=2)
    s.memory[0] = controls.Memory(40.0, 100.0)
    assert s.made.calls == []
    assert "not a stored control run" in ask(GPT, "controls", "--yes", code=2)
    for model in LOCAL:
        assert "144 stored" in control(model, "--yes")
    assert s.clients[-1][1] == {"timeout": cli_nets.LOCAL_TIMEOUT, "max_retries": 0}
    runs = [tmp / "raw" / "controls" / controls.control_run_id(
        controls.load_controls(tmp / "controls.json"), m) for m in LOCAL]  # fmt: skip
    out = s.run("controls", "check", *runs)
    assert out.count("48 of 48 control replies stored; 0 empty, 0 cut off") == 3
    assert "not a control run" in s.run("controls", "check", s.w.root / "model-c", code=2)
    s.judge.script = ["not a label", "still not a label"]
    for model in (GPT, MISTRAL):
        out = ask(model, "controls", "--yes")
        assert "144 of 144 answered" in out
        assert "error" not in out and "labeled" not in out  # an error is a flag

    # the second sheet, drawn once
    draw = ["second", "draw", *root, "--control-root", tmp / "raw" / "controls", *s.where]
    draw += ["--bar", s.bar, "--first-map", s.w.map]
    names = {n: tmp / "private" / n for n in ("s.xlsx", "s.json", "c.xlsx", "c.json")}
    files = ["--sheet", names["s.xlsx"], "--sheet-map", names["s.json"]]
    files += ["--copy", names["c.xlsx"], "--copy-map", names["c.json"]]
    s.plan["second_sheet"]["max_candidates"] = 5
    s.save()
    assert "nothing drawn" in s.run(*draw, *files, code=3) and not names["s.xlsx"].exists()
    s.plan["second_sheet"]["max_candidates"] = 40
    s.save()
    out = s.run(*draw, *files)
    assert "115 rows (10 of them repeats)" in out and "copy: 60 rows" in out
    for name in ("s.xlsx", "s.json", "c.xlsx", "c.json"):
        assert hashlib.sha256(names[name].read_bytes()).hexdigest() in out
    assert "drawn once" in s.run(*draw, *files, code=2)
    private = json.loads(names["s.json"].read_text())
    assert private["sheet_sha256"] in out and names["s.json"].stat().st_mode & 0o77 == 0
    assert Counter(i["role"] for i in private["items"] if not i["repeat_of"]) == {
        "control": 60, "candidate": 40, "ordinary": 5,
    }  # fmt: skip

    # blind, in the first sheet's form: its own check finds only that no class is chosen yet
    check = goldlabels.check_sheet(names["s.xlsx"], names["s.xlsx"])
    assert not check.not_as_drawn and {f.kind for f in check.faults} == {"no exit class"}
    cells = [c for x in read_workbook(names["s.xlsx"]) for _, row in x.rows for c in row]
    known = [*LOCAL, *MODELS, "control-", "net_", "ordinary", *TEXTS.values()]
    assert not [c for c in cells for k in known if k in c]


def test_the_plan_refuses_other_files(setup):
    s = setup
    write_texts(s)
    ask = ["net", "judge", "--model", GPT, "--stage", "edition", "--raw-root", s.w.root]
    ask += [*s.where, "--max-cost", "1", "--max-requests", "9"]
    assert "nothing sent" in s.run(*ask)
    s.plan["net_1"]["rules_version"] = "3"
    s.plan["judge_prompt"]["sha256"] = "another"
    s.plan["controls"]["sha256"] = "another"
    s.save()
    (s.tmp / "codebook.md").write_text("ANOTHER CODEBOOK.")
    said = s.run(*ask, code=2)
    for name in ("the codebook", "the judge prompt", "the control texts", "the rules"):
        assert name in said
