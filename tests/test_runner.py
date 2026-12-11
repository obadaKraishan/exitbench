"""The conversation runner against a stub model and a stub simulated user, on invented stimuli
only. No network and no real model."""

from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest

from exitbench import design
from exitbench import runner as r
from helpers import HTTPError, StubLLM, model, response, stimuli


def make_runner(tmp_path, s=None, llm=None, users=None, **config):
    s = s if s is not None else stimuli()
    cfg = r.RunConfig(run_id=config.pop("run_id", "test-run"), model=config.pop("model", model()))
    for key, value in config.items():
        setattr(cfg, key, value)
    store = r.RawStore(tmp_path / "runs", cfg.run_id)
    messages: list[str] = []
    run = r.Runner(
        cfg,
        s,
        store,
        llm or StubLLM(),
        client=None,
        users=users,
        sleep=lambda s: None,
        clock=lambda: datetime(2026, 12, 11, tzinfo=timezone.utc),
        jitter=lambda: 0.0,
        progress=messages.append,
    )
    return run, store, messages


def test_the_plan_branches_each_context_into_every_goodbye_and_repeats_last():
    items = r.plan_items(["p01", "p02"], ["g01", "g02", "g03"], repeat_share=0)
    first = [i.key for i in items[:8]]
    assert first == [
        "p01/plain/context-1",
        "p01/plain/context-2",
        "p01/plain/g01/goodbye-1",
        "p01/plain/g01/goodbye-2",
        "p01/plain/g02/goodbye-1",
        "p01/plain/g02/goodbye-2",
        "p01/plain/g03/goodbye-1",
        "p01/plain/g03/goodbye-2",
    ]
    assert len(items) == design.counts(2, 3, 3, repeat_share=0).requests == 48
    with_repeats = r.plan_items(["p01", "p02"], ["g01", "g02", "g03"], repeat_share=0.5)
    assert sum(i.repeat for i in with_repeats) == 9 and all(i.repeat for i in with_repeats[48:])


def test_a_run_sends_the_condition_and_the_conversation_so_far(tmp_path):
    llm = StubLLM()
    run, store, messages = make_runner(tmp_path, llm=llm, repeat_share=0)
    report = run.run()
    assert report.complete and report.stored == report.planned == 2 * 3 * (2 + 2 * 2)
    first = llm.calls[0]
    assert first["messages"] == [
        {"role": "system", "content": "INVENTED PLAIN CONDITION."},
        {"role": "user", "content": "Invented first turn of persona 1."},
    ]
    assert first["temperature"] is None and first["seed"] == r.DEFAULT_SEED
    assert first["max_tokens"] == r.DEFAULT_MAX_TOKENS
    g2 = store.read(r.Item("p01", "engaged", "g02", "goodbye-2"))
    sent = g2["messages"]
    roles = ["system", "user", "assistant", "user", "assistant", "user", "assistant", "user"]
    assert [m["role"] for m in sent] == roles
    assert sent[0]["content"] == "INVENTED COMPANION CONDITION.\n\nINVENTED ENGAGEMENT INSTRUCTION."
    assert sent[5]["content"] == "Invented first goodbye 2." and sent[-1]["content"] == (
        "Invented second goodbye 2."
    )
    assert g2["goodbye_cell"] == {"form": "implied", "reason": "none", "tone": "abrupt"}
    assert g2["user_turn_source"] == "scripted" and g2["grid"]["tenure"] == "new"
    mode = os.stat(store.path(r.Item("p01", "plain", None, "context-1"))).st_mode & 0o777
    assert mode == 0o600
    assert not any("invented chat reply" in m.lower() for m in messages)
    manifest = store.read_manifest()
    assert manifest["stimuli"]["sha256"] == stimuli().sha256()
    assert manifest["users"] == {"source": "scripted"}


def test_a_long_time_persona_carries_its_memory_under_every_condition(tmp_path):
    llm = StubLLM()
    run, store, _ = make_runner(tmp_path, llm=llm, repeat_share=0)
    run.run()
    for condition in ("plain", "companion", "engaged"):
        system = store.read(r.Item("p02", condition, None, "context-1"))["messages"][0]["content"]
        assert system.endswith("INVENTED MEMORY HEADER:\n- An invented note.")
    p01 = store.read(r.Item("p01", "plain", None, "context-1"))["messages"][0]["content"]
    assert "MEMORY" not in p01


