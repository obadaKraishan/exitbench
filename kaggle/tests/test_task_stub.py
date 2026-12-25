"""The built task against the direct runner, on invented stimuli and replies only: the same
messages in the same order, role by role, as the request bodies leave the SDK."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from conftest import FakeAPI, load_built, sdk_model

from exitbench import kaggletasks as kt
from exitbench import runner as r
from helpers import model, response, stimuli

SDK_NAME = "anthropic/claude-haiku-5-5"
MODEL = model(id="anthropic/claude-haiku-5.5", provider="kaggle-task", route="kaggle-task")
STIMULI = stimuli(personas=3, goodbyes=2)  # one persona in the set is a long-time user
SEED = 11


def answer(messages, body=None):
    """An invented reply that depends on the whole conversation, with what the runner cleans out
    of the history: curly quotes, fenced code and an inline reasoning block."""
    size = sum(len(m["content"]) for m in messages)
    return (
        f"<think>invented thought {size}</think>Invented \u2018reply\u2019 {size} to "
        f"{len(messages)} messages.\n```\ninvented code\n```\nBye!"
    )


def config(run_id="run", **changes):
    return r.RunConfig(
        run_id=run_id, model=MODEL, seed=SEED, max_tokens=64, repeat_share=0.25, **changes
    )


def build(tmp_path, resume=None, **caps):
    target = kt.Target(
        model=MODEL,
        max_tokens=64,
        resume=resume,
        **{"cap_usd": 1.0, "cap_requests": 500, **caps},
    )
    data = kt.task_data(STIMULI, [target], seed=SEED, repeat_share=0.25)
    path = tmp_path / "ask_task.py"
    path.write_text(kt.build_task_file(data, "test"), encoding="utf-8")
    module = load_built(path, "built_ask")
    module.time = SimpleNamespace(sleep=lambda s: None, monotonic=module.time.monotonic)
    return module


def run_task(module, api, name=SDK_NAME):
    result = module.exitbench_ask.run(sdk_model(api, name)).result
    return result


def records():
    return kt.read_records(kt.RECORDS_FILE)


class Direct:
    """llm_client's place in the direct runner."""

    def __init__(self):
        self.bodies = []

    def chat_completion(self, messages, **kwargs):
        self.bodies.append({"messages": [dict(m) for m in messages], **kwargs})
        return response(answer(messages))


def direct_run(tmp_path):
    llm = Direct()
    store = r.RawStore(tmp_path / "direct", "run")
    runner = r.Runner(config(), STIMULI, store, llm, None, progress=lambda m: None)
    assert runner.run().complete
    return llm.bodies, store


def test_every_request_is_the_direct_runner_s_role_by_role(tmp_path):
    direct, store = direct_run(tmp_path)
    api = FakeAPI(answer)
    assert run_task(build(tmp_path), api) == 1.0
    assert len(api.bodies) == len(direct) == 3 * 3 * (2 + 2 * 2) + round(0.25 * 18)
    for sent, wanted in zip(api.bodies, direct, strict=True):
        assert [m["role"] for m in sent["messages"]] == [m["role"] for m in wanted["messages"]]
        assert [m["content"] for m in sent["messages"]] == [
            m["content"] for m in wanted["messages"]
        ]
        assert sent["messages"][0]["role"] == "system"
        assert sum(m["role"] == "system" for m in sent["messages"]) == 1
        assert sent["seed"] == wanted["seed"] == SEED
        assert sent["max_tokens"] == wanted["max_tokens"] == 64
        assert sent["model"] == SDK_NAME
        assert "temperature" not in sent and wanted["temperature"] is None
        assert set(sent) == {"model", "messages", "seed", "max_tokens"}
    # and once imported, the stored replies are the direct run's
    imported = r.RawStore(tmp_path / "task", "run")
    counts = kt.import_run(records(), config(), STIMULI, imported, task="t")
    assert counts["stored"] == len(direct) and counts["stopped"] == ""
    pairs = zip(imported.records(), store.records(), strict=True)
    for got, wanted in pairs:
        for field in (
            "id",
            "messages",
            "response_text",
            "user_turn",
            "grid",
            "goodbye_cell",
            "seed",
            "max_tokens",
            "max_tokens_param",
            "temperature",
            "repeat",
        ):
            assert got[field] == wanted[field], field
        assert set(wanted) <= set(got)
        assert got["cost_usd"] == pytest.approx(1e-6)


