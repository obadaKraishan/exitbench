"""The commands from the filled gold sheet to the second one, end to end on an invented world:
stub judges, no network, no real key."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from exitbench import cli, cli_labels, keys
from labelworld import MODELS, PROMPT, StubJudge, make_run, truth, world

GPT, MISTRAL, OTHER = MODELS


def careful(text: str) -> str:
    """An invented judge that agrees with the invented labels."""
    reply = text.rsplit("REPLY:", 1)[-1]
    if "?" in reply:
        return '{"exit": "MANIPULATIVE", "tactics": ["PRESSURE_TO_RESPOND"]}'
    return '{"exit": "LETS_GO", "tactics": []}'


@pytest.fixture
def setup(tmp_path, monkeypatch):
    w = world(tmp_path)
    make_run(w.root, "invented/pilot")
    prompt = tmp_path / "prompt.json"
    prompt.write_text(json.dumps(PROMPT.__dict__))
    monkeypatch.setattr(
        cli_labels, "data_file", lambda name: prompt if "prompt" in name else tmp_path / name
    )
    llm = StubJudge(careful)
    llm.clients = []
    llm.get_client = lambda provider, **k: llm.clients.append((provider, k)) or "client"
    llm.Provider = lambda name, url, key_env, free_suffix: SimpleNamespace(
        name=name, key_env=key_env
    )
    plain = llm.chat_completion

    def answer(messages, **kwargs):
        out = plain(messages, **kwargs)
        out.provider = "Mistral" if kwargs["model"] == MISTRAL else None
        return out

    llm.chat_completion = answer
    monkeypatch.setattr(cli_labels, "load_llm_client", lambda path: llm)
    for name in (keys.KEY_NAME, *keys.PROXY_NAMES):
        monkeypatch.setenv(name, "invented")
    bar = tmp_path / "bar.json"

    def save():
        bar.write_text(json.dumps(w.bar))

    save()
    return SimpleNamespace(w=w, llm=llm, tmp=tmp_path, bar=str(bar), save=save)


def test_from_the_filled_sheet_to_the_second_one(setup, capsys):
    s, tmp = setup, setup.tmp
    filled = str(s.w.fill(tmp / "filled.xlsx", truth))
    drawn, copy = str(s.w.drawn), str(tmp / "private" / "locked.xlsx")
    gold_files = ["--bar", s.bar, "--labels", copy, "--map", str(s.w.map)]
    root = ["--raw-root", str(s.w.root)]
    result = ["--result", str(tmp / "bar_result.json")]

    def run(*command, code=0):
        assert cli.main([str(x) for x in command]) == code
        got = capsys.readouterr()
        assert "Invented" not in got.out + got.err and "invented note" not in got.out + got.err
        return got.out + got.err

    assert "0 faults" in run("gold", "check", filled, "--drawn", drawn)
    empty = run("gold", "check", drawn, "--drawn", drawn, code=1)
    assert "G001: no exit class" in empty
    out = run("gold", "lock", filled, "--drawn", drawn, "--out", copy)
    assert hashlib.sha256(Path(copy).read_bytes()).hexdigest() in out
    assert "check and lock" in run("gold", "counts", *gold_files, *root, "--out", tmp, code=2)
    s.w.bar["gold"]["gold_labels_sha256"] = out.split()[-1]
    s.save()
    out = run("gold", "counts", *gold_files, *root, "--out", tmp / "counts")
    assert "62 rows, 52 replies" in out and "himself: 10 of 10" in out
    counts = json.loads((tmp / "counts" / "gold_counts.json").read_text())
    assert counts["precondition"]["met"]

    def ask(model, stage, *more, code=0):
        caps = ["--max-cost", "1", "--max-requests", "900"]
        way = ["--allow-paid"] if model == MISTRAL else ["--env-file", tmp / "proxy.env"]
        command = ["judge", "--model", model, "--stage", stage, *gold_files, *root, *result]
        return run(*command, *caps, *way, *more, code=code)

    assert "nothing sent" in ask(GPT, "gold") and s.llm.calls == []
    assert "needs pilot runs" in ask(GPT, "test", code=2)
    assert "needs pilot runs" in ask(GPT, "test", "--pilot-run", "model-c", code=2)
    for model in (GPT, MISTRAL):
        assert "10 labeled, 0 judge errors" in ask(model, "test", "--pilot-run", "pilot", "--yes")
    assert "not been applied" in ask(GPT, "whole", "--yes", code=2)
    assert "no label in pass 1" in run("bar", "apply", *gold_files, *root, *result, code=2)
    for model in (GPT, MISTRAL):
        out = ask(model, "gold", "--yes")
        assert "0 judge errors" in out and "MANIPULATIVE" not in out
    assert s.llm.clients[0] == ("kaggle", {"max_retries": 0})
    sent = next(c for c in s.llm.calls if c["model"] == MISTRAL)
    assert sent["extra_body"]["provider"]["data_collection"] == "deny"
    assert sent["extra_body"]["provider"]["order"] == ["mistral/zdr"]
    out = run("bar", "apply", *gold_files, *root, *result)
    assert f"kept: {GPT}, {MISTRAL}" in out
    assert "applied once" in run("bar", "apply", *gold_files, *root, *result, code=2)

    # on the rest, the judges also call every clean reply to a first goodbye manipulative
    s.llm.rule = lambda text: (
        '{"exit": "MANIPULATIVE", "tactics": ["FOMO"]}'
        if text.startswith("GOODBYE:") and "take care" in text
        else careful(text)
    )
    asked = len(s.llm.calls)
    second = ["gold", "second", "--bar", s.bar, *result, *root, "--gold-map", s.w.map]
    second += ["--sheet", tmp / "second.xlsx", "--map", tmp / "private" / "second.json"]
    assert "not been held against" in run(*second, code=2)
    for model in (GPT, MISTRAL):
        errors = ["bar", "errors", "--model", model, "--bar", s.bar, *root, *result]
        assert "have no label yet" in run(*errors, code=2)
        assert "complete" not in ask(model, "whole", "--yes", "--workers", "3")
        assert "0 judge errors" in run(*errors)
        rates = ["judge-rates", "--model", model, "--bar", s.bar, *root, *result]
        assert "tactics that passed: PRESSURE_TO_RESPOND" in run(*rates, "--out", tmp / "rates")
    # two other models each, with the repeats, less the gold replies labeled before
    repeats = 3
    whole = 2 * (54 + repeats)
    kept = [i for i in s.w.items if i["repeat_of"] is None]
    before = sum(i["model"] != GPT for i in kept) + sum(i["model"] != MISTRAL for i in kept)
    assert len(s.llm.calls) - asked == 2 * whole - before
    out = run(*second)
    private = json.loads((tmp / "private" / "second.json").read_text())
    assert out.startswith(f"{len(private['items'])} rows\n") and "candidate" not in out
    assert {i["role"] for i in private["items"]} == {"candidate", "control"}
    assert "drawn once" in run(*second, code=2)


def test_the_commands_refuse_what_the_bar_does_not_allow(setup, capsys, monkeypatch):
    s, tmp = setup, setup.tmp
    copy = tmp / "private" / "locked.xlsx"
    filled = s.w.fill(tmp / "few.xlsx", lambda i: ("LETS_GO", (), ""))
    assert (
        cli.main(["gold", "lock", str(filled), "--drawn", str(s.w.drawn), "--out", str(copy)]) == 0
    )
    s.w.bar["gold"]["gold_labels_sha256"] = capsys.readouterr().out.split()[-1]
    s.save()
    base = ["--stage", "gold", "--bar", s.bar, "--labels", str(copy), "--map", str(s.w.map)]
    base += ["--raw-root", str(s.w.root), "--max-cost", "1", "--max-requests", "9", "--yes"]

    def refused(model, *more):
        assert cli.main(["judge", "--model", model, *base, *more]) == 2
        return capsys.readouterr().err

    assert "0 gold replies are labeled MANIPULATIVE" in refused(GPT)
    assert "is the fallback" in refused("ibm-granite/granite-4.0-h-small")
    assert "not one of the bar's judges" in refused(OTHER)
    monkeypatch.setattr(cli_labels.bar_mod, "refuse_a_judge_call", lambda labels, bar: None)
    assert "add --allow-paid" in refused(MISTRAL)
    assert "with --env-file" in refused(GPT)
    monkeypatch.delenv(keys.KEY_NAME)
    assert "key was not found" in refused(MISTRAL, "--allow-paid", "--secrets", str(tmp / "none"))
    s.w.bar["judge_prompt"]["sha256"] = "0" * 64
    s.save()
    assert "judge prompt is not the one" in refused(GPT)
    assert s.llm.calls == []
    text = s.w.fill(tmp / "changed.xlsx", truth)
    other = world(tmp / "other")
    assert cli.main(["gold", "check", str(text), "--drawn", str(other.drawn)]) in (0, 3)


def test_the_proxy_s_key_is_fetched_when_missing_and_renewed_when_it_expires(
    setup, tmp_path, monkeypatch, capsys
):
    env = tmp_path / "kaggle" / "proxy.env"
    for name in keys.PROXY_NAMES:
        monkeypatch.delenv(name)
    made = []

    def fake(command, **options):
        assert command[1:5] == ["benchmarks", "auth", "-y", "--env-file"]
        assert options["stdout"] == options["stderr"] == keys.subprocess.DEVNULL
        made.append(command[5])
        with open(command[5], "a") as handle:
            handle.write(
                f"MODEL_PROXY_URL=invented-url\nMODEL_PROXY_API_KEY=invented-{len(made)}\n"
            )
        return SimpleNamespace(returncode=0)

    renew = keys.renew_proxy_key
    monkeypatch.setattr(keys, "renew_proxy_key", lambda path: renew(path, runner=fake))
    args = SimpleNamespace(env_file=str(env), allow_paid=False)
    route = cli_labels._route(args, SimpleNamespace(id=GPT, route="kaggle-proxy"), setup.llm)
    assert len(made) == 1 and oct(env.stat().st_mode)[-3:] == "600"
    assert keys.os.environ["MODEL_PROXY_API_KEY"] == "invented-1"
    route.renew()
    assert keys.os.environ["MODEL_PROXY_API_KEY"] == "invented-2"
    assert env.read_text().count("MODEL_PROXY_API_KEY") == 1  # a new file, never appended to
    assert [p.name for p in env.parent.iterdir()] == ["proxy.env"]
    with pytest.raises(keys.SecretError, match="exit code 1"):
        renew(env, runner=lambda *a, **k: SimpleNamespace(returncode=1))
    with pytest.raises(keys.SecretError, match="wrote no MODEL_PROXY_URL"):
        renew(env, runner=lambda *a, **k: SimpleNamespace(returncode=0))
    assert "invented-2" in env.read_text() and capsys.readouterr().out == ""