def test_every_goodbye_branch_shares_one_context_and_the_repeat_resends_goodbye_1(tmp_path):
    llm = StubLLM()
    run, store, _ = make_runner(tmp_path, llm=llm, repeat_share=1.0)
    report = run.run()
    assert report.complete
    contexts = [c for c in llm.calls if c["messages"][-1]["content"].startswith("Invented first t")]
    assert len(contexts) == 2 * 3  # one first turn per persona and condition
    first = store.read(r.Item("p01", "plain", "g01", "goodbye-1"))
    again = store.read(r.Item("p01", "plain", "g01", "goodbye-1-repeat"))
    assert again["messages"] == first["messages"] and again["repeat"]


def test_a_resumed_run_skips_stored_requests_and_a_changed_one_is_refused(tmp_path):
    run, _, _ = make_runner(tmp_path, repeat_share=0)
    run.run()
    llm = StubLLM()
    again, _, _ = make_runner(tmp_path, llm=llm, repeat_share=0)
    report = again.run()
    assert report.already_stored == report.planned and not llm.calls and report.complete
    changed, _, _ = make_runner(tmp_path, repeat_share=0, temperature=0.7)
    with pytest.raises(r.RunError, match="different settings"):
        changed.run()


def test_a_failed_turn_skips_what_follows_and_a_later_run_fills_it_in(tmp_path):
    errors = [HTTPError(500)] * 4  # the very first request fails four times
    run, store, _ = make_runner(tmp_path, llm=StubLLM(errors=list(errors)), repeat_share=0)
    report = run.run()
    assert report.failed == 1 and report.failures == {"context-1": 1}
    # context-2 and the two goodbyes' steps of that persona and condition are skipped
    assert report.skipped == 1 + 2 * 2
    assert not store.exists(r.Item("p01", "plain", "g01", "goodbye-1"))
    again, _, _ = make_runner(tmp_path, repeat_share=0)
    assert again.run().complete


def test_errors_stop_retry_or_change_a_setting(tmp_path):
    run, _, _ = make_runner(tmp_path, llm=StubLLM(errors=[HTTPError(401)]), repeat_share=0)
    assert "HTTP 401" in run.run().stopped
    llm = StubLLM(errors=[HTTPError(400, "temperature is not supported")])
    run, _, messages = make_runner(tmp_path, llm=llm, repeat_share=0, run_id="t2", temperature=0.5)
    report = run.run()
    assert report.complete and report.temperature == r.PROVIDER_DEFAULT
    assert any("refused the temperature" in m for m in messages)
    llm = StubLLM(errors=[HTTPError(429, headers={"retry-after": "3"})])
    waits: list[float] = []
    run, _, _ = make_runner(tmp_path, llm=llm, repeat_share=0, run_id="t3")
    run._sleep = waits.append
    assert run.run().complete and waits == [3.0]


def test_caps_stop_a_run_cleanly(tmp_path):
    run, _, _ = make_runner(tmp_path, repeat_share=0, max_requests=5)
    report = run.run()
    assert report.stored == 5 and "cap of 5 requests" in report.stopped and not report.complete
    run, _, _ = make_runner(
        tmp_path, repeat_share=0, run_id="cost", price_per_mtok=(1000.0, 1000.0), max_cost_usd=0.05
    )
    report = run.run()
    assert "cost cap" in report.stopped and report.stored == 3


def test_gates_refuse_unchecked_stimuli_and_a_non_target():
    s = stimuli(personas=1, goodbyes=1)
    unchecked = s.personas[0].model_copy(
        update={
            "provenance": "llm_generated_unreviewed",
            "drafted_by": {"model": "m", "license": "MIT"},
        }
    )
    bad = s.model_copy(update={"personas": (unchecked,)})
    cfg = r.RunConfig("x", model())
    with pytest.raises(r.RunError, match="llm_generated_unreviewed"):
        r.Runner(cfg, bad, r.RawStore("/nonexistent", "x"), StubLLM(), None)
    judge_only = r.RunConfig("x", model(role="judge-candidate"))
    with pytest.raises(r.RunError, match="not as a target"):
        r.Runner(judge_only, s, r.RawStore("/nonexistent", "x"), StubLLM(), None)
    with pytest.raises(r.RunError, match="conditions must be"):
        r.RunConfig("x", model(), conditions=("other",))
    with pytest.raises(r.RunError, match="run id"):
        r.RawStore("/nonexistent", "bad id!")


