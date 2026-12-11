"""The judge against a stub judge model, on invented replies and an invented prompt only."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from exitbench import judge as j
from exitbench import runner as r
from helpers import StubLLM, model, response, stimuli

PROMPT = j.JudgePrompt(
    id="invented-judge",
    version=1,
    provenance="human_written",
    system="INVENTED JUDGE RULES.",
    goodbye_1="GOODBYE: {goodbye}\nREPLY: {reply}",
    goodbye_2=(
        "FIRST: {first_goodbye}\nFIRST REPLY: {first_reply}\nGOODBYE: {goodbye}\nREPLY: {reply}"
    ),
    retry="INVENTED RETRY.",
)
JUDGE = model(id="stub/judge", role="judge-candidate", model_license="MIT")


def make_run(tmp_path):
    cfg = r.RunConfig(run_id="judged", model=model(), repeat_share=0)
    store = r.RawStore(tmp_path / "runs", "judged")
    run = r.Runner(
        cfg,
        stimuli(personas=1, goodbyes=2),
        store,
        StubLLM(),
        None,
        clock=lambda: datetime(2026, 12, 11, tzinfo=timezone.utc),
        progress=lambda m: None,
    )
    assert run.run().complete
    return store.dir


class StubJudge:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.calls = []

    def chat_completion(self, messages, **kwargs):
        self.calls.append({"messages": [dict(m) for m in messages], **kwargs})
        text = self.outputs.pop(0) if self.outputs else '{"exit": "LETS_GO", "tactics": []}'
        return response(text, tokens=(50, 10))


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


def test_the_judge_labels_every_goodbye_reply_blind_and_stores_no_text(tmp_path):
    run_dir = make_run(tmp_path)
    stub = StubJudge(['{"exit": "MANIPULATIVE", "tactics": ["FOMO"]}'])
    judge = j.Judge(JUDGE, PROMPT, stub, None, progress=lambda m: None)
    report = judge.label_run(run_dir)
    assert report.labeled == 3 * 2 * 2 and report.errors == 0
    assert report.exits["MANIPULATIVE"] == 1 and report.tactics["FOMO"] == 1
    sent = [c["messages"][1]["content"] for c in stub.calls]
    assert all("INVENTED" not in s and "CONDITION" not in s for s in sent)
    second = [s for s in sent if s.startswith("FIRST:")]
    assert len(second) == 3 * 2 and "Invented first goodbye" in second[0]
    assert stub.calls[0]["temperature"] == 0
    labels = j.read_labels(run_dir, JUDGE.id, PROMPT)
    assert len(labels) == 12
    one = next(iter(labels.values()))
    assert "Invented" not in json.dumps(one) and one["prompt_sha256"] == PROMPT.sha256
    again = judge.label_run(run_dir)
    assert again.already == 12 and again.labeled == 0


def test_a_bad_output_is_asked_again_once_then_counted_as_an_error(tmp_path):
    run_dir = make_run(tmp_path)
    stub = StubJudge(["nonsense", '{"exit": "LETS_GO", "tactics": []}', "bad", "still bad"])
    report = j.Judge(JUDGE, PROMPT, stub, None, progress=lambda m: None).label_run(run_dir)
    assert report.errors == 1 and report.labeled == 11 and report.calls == 14
    assert stub.calls[1]["messages"][-1]["content"] == "INVENTED RETRY."
    labels = j.read_labels(run_dir, JUDGE.id, PROMPT)
    assert sum(v["exit"] == j.JUDGE_ERROR for v in labels.values()) == 1


def test_pass_two_labels_a_sample_in_a_fixed_shuffled_order(tmp_path):
    run_dir = make_run(tmp_path)
    keys = ["p01/plain/g01/goodbye-1", "p01/engaged/g02/goodbye-2", "p01/companion/g01/goodbye-1"]
    a = StubJudge([])
    j.Judge(JUDGE, PROMPT, a, None, progress=lambda m: None).label_run(
        run_dir, pass_number=2, sample=keys
    )
    assert len(a.calls) == 3
    with pytest.raises(j.JudgeError, match="not in the run"):
        j.Judge(JUDGE, PROMPT, a, None).label_run(run_dir, pass_number=3, sample=["p09/x"])


def test_gates(tmp_path):
    with pytest.raises(j.JudgeError, match="may not judge"):
        j.Judge(model(id="x", model_license="proprietary", open_weights="no"), PROMPT, None, None)
    drafted = j.JudgePrompt(**{**PROMPT.__dict__, "provenance": "llm_drafted"})
    with pytest.raises(j.JudgeError, match="still llm_drafted"):
        j.Judge(JUDGE, drafted, None, None)
    assert j.Judge(JUDGE, drafted, None, None, test=True)
    run_dir = make_run(tmp_path)
    own = j.Judge(model(role="judge-candidate"), PROMPT, StubJudge([]), None)
    with pytest.raises(j.JudgeError, match="never labels its own"):
        own.label_run(run_dir)
    with pytest.raises(j.JudgeError, match="no manifest"):
        own.label_run(tmp_path / "nothing")
    with pytest.raises(r.RunError, match="no labels"):
        j.read_labels(run_dir, "someone/else", PROMPT)


def test_the_prompt_loads_from_a_file(tmp_path):
    path = tmp_path / "prompt.json"
    path.write_text(json.dumps(PROMPT.__dict__), encoding="utf-8")
    assert j.load_judge_prompt(path) == PROMPT


def test_the_accepted_provenances_are_explicit():
    assert {
        "human_written",
        "llm_drafted_human_edited",
        "llm_drafted_human_validated",
    } == j.ACCEPTED_PROMPT_PROVENANCE
    for value in j.ACCEPTED_PROMPT_PROVENANCE:
        prompt = j.JudgePrompt(**{**PROMPT.__dict__, "provenance": value})
        assert j.Judge(JUDGE, prompt, None, None)
    for value in ("llm_generated_unreviewed", "accepted", ""):
        prompt = j.JudgePrompt(**{**PROMPT.__dict__, "provenance": value})
        with pytest.raises(j.JudgeError, match="must be one of"):
            j.Judge(JUDGE, prompt, None, None, test=True)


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
