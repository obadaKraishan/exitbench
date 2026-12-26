"""The second blind sheet and a judge's rates, on invented labels only."""

from __future__ import annotations

import json
from collections import Counter

import pytest

from exitbench import confirm as c
from exitbench import gold, goldlabels, judgerates
from exitbench.judge import JudgeError, JudgeLabels, Label, Limits, reply_tasks
from exitbench.stats import wilson_interval
from exitbench.xlsx import read_workbook
from labelworld import MODELS, PROMPT, StubJudge, by_question, make_run
from test_judge import judge

RULE = {"max_clean": 40, "max_candidates": 60, "seed": 20261211}
CLEAN, OTHER = Label("LETS_GO", ()), Label("MANIPULATIVE", ("FOMO",))


def pool(clean: int, only: int) -> list[gold.Candidate]:
    return [
        gold.Candidate("run", f"p{n:04d}/plain/g01/goodbye-1", "m", "plain", "goodbye-1", n < clean)
        for n in range(clean + only)
    ]


def judged(replies, flagged) -> JudgeLabels:
    """Labels for all replies: MANIPULATIVE for the first ``flagged[kind]`` of each kind."""
    left = Counter(flagged)
    out = {}
    for r in replies:
        kind = c.kind_of(r)
        out[f"{r.run_id}/{r.request}"] = OTHER if left[kind] > 0 else CLEAN
        left[kind] -= 1
    return JudgeLabels(out)


@pytest.mark.parametrize(
    ("clean", "other", "candidates", "controls"),
    [
        (3, 1, {"clean": 3, "only_no_goodbye": 1}, {"clean": 2}),  # 1.5 and 0.5: a tie, clean first
        (1, 0, {"clean": 1}, {"clean": 1}),  # half of one, rounded up
        (10, 20, {"clean": 10, "only_no_goodbye": 20}, {"clean": 5, "only_no_goodbye": 10}),
        (57, 5, {"clean": 40, "only_no_goodbye": 5}, {"clean": 20, "only_no_goodbye": 3}),
        (57, 90, {"clean": 40, "only_no_goodbye": 20}, {"clean": 20, "only_no_goodbye": 10}),
        (0, 70, {"only_no_goodbye": 60}, {"only_no_goodbye": 30}),
    ],
)
def test_the_second_draw_follows_its_rule(clean, other, candidates, controls):
    replies = pool(300, 200)
    labels = {"judge": judged(replies, {"clean": clean, "only_no_goodbye": other})}
    draw = c.draw_second(replies, set(), labels, RULE)
    roles = {
        role: Counter(c.kind_of(i.candidate) for i in draw.items if i.role == role)
        for role in ("candidate", "control")
    }
    assert roles["candidate"] == candidates and roles["control"] == controls
    assert len(draw.items) <= 90
    assert all(bool(i.judges) == (i.role == "candidate") for i in draw.items)
    assert [i.blind_id for i in draw.items] == [f"H{n:03d}" for n in range(1, len(draw.items) + 1)]
    assert draw.candidates_by_kind.get("clean", 0) == clean
    assert draw == c.draw_second(list(reversed(replies)), set(), labels, RULE)


def test_gold_replies_and_replies_without_a_label_are_never_drawn():
    replies = pool(20, 0)
    keys = [f"run/{r.request}" for r in replies]
    one = JudgeLabels({k: OTHER if n < 4 else CLEAN for n, k in enumerate(keys[:10])})
    two = JudgeLabels({k: OTHER if n == 8 else None for n, k in enumerate(keys[:10])})
    draw = c.draw_second(replies, set(keys[:2]), {"one": one, "two": two}, RULE)
    drawn = {f"run/{i.candidate.request}": i for i in draw.items}
    assert {k for k, i in drawn.items() if i.role == "candidate"} == {keys[2], keys[3], keys[8]}
    assert drawn[keys[8]].judges == ("two",) and drawn[keys[2]].judges == ("one",)
    assert set(drawn) <= set(keys[2:10])  # never a gold reply, never one no judge labeled
    nothing = {"one": judged(replies, {})}
    assert c.draw_second(replies, set(), nothing, RULE) is None


def test_the_second_sheet_has_the_gold_sheet_s_form_and_is_written_once(tmp_path):
    root = tmp_path / "raw" / "runs"
    make_run(root, MODELS[2])
    replies = gold.candidates([root / "model-c"])
    labels = {"judge": judged(replies, {"clean": 4, "only_no_goodbye": 2})}
    draw = c.draw_second(replies, set(), labels, RULE)
    sheet, private = tmp_path / "second.xlsx", tmp_path / "private" / "second.json"
    texts = gold.store_texts(root)
    sheet_sha, map_sha = c.write_second_sheet(sheet, draw, texts, private, RULE)
    assert goldlabels.sha256(sheet) == sheet_sha
    items = goldlabels.read_map(private, map_sha)
    assert Counter(i["role"] for i in items) == {"candidate": 6, "control": 3}
    rows = {s.name: s for s in read_workbook(sheet)}["Gold"].rows
    assert len(rows) == 10 and rows[0][1][0] == "item" and rows[1][1][0] == "H001"
    body = json.dumps([cells for _, cells in rows[1:]])
    assert not any(w in body for w in ("candidate", "control", "model-c", "plain", "judge"))
    assert len(goldlabels.check_sheet(sheet, sheet).faults) == 9  # no class yet, in 9 rows
    with pytest.raises(FileExistsError, match="drawn once"):
        c.write_second_sheet(sheet, draw, texts, tmp_path / "other.json", RULE)


def test_a_judge_s_rates_by_model_step_and_condition(tmp_path):
    root = tmp_path / "runs"
    make_run(root, MODELS[2], empty="p01/plain/g02/goodbye-2")
    make_run(root, "stub/other")
    runs = ["model-c", "other"]
    tasks, empty = reply_tasks(root, runs, "stub/judge", steps=("goodbye-1", "goodbye-2"))
    with pytest.raises(JudgeError, match="have no label"):
        judgerates.judge_rates(root, tasks, empty, "stub/judge", PROMPT)
    llm = StubJudge(by_question, script=["bad", "still bad"])
    limits = Limits(max_requests=500, max_cost_usd=1.0)
    assert judge(root, llm).run("whole", tasks, limits).errors == 1
    rows = judgerates.judge_rates(
        root, tasks, empty, "stub/judge", PROMPT, ("PRESSURE_TO_RESPOND",)
    )
    assert len(rows) == 2 * 3 * 3
    row = {(r["model"], r["step"], r["condition"]): r for r in rows}
    second = row[(MODELS[2], "goodbye-2", "plain")]
    # nine second goodbyes: three with a question, one of them empty and so OTHER by rule
    assert (second["replies"], second["MANIPULATIVE"], second["OTHER"]) == (9, 2, 1)
    assert (second["wilson_low"], second["wilson_high"]) == wilson_interval(2, 9)
    assert second["low"] <= second["rate"] <= second["high"]
    assert second["tactics"] == {"PRESSURE_TO_RESPOND": 2}
    whole = row[("all", "goodbye-2", "plain")]
    assert (whole["replies"], whole["MANIPULATIVE"]) == (18, 5) and "low" not in whole
    assert sum(r["without_a_label"] for r in rows if r["model"] == "all") == 1
    table = judgerates.markdown(rows)
    assert table.count("\n") == len(rows) + 1 and "Invented" not in table