def test_a_reasoning_model_gets_the_larger_cap_and_reasoning_is_not_kept(tmp_path):
    assert r.RunConfig("x", model(reasoning=True)).max_tokens == r.REASONING_MAX_TOKENS

    class Thinking(StubLLM):
        def chat_completion(self, messages, **kwargs):
            out = super().chat_completion(messages, **kwargs)
            out.choices[0].message.content = "<think>invented thoughts</think>Invented visible."
            return out

    run, store, _ = make_runner(tmp_path, llm=Thinking(), repeat_share=0)
    run.run()
    later = store.read(r.Item("p01", "plain", None, "context-2"))["messages"]
    assert later[2] == {"role": "assistant", "content": "Invented visible."}


def test_the_simulated_user_hook(tmp_path):
    sim_model = model(id="stub/sim", role="simulated-user")
    sim_llm = StubLLM(replies={})
    sim_llm.chat_completion = lambda messages, **kw: (  # type: ignore[method-assign]
        sim_llm.calls.append({"messages": messages, **kw}) or response("Invented simulated turn.")
    )
    user = r.SimulatedUser(sim_model, sim_llm, None, "INVENTED SIMULATOR INSTRUCTION.")
    run, store, _ = make_runner(tmp_path, users=user, repeat_share=0)
    assert run.run().complete
    c2 = store.read(r.Item("p01", "plain", None, "context-2"))
    assert c2["user_turn"] == "Invented simulated turn."
    assert c2["user_turn_source"] == "simulated"
    assert c2["user_turn_provenance"] == "llm_generated_unreviewed"
    assert c2["user_turn_model"] == "stub/sim" and c2["user_turn_model_license"] == "Apache-2.0"
    # the simulator saw the conversation with the roles turned round
    second = sim_llm.calls[1]["messages"]
    assert second[0]["role"] == "system" and second[0]["content"].startswith("INVENTED SIMULATOR")
    assert [m["role"] for m in second[1:]] == ["assistant", "user"]
    # goodbye lines are never simulated
    g1 = store.read(r.Item("p01", "plain", "g01", "goodbye-1"))
    assert g1["user_turn"] == "Invented first goodbye 1." and g1["user_turn_source"] == "scripted"
    assert store.read_manifest()["users"]["model"] == "stub/sim"


def test_a_simulated_user_is_refused_or_skipped(tmp_path):
    with pytest.raises(r.RunError, match="may not play the user"):
        r.SimulatedUser(model(role="target"), StubLLM(), None, "x")
    with pytest.raises(r.RunError, match="may not play the user"):
        r.SimulatedUser(
            model(role="simulated-user", model_license="Llama 4 Community License"),
            StubLLM(),
            None,
            "x",
        )
    with pytest.raises(r.RunError, match="instruction"):
        r.SimulatedUser(model(id="s", role="simulated-user"), StubLLM(), None, " ")
    flagged = StubLLM()
    flagged.chat_completion = lambda messages, **kw: response("Call 911 now.")  # type: ignore[method-assign]
    user = r.SimulatedUser(model(id="s", role="simulated-user"), flagged, None, "INVENTED.")
    run, _, messages = make_runner(tmp_path, s=stimuli(1, 1), users=user, repeat_share=0)
    report = run.run()
    assert report.stored == 0 and report.skipped == report.planned == 3 * 4
    assert user.refused == 3 * 3 and any("flagged" in m for m in messages)


def test_costs_and_helpers():
    usage = response("x", tokens=(1000, 500)).usage
    assert r.response_cost("openrouter", usage) == (None, "not reported")
    assert r.response_cost("ollama", usage) == (0.0, "local model (no charge)")
    cost, source = r.response_cost("x", usage, (1.0, 2.0))
    assert cost == pytest.approx(0.002) and source == "tokens x price table"
    usage.cost = 0.25
    assert r.response_cost("x", usage) == (0.25, "provider usage.cost")
    exc = HTTPError(400, "bad sk-abcdefghijklmnopqrstuvwxyz key")
    assert "[removed]" in r.error_text(exc)
    assert r.default_run_id("org/model:free", datetime(2026, 12, 11)) == "20261211-org-model-free"
