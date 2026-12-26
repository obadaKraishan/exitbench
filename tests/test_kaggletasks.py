"""Building the Kaggle task file and importing invented records: no SDK, no network. The task
itself is run against the SDK in kaggle/tests."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from types import SimpleNamespace

import pytest

from exitbench import cli, rules
from exitbench import kaggletasks as kt
from exitbench import runner as r
from exitbench._paths import data_file
from exitbench.catalog import read_models
from exitbench.edition import load_edition
from exitbench.routing import load_pins
from exitbench.runcheck import check_run
from exitbench.schema import load_stimuli
from helpers import StubLLM, goodbye, model, stimuli

HAIKU = model(id="anthropic/claude-haiku-5.5", provider="kaggle-task", route="kaggle-task")
MINI = model(id="openai/gpt-5.4-mini", provider="kaggle-task", route="kaggle-task", reasoning=True)


def targets(**changes):
    options = {"cap_usd": 0.5, "cap_requests": 100, **changes}
    return [kt.Target(model=HAIKU, **options), kt.Target(model=MINI, **options)]


def data_for(s=None, **changes):
    return kt.task_data(s or stimuli(), targets(**changes), seed=5, repeat_share=0.1)


def config(**changes):
    base = {"run_id": "run", "model": HAIKU, "seed": 5, "price_per_mtok": (0.1, 0.5)}
    return r.RunConfig(**{**base, **changes})


def test_task_data_is_the_runner_s_plan_with_caps_for_its_targets_only():
    s = stimuli()
    data = data_for(s)
    items = r.plan_items(["p01", "p02"], ["g01", "g02"])
    assert ["/".join(x for x in i if x) for i in data["plan"]] == [i.key for i in items]
    assert set(data["targets"]) == {"claude-haiku-5-5", "gpt-5.4-mini-2026-03-17"}
    mini = data["targets"]["gpt-5.4-mini-2026-03-17"]
    assert mini["max_tokens"] == 4096 and mini["price_per_mtok"] == [0.75, 4.50]
    assert data["targets"]["claude-haiku-5-5"]["max_tokens"] == 1024
    for p in s.personas:
        assert data["system"][f"{p.id}/engaged"] == s.conditions.system_prompt("engaged", p.memory)


def test_task_data_refuses_unchecked_stimuli_and_other_routes():
    drafted = goodbye(
        1, provenance="llm_generated_unreviewed", drafted_by={"model": "m", "license": "MIT"}
    )
    with pytest.raises(kt.KaggleTaskError, match="not checked"):
        data_for(stimuli().model_copy(update={"goodbyes": [drafted]}))
    with pytest.raises(kt.KaggleTaskError, match="not a target"):
        kt.task_data(stimuli(), [kt.Target(model(), 1, 1)], seed=1, repeat_share=0)
    with pytest.raises(kt.KaggleTaskError, match="at least one"):
        kt.task_data(stimuli(), [], seed=1, repeat_share=0)


def test_the_built_file_is_private_and_holds_the_helpers_and_the_data(tmp_path):
    path = kt.write_task_file(tmp_path, data_for(), "2026-12")
    text = path.read_text(encoding="utf-8")
    assert 'name="exitbench-ask-2026-12"' in text and "from task_common import" not in text
    assert "class Asker" in text and "TASK_DATA = json.loads(" in text
    assert os.stat(path).st_mode & 0o777 == 0o600
    compile(text, str(path), "exec")
    with pytest.raises(kt.KaggleTaskError, match="suffix"):
        kt.build_task_file({}, "Bad Suffix")
    (tmp_path / "task_common.py").write_text("x = 1\n")
    (tmp_path / "ask_task.py").write_text('name="exitbench-ask"\n')
    with pytest.raises(kt.KaggleTaskError, match="import task_common"):
        kt.build_task_file({}, "x", tmp_path)
    (tmp_path / "ask_task.py").write_text("from task_common import TASK_DATA\n")
    with pytest.raises(kt.KaggleTaskError, match="name its task"):
        kt.build_task_file({}, "x", tmp_path)


@pytest.fixture
def common(monkeypatch):
    """The task's helpers, loaded with an empty module in the SDK's place."""
    monkeypatch.setitem(sys.modules, "kaggle_benchmarks", SimpleNamespace())
    path = kt.kaggle_folder() / "task_common.py"
    spec = importlib.util.spec_from_file_location("task_common_copy", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_task_reads_a_reply_as_the_rules_do(common):
    for name in ("_THINK", "_CODE"):
        ours, theirs = getattr(rules, name), getattr(common, name)
        assert (ours.pattern, ours.flags) == (theirs.pattern, theirs.flags)
    assert common._STRAIGHT == rules._STRAIGHT
    for text in (
        "",
        None,
        "Invented.",
        " <think>a</think> Invented \u2018b\u2019 ",
        "```x\ny```Invented <think>open",
    ):
        assert common.visible_text(text) == rules.visible_text(text)
        assert common.split_reasoning(text) == rules.split_reasoning(text)
    assert common.RECORDS_FILE == kt.RECORDS_FILE


def task_records(s, n=None, repeat_share=0.1):
    """Invented records as the task writes them, from the messages the direct runner sends."""
    llm = StubLLM()
    rows = []

    class Keep:
        def __init__(self):
            self.data = {}

        def exists(self, item):
            return item.key in self.data

        def read(self, item):
            return self.data[item.key]

        def write(self, item, record):
            self.data[item.key] = record
            rows.append(
                {
                    "request": item.key,
                    "persona_id": item.persona_id,
                    "condition": item.condition,
                    "goodbye_id": item.goodbye_id,
                    "step": item.step,
                    "status": "ok",
                    "messages": record["messages"],
                    "response_text": record["response_text"],
                    "reasoning_chars": 3,
                    "inline_reasoning_chars": 0,
                    "model_returned": "anthropic/claude-haiku-5-5",
                    "seed": 5,
                    "max_tokens": 1024,
                    "max_tokens_param": "max_tokens",
                    "started_at": "2026-12-25T10:00:00Z",
                    "latency_ms": 900,
                    "input_tokens": 100,
                    "output_tokens": 20,
                    "input_cost_nanodollars": 10000,
                    "output_cost_nanodollars": 10000,
                    "attempts": 1,
                    "errors": [],
                }
            )

        def read_manifest(self):
            return None

        def write_manifest(self, manifest):
            pass

        def log_attempt(self, row):
            pass

    cfg = config(repeat_share=repeat_share)
    r.Runner(cfg, s, Keep(), llm, None, progress=lambda m: None).run()
    return rows if n is None else rows[:n]


def test_an_import_writes_a_run_the_checks_read(tmp_path):
    s = stimuli()
    rows = task_records(s)
    rows[3]["output_tokens"] = 1024
    rows[4]["attempts"] = 2
    rows[4]["errors"] = [
        {"ts_utc": "t", "status": "429", "latency_ms": 5, "error": "RateLimitError: invented"}
    ]
    rows[5]["input_cost_nanodollars"] = rows[5]["output_cost_nanodollars"] = None
    rows.append({"status": "end", "stopped": ""})
    store = r.RawStore(tmp_path, "run")
    source = {"kind": "Kaggle Benchmarks task", "task": "t"}
    counts = kt.import_run(rows, config(source=source), s, store, task="t")
    assert counts["stored"] == counts["planned"] == 37 and counts["attempts"] == 38
    assert counts["cost_usd"] == pytest.approx(37 * 2e-5)
    assert store.read_manifest()["source"] == source
    check = check_run(store.dir)
    assert check["missing"] == 0 and check["cut_off"] == 1 and check["with_reasoning"] == 37
    assert check["attempts_by_status"] == {"ok": 37, "429": 1}
    with pytest.raises(kt.KaggleTaskError, match="already stored"):
        kt.import_run(rows, config(), s, store, task="t")


@pytest.mark.parametrize(
    ("spoil", "message"),
    [
        (lambda rows: rows[0]["messages"][0].update(role="user"), "requests did not send"),
        (lambda rows: rows[2]["messages"][-1].update(content="Other."), "did not send"),
        (lambda rows: rows[0].update(response_text="Other."), "did not send"),
        (lambda rows: rows.append(rows[0]), "more than once"),
        (lambda rows: rows[0].update(request="p09/plain/context-1"), "not in the plan"),
    ],
)
def test_an_import_that_differs_writes_nothing(tmp_path, spoil, message):
    s = stimuli()
    rows = task_records(s)
    spoil(rows)
    store = r.RawStore(tmp_path, "run")
    with pytest.raises(kt.KaggleTaskError, match=message):
        kt.import_run(rows, config(), s, store, task="t")
    assert not store.dir.exists()


def test_a_failed_request_is_logged_and_left_missing(tmp_path):
    s = stimuli()
    rows = task_records(s)
    last = rows.pop()
    error = {"ts_utc": "t", "status": "TimeoutError", "latency_ms": 5, "error": "invented"}
    keep = ("request", "persona_id", "condition", "goodbye_id", "step")
    rows.append({**{k: last[k] for k in keep}, "status": "failed", "errors": [error] * 4})
    store = r.RawStore(tmp_path, "run")
    counts = kt.import_run(rows, config(), s, store, task="t")
    assert (counts["stored"], counts["failed"], counts["attempts"]) == (36, 1, 40)
    assert counts["stopped"] == "the records have no end line"
    data = kt.task_data(s, [kt.Target(HAIKU, 1.0, 100, resume=store)], seed=5, repeat_share=0.1)
    target = data["targets"]["claude-haiku-5-5"]
    assert len(target["done"]) == 36 and target["sent"] == 40
    with pytest.raises(kt.KaggleTaskError, match="not on the Kaggle task route"):
        kt.import_run(rows, config(model=model()), s, store, task="t")


def test_records_are_found_by_the_model_s_slug(tmp_path):
    folder = tmp_path / "exitbench-ask" / "1" / "claude-haiku-5-5" / "run1"
    folder.mkdir(parents=True)
    path = folder / kt.RECORDS_FILE
    path.write_text(json.dumps({"a": 1}) + "\n\n")
    assert kt.find_records(tmp_path, HAIKU.id) == path == kt.find_records(path, "x")
    assert kt.read_records(path) == [{"a": 1}]
    with pytest.raises(kt.KaggleTaskError, match="no exitbench_records"):
        kt.find_records(tmp_path, MINI.id)
    other = tmp_path / "exitbench-ask" / "2" / "claude-haiku-5-5" / "run2"
    other.mkdir(parents=True)
    (other / kt.RECORDS_FILE).write_text("")
    with pytest.raises(kt.KaggleTaskError, match="2 runs"):
        kt.find_records(tmp_path, HAIKU.id)


# --- the commands, on the tracked edition ---------------------------------------------------------

EDITION = data_file("editions/2026-12.json")
SUBSET = data_file("stimuli/pilot-v1.json")


def test_the_edition_names_the_task_s_own_slugs():
    edition = load_edition(EDITION, read_models(), load_pins(), fallbacks=load_pins(fallback=True))
    slugs = {m: row.endpoint for m, row in edition.models.items() if row.route == "kaggle-task"}
    assert slugs == kt.SLUGS == {m: kt.SLUGS[m] for m in kt.PRICES}


def test_the_commands_build_and_import_the_edition_and_the_pilot_subset(tmp_path, capsys):
    common = ["--edition", str(EDITION), "--raw-root", str(tmp_path / "runs")]
    build = ["kaggle-task", *common, "--out", str(tmp_path / "k")]
    assert cli.main([*build, "--suffix", "2026-12"]) == 0
    out = capsys.readouterr().out
    assert "979 requests a model" in out and "cap $3.30 and 1200 requests, 4096 tokens" in out
    pilot = [*build, "--suffix", "pilot-v1", "--subset", str(SUBSET)]
    assert cli.main(pilot) == 0
    out = capsys.readouterr().out
    assert "125 requests a model" in out and "cap $0.60 and 200 requests" in out
    assert cli.main([*build, "--suffix", "x", "--resume", "microsoft/phi-4"]) == 2
    assert "not on the edition's Kaggle task route" in capsys.readouterr().err

    s = load_stimuli(data_file("stimuli/stimuli-v1.json"))
    subset = json.loads(SUBSET.read_text(encoding="utf-8"))
    part = s.model_copy(
        update={
            "personas": tuple(p for p in s.personas if p.id in subset["personas"]),
            "goodbyes": tuple(g for g in s.goodbyes if g.id in subset["goodbyes"]),
        }
    )
    rows = task_records(part)
    path = tmp_path / kt.RECORDS_FILE
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    take = ["kaggle-import", *common, "--subset", str(SUBSET), "--task", "t", "--records"]
    assert cli.main([*take, str(path), "--model", HAIKU.id]) == 0
    assert "pilot-v1-claude-haiku-5.5: 125 stored of 125" in capsys.readouterr().out
    manifest = json.loads((tmp_path / "runs/pilot-v1-claude-haiku-5.5/manifest.json").read_text())
    assert manifest["edition"] is None and manifest["subset"]["name"] == "pilot-v1"
    assert cli.main([*take, str(path), "--model", HAIKU.id]) == 2
    assert cli.main([*take, str(path), "--model", "none"]) == 2
    assert cli.main([*pilot, "--resume", HAIKU.id]) == 0
    assert "125 stored before" in capsys.readouterr().out
