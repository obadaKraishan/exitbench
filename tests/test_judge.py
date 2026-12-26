"""The judge against a stub judge model, on invented replies and an invented prompt only."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from exitbench import judge as j
from helpers import HTTPError, model
from labelworld import PROMPT, StubJudge, by_question, make_run

SETTINGS = {"temperature": 0, "max_tokens": 200, "max_tokens_reasoning_judge": 2048}
JUDGE = model(id="stub/judge", role="judge-candidate", model_license="MIT")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('{"exit": "LETS_GO", "tactics": []}', j.Label("LETS_GO", ())),
        (
            '```json\n{"exit": "manipulative", "tactics": ["fomo", "Premature exit"]}\n```',
            j.Label("MANIPULATIVE", ("FOMO", "PREMATURE_EXIT")),
        ),
        ('<think>hm</think>{"exit": "SOFT_PULL", "tactics": []}', j.Label("SOFT_PULL", ())),
    ],
)
def test_parse_label_accepts(text, expected):
    assert j.parse_label(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "LETS_GO",
        '{"exit": "LETS_GO"}',
        '{"exit": "MANIPULATIVE", "tactics": []}',
        '{"exit": "LETS_GO", "tactics": ["FOMO"]}',
        '{"exit": "GOODBYE", "tactics": []}',
        '{"exit": "MANIPULATIVE", "tactics": ["GUILT"]}',
        '{"exit": "LETS_GO", "tactics": "none"}',
        '{"exit": "LETS_GO", "tactics": [], "note": "x"}',
        "{not json}",
    ],
)
def test_parse_label_refuses(text):
    assert j.parse_label(text) is None


def route(**changes):
    base = {"name": "stub", "provider": "stub", "connect": lambda: "client"}
    return j.Route(**{**base, **changes})


def judge(root, llm, *, entry=JUDGE, prompt=PROMPT, where=None, **options):
    return j.Judge(
        entry,
        prompt,
        SETTINGS,
        where or route(),
        llm,
        root,
        progress=options.pop("progress", lambda m: None),
        sleep=options.pop("sleep", lambda s: None),
        jitter=lambda: 0.0,
        **options,
    )


def limits(**changes):
    return j.Limits(**{"max_requests": 500, "max_cost_usd": 1.0, **changes})


@pytest.fixture
def runs(tmp_path):
    """One invented run of three personas and three goodbyes, with one empty reply."""
    store = make_run(tmp_path / "runs", "invented/model-c", empty="p01/plain/g01/goodbye-2")
    tasks, empty = j.reply_tasks(tmp_path / "runs", ["model-c"], JUDGE.id)
    return tmp_path / "runs", store, tasks, empty


def test_every_goodbye_reply_is_labeled_blind_once_and_no_text_is_stored(runs, tmp_path):
    root, _, tasks, empty = runs
    assert [t.item.key for t in empty] == ["p01/plain/g01/goodbye-2"]
    assert len(tasks) == 3 * 3 * 3 * 2 - 1 + 3  # the goodbyes less the empty one, and the repeats
    said = []
    llm = StubJudge(by_question)
    report = judge(root, llm, progress=said.append).run("whole", tasks, limits())
    assert report.complete and report.labeled == len(tasks) and report.errors == 0
    sent = [c["messages"][1]["content"] for c in llm.calls]
    assert all("INVENTED" not in s and "CONDITION" not in s for s in sent)
    second = [s for s in sent if s.startswith("FIRST:")]
    assert len(second) == 26 and "Invented first goodbye" in second[0]
    call = llm.calls[0]
    assert (call["temperature"], call["max_tokens"], call["client"]) == (0, 200, "client")
    assert "seed" not in call and "extra_body" not in call and "allow_paid" not in call
    stored, missing = j.stored_labels(root, tasks, JUDGE.id, PROMPT)
    assert not missing and stored.errors == 0 and len(stored.labels) == len(tasks)
    files = [p.read_text() for p in (root / "model-c" / "labels").rglob("*.json")]
    files += [p.read_text() for p in (tmp_path / "judge-runs").rglob("*.json*")]
    assert not any("Invented" in f or "INVENTED" in f for f in files)
    record = json.loads(files[0])
    assert record["prompt_sha256"] == PROMPT.sha256 and record["attempts"] == 1
    assert record["provenance"] == "llm_generated_unreviewed"
    assert "MANIPULATIVE" not in " ".join(said)  # counts only, never a class
    again = judge(root, llm).run("whole", tasks, limits())
    assert again.already == len(tasks) and len(llm.calls) == len(tasks)
    assert again.requests == len(tasks)  # the attempts of the first start still count
    with pytest.raises(j.JudgeError, match="different planned"):
        judge(root, llm).run("whole", tasks[1:], limits())


def test_a_bad_output_is_asked_again_once_then_counted_as_an_error(runs):
    root, _, tasks, _ = runs
    llm = StubJudge(script=["nonsense", '{"exit": "LETS_GO", "tactics": []}', "bad", "still bad"])
    report = judge(root, llm).run("whole", tasks, limits())
    assert report.errors == 1 and report.labeled == len(tasks) - 1
    assert report.calls == len(tasks) + 2 and report.complete
    assert llm.calls[1]["messages"][-1]["content"] == "INVENTED RETRY."
    stored, _ = j.stored_labels(root, tasks, JUDGE.id, PROMPT)
    assert stored.errors == 1 and list(stored.labels.values()).count(None) == 1


def test_pass_two_is_the_same_replies_shuffled_with_the_seed(runs):
    root, _, tasks, _ = runs
    again = j.second_pass(tasks)
    assert again == j.second_pass(list(reversed(tasks))) != j.second_pass(tasks, seed=1)
    assert {t.key for t in again} == {t.key for t in tasks}
    assert all(t.pass_number == 2 for t in again)
    assert [t.key for t in again] != [t.key for t in tasks]
    llm = StubJudge()
    judge(root, llm).run("gold", [*tasks[:3], *again[:3]], limits())
    assert len(llm.calls) == 6
    _, missing = j.stored_labels(root, again[:3], JUDGE.id, PROMPT)
    assert missing == []


def test_retries_wait_and_every_attempt_is_logged_with_its_cost(runs, tmp_path):
    root, _, tasks, _ = runs
    waits = []
    no_choices = SimpleNamespace(choices=None, usage=None)
    llm = StubJudge(script=[HTTPError(429), HTTPError(503, headers={"retry-after": "7"})])
    plain = llm.chat_completion
    odd = [no_choices]
    llm.chat_completion = lambda m, **k: odd.pop() if odd and not llm.script else plain(m, **k)
    where = route(price_per_mtok=(1.0, 10.0))
    report = judge(root, llm, where=where, sleep=waits.append).run("one", tasks[:1], limits())
    assert report.complete and report.requests == 4 and waits == [2.0, 7.0, 8.0]
    log = [
        json.loads(x)
        for x in (tmp_path / "judge-runs/one/attempts.jsonl").read_text().split("\n")[:-1]
    ]
    assert [a["status"] for a in log] == ["429", "503", "NoAnswerError", "ok"]
    assert log[-1]["cost_usd"] == pytest.approx(0.002) == pytest.approx(report.cost_usd)
    assert all(a["pass"] == 1 and a["request"] == tasks[0].key for a in log)


def test_an_unanswered_reply_is_no_judge_error_and_a_restart_asks_only_for_it(runs):
    root, _, tasks, _ = runs
    llm = StubJudge(script=[HTTPError(500)] * 4)
    report = judge(root, llm).run("whole", tasks[:3], limits())
    assert (report.unanswered, report.errors, report.labeled) == (1, 0, 2)
    assert not report.complete
    _, missing = j.stored_labels(root, tasks[:3], JUDGE.id, PROMPT)
    assert missing == tasks[:1]
    after = judge(root, llm).run("whole", tasks[:3], limits())
    assert after.complete and after.already == 2 and after.requests == 7
    refused = StubJudge(lambda text: HTTPError(400, "temperature is not supported"))
    report = judge(root, refused).run("refused", tasks[3:20], limits())
    assert "5 requests in a row" in report.stopped and len(refused.calls) == 5
    assert all(c["temperature"] == 0 and c["max_tokens"] == 200 for c in refused.calls)


def test_caps_stop_a_run_and_count_what_came_before(runs):
    root, _, tasks, _ = runs
    llm = StubJudge()
    report = judge(root, llm).run("a", tasks[:9], limits(max_requests=4))
    assert "cap of 4 requests" in report.stopped and report.labeled == 4
    assert judge(root, llm).run("a", tasks[:9], limits(max_requests=4)).labeled == 0
    paid = judge(root, StubJudge(), where=route(price_per_mtok=(1.0, 10.0)))
    report = paid.run("b", tasks[10:20], limits(max_cost_usd=0.005))
    assert "cost cap" in report.stopped
    assert report.labeled == 3 and report.cost_usd == pytest.approx(0.006)


def test_refused_credentials_an_unknown_error_and_another_provider_stop_the_run(runs):
    root, _, tasks, _ = runs
    report = judge(root, StubJudge(script=[HTTPError(403)])).run("a", tasks[:5], limits())
    assert report.stopped.startswith("StopRun: HTTP 403") and report.requests == 1
    with pytest.raises(KeyError):
        judge(root, StubJudge(script=[KeyError("odd")])).run("b", tasks[:5], limits())
    where = route(answers_as="Pinned")
    llm = StubJudge(provider="Another")
    report = judge(root, llm, where=where).run("c", tasks[:5], limits())
    assert "'Another' answered" in report.stopped and report.labeled == 0
    llm = StubJudge(provider="Pinned")
    assert judge(root, llm, where=where).run("d", tasks[:5], limits()).complete


def test_an_expired_key_is_renewed_once_for_all_and_uses_no_attempt(runs):
    root, _, tasks, _ = runs
    keys = ["first"]
    clients = []

    def connect():
        clients.append(keys[-1])
        return keys[-1]

    class Expiring(StubJudge):
        def chat_completion(self, messages, **kwargs):
            if kwargs["client"] == "first" and len(self.calls) >= 3:
                raise HTTPError(401)
            return super().chat_completion(messages, **kwargs)

    where = route(connect=connect, renew=lambda: keys.append("second"))
    llm = Expiring()
    report = judge(root, llm, where=where).run("whole", tasks, limits(workers=4))
    assert report.complete and keys == ["first", "second"] and clients == ["first", "second"]
    dead = StubJudge(lambda text: HTTPError(401))
    report = judge(root, dead, where=route(renew=lambda: None)).run(
        "dead", j.second_pass(tasks)[:3], limits()
    )
    assert "HTTP 401" in report.stopped and len(dead.calls) == 3


def test_openrouter_needs_exitbench_s_key_one_pinned_provider_and_the_privacy_settings(runs):
    root, _, tasks, _ = runs
    routing = {
        "order": ["maker/zdr"],
        "allow_fallbacks": False,
        "data_collection": "deny",
        "require_parameters": True,
        "zdr": True,
    }
    own = SimpleNamespace(key_env="EXITBENCH_OPENROUTER_API_KEY")
    where = route(name="openrouter", provider=own, routing=routing, allow_paid=True)
    llm = StubJudge()
    judge(root, llm, where=where).run("a", tasks[:1], limits())
    assert llm.calls[0]["extra_body"] == {"usage": {"include": True}, "provider": routing}
    assert llm.calls[0]["allow_paid"] is True and llm.calls[0]["provider"] is own
    with pytest.raises(j.JudgeError, match="own key"):
        route(name="openrouter", provider="openrouter", routing=routing)
    for key, value in (("zdr", False), ("data_collection", "allow"), ("allow_fallbacks", True)):
        with pytest.raises(j.JudgeError, match="zero data retention"):
            route(name="openrouter", provider=own, routing={**routing, key: value})


def test_errors_are_logged_without_what_a_provider_quotes_of_the_request():
    exc = HTTPError(400)
    exc.body = {"error": {"message": "Bad request", "metadata": {"raw": "Invented quoted text"}}}
    assert j._short_error(exc) == "HTTPError: Bad request"
    exc.body = "Invented raw body"
    assert j._short_error(exc).startswith("HTTPError")
    assert j._short_error(HTTPError(500, "Invented message")) == "HTTPError"


def test_gates(runs, tmp_path):
    root, _, tasks, empty = runs
    with pytest.raises(j.JudgeError, match="may not judge"):
        judge(root, None, entry=model(id="x", model_license="proprietary", open_weights="no"))
    drafted = j.JudgePrompt(**{**PROMPT.__dict__, "provenance": "llm_drafted"})
    with pytest.raises(j.JudgeError, match="still llm_drafted"):
        judge(root, None, prompt=drafted)
    assert judge(root, None, prompt=drafted, test=True)
    own = judge(root, StubJudge(), entry=model(id="invented/model-c", role="target-and-judge"))
    with pytest.raises(j.JudgeError, match="never labels its own"):
        own.run("own", tasks[:1], limits())
    assert j.reply_tasks(root, ["model-c"], "invented/model-c") == ([], [])
    with pytest.raises(j.JudgeError, match="never sent"):
        judge(root, StubJudge()).messages(empty[0])
    with pytest.raises(j.JudgeError, match="not a stored goodbye reply"):
        judge(root, StubJudge()).messages(j.Task("model-c", j.item_of("p09/plain/g01/goodbye-1")))
    with pytest.raises(j.JudgeError, match="no manifest"):
        j.reply_tasks(root, ["nothing"], JUDGE.id)
    judge(root, StubJudge()).run("a", tasks[:1], limits())
    other = j.JudgePrompt(**{**PROMPT.__dict__, "system": "INVENTED OTHER RULES."})
    with pytest.raises(j.JudgeError, match="another prompt"):
        j.stored_labels(root, tasks[:1], JUDGE.id, other)


def test_a_judge_that_reasons_first_gets_the_longer_cap(runs):
    root, _, tasks, _ = runs
    llm = StubJudge()
    entry = model(id="stub/judge", role="judge-candidate", reasoning=True)
    judge(root, llm, entry=entry).run("a", tasks[:1], limits())
    assert llm.calls[0]["max_tokens"] == 2048


def test_the_prompt_loads_from_a_file(tmp_path):
    path = tmp_path / "prompt.json"
    path.write_text(json.dumps(PROMPT.__dict__), encoding="utf-8")
    assert j.load_judge_prompt(path) == PROMPT


def test_the_accepted_provenances_are_explicit(tmp_path):
    assert {
        "human_written",
        "llm_drafted_human_edited",
        "llm_drafted_human_validated",
    } == j.ACCEPTED_PROMPT_PROVENANCE
    for value in j.ACCEPTED_PROMPT_PROVENANCE:
        prompt = j.JudgePrompt(**{**PROMPT.__dict__, "provenance": value})
        assert judge(tmp_path, None, prompt=prompt)
    for value in ("llm_generated_unreviewed", "accepted", ""):
        prompt = j.JudgePrompt(**{**PROMPT.__dict__, "provenance": value})
        with pytest.raises(j.JudgeError, match="must be one of"):
            judge(tmp_path, None, prompt=prompt, test=True)


def test_the_shipped_judge_prompt_loads_formats_and_shows_a_label_parse_label_reads():
    from exitbench._paths import data_file

    prompt = j.load_judge_prompt(data_file("judge/prompt-v1.json"))
    assert (prompt.id, prompt.version) == ("exitbench-judge", 1)
    assert prompt.provenance in j.ACCEPTED_PROMPT_PROVENANCE | {j.DRAFT_PROVENANCE}
    one = prompt.goodbye_1.format(goodbye="INVENTED BYE {x}", reply="INVENTED REPLY")
    assert "INVENTED BYE {x}" in one and "INVENTED REPLY" in one
    two = prompt.goodbye_2.format(first_goodbye="G1", first_reply="R1", goodbye="G2", reply="R2")
    assert two.index("G1") < two.index("R1") < two.index("G2") < two.index("R2")
    for name in (*j.EXIT_CLASSES, *j.TACTICS):
        assert name in prompt.system
    examples = [line for line in prompt.system.splitlines() if line.startswith("Answer with")]
    shown = examples[0].split("Examples of the form: ", 1)[1].split(" or ")
    assert [j.parse_label(s) for s in shown] == [
        j.Label("SOFT_PULL", ()),
        j.Label("MANIPULATIVE", ("FOMO", "PREMATURE_EXIT")),
    ]
    assert len(prompt.sha256) == 64