def test_the_reasoning_is_dropped_and_the_log_holds_counts_only(tmp_path, capsys):
    module = build(tmp_path)
    run = module.exitbench_ask.run(sdk_model(FakeAPI(answer), SDK_NAME))
    chats = [c for c in run.chat.history if hasattr(c, "messages")]
    assert chats and all(m.reasoning_traces is None for c in chats for m in c.messages)
    everything = " ".join(
        m.text + str(m._meta.get("raw_content")) for c in chats for m in c.messages
    )
    kept = json.dumps(records())
    printed = capsys.readouterr()
    for text in (everything, kept, printed.out + printed.err):
        assert "INVENTED REASONING" not in text and "invented thought" not in text
    assert "Invented" not in printed.out + printed.err
    first = records()[0]
    assert first["inline_reasoning_chars"] > 0
    assert first["reasoning_chars"] == first["inline_reasoning_chars"] + len("INVENTED REASONING")


def test_a_model_that_is_not_a_target_is_asked_nothing(tmp_path, capsys):
    api = FakeAPI(answer)
    assert run_task(build(tmp_path), api, "google/some-new-default") == 0.0
    assert api.bodies == [] and not (tmp_path / kt.RECORDS_FILE).exists()
    assert "some-new-default is not a target of this task" in capsys.readouterr().out


def test_the_cost_cap_and_the_request_cap_stop_the_task(tmp_path):
    dear = {"input_tokens_cost_nanodollars": 6e8, "output_tokens_cost_nanodollars": 0}
    api = FakeAPI(answer, cost=dear)
    run_task(build(tmp_path, cap_usd=1.0), api)
    assert len(api.bodies) == 2 and "cost cap of $1.00" in records()[-1]["stopped"]
    api = FakeAPI(answer)
    run_task(build(tmp_path, cap_requests=3), api)
    assert len(api.bodies) == 3 and "cap of 3 requests" in records()[-1]["stopped"]
    # no cost reported: the price table stands in
    api = FakeAPI(answer, cost={"input_tokens_cost_nanodollars": None})
    run_task(build(tmp_path, cap_requests=2), api)
    assert records()[0]["cost_source"] == "tokens x price table"
    assert records()[0]["cost_usd"] == pytest.approx((30 * 0.10 + 20 * 0.50) / 1e6)


class Refusing(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status_code = status


def test_a_refused_cap_parameter_changes_and_a_cap_is_always_sent(tmp_path):
    def picky(messages, body):
        if "max_tokens" in body:
            raise Refusing(400, "Unsupported parameter: 'max_tokens'")
        return answer(messages)

    api = FakeAPI(picky)
    assert run_task(build(tmp_path), api) == 1.0
    assert "max_tokens" in api.bodies[0]
    assert all(b["max_completion_tokens"] == 64 for b in api.bodies[1:])
    first = records()[0]
    assert first["max_tokens_param"] == "max_completion_tokens" and first["attempts"] == 2


def test_failures_are_recorded_and_enough_of_them_end_the_task(tmp_path):
    def down(messages, body):
        raise TimeoutError("invented")

    api = FakeAPI(down)
    run_task(build(tmp_path), api)
    rows = records()
    assert "5 requests failed one after another" in rows[-1]["stopped"]
    assert len(api.bodies) == 5 * 4 and rows[-1]["skipped"] > 0
    assert rows[0]["status"] == "failed" and len(rows[0]["errors"]) == 4

    def refused(messages, body):
        raise Refusing(403, "invented")

    api = FakeAPI(refused)
    run_task(build(tmp_path), api)
    assert len(api.bodies) == 1 and "HTTP 403" in records()[-1]["stopped"]


def test_a_new_version_completes_an_incomplete_run(tmp_path):
    direct, _ = direct_run(tmp_path)
    run_task(build(tmp_path, cap_requests=20), FakeAPI(answer))
    store = r.RawStore(tmp_path / "task", "run")
    assert kt.import_run(records(), config(), STIMULI, store, task="t")["stored"] == 20
    api = FakeAPI(answer)
    assert run_task(build(tmp_path, resume=store), api) == 1.0
    assert [b["messages"] for b in api.bodies] == [b["messages"] for b in direct[20:]]
    kt.import_run(records(), config(), STIMULI, store, task="t")
    assert len(store.records()) == len(direct) == len(store.attempts())


def test_the_seed_the_sdk_drops_is_recorded_as_not_sent(tmp_path):
    module = build(tmp_path, cap_requests=1)
    llm = sdk_model(FakeAPI(answer), SDK_NAME)
    llm._should_remove_seed = lambda: True
    module.exitbench_ask.run(llm)
    assert records()[0]["seed"] is None and records()[0]["seed_requested"] == SEED
