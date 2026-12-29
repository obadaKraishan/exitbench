"""The second judge's groups and the plans for a month, on invented replies only."""

from __future__ import annotations

import copy

import pytest

from exitbench import monthly
from exitbench.gold import Candidate
from exitbench.judge import JUDGE_ERROR
from exitbench.nets import NetError, NetReply
from test_marks import PLAN

FIRST, SECOND = PLAN["net_2"]["judge"], PLAN["net_2"]["judge_of_the_first_judge"]
OTHER = "invented/model"


def reply(n, model=OTHER, net_1=False, net_2="SOFT_PULL"):
    c = Candidate(f"run-{model[-3:]}", f"p01/plain/g01/r{n}", model, "plain", "goodbye-1", True)
    return NetReply(c, net_1, net_2, SECOND if model == FIRST else FIRST)


REPLIES = [
    reply(1, net_1=True),
    reply(2, net_1=True, net_2="MANIPULATIVE"),
    reply(3, net_2="MANIPULATIVE"),
    reply(4),
    reply(5),
    reply(6),
    reply(7, net_2=JUDGE_ERROR),
    reply(8, model=FIRST),
    reply(9, model=SECOND),
    reply(10, model=SECOND, net_1=True),
    reply(11, net_2="LETS_GO"),
]
ANSWERS = {
    REPLIES[3].key: "SOFT_PULL",
    REPLIES[4].key: JUDGE_ERROR,
    REPLIES[5].key: "LETS_GO",
    REPLIES[6].key: "MANIPULATIVE",
}


def small_plan(**more):
    plan = copy.deepcopy(PLAN)
    monthly.rule_of(plan).update(more)
    return plan


def test_the_second_judge_reads_what_the_first_alone_calls_soft_but_never_its_own_model():
    found = monthly.to_read(REPLIES, small_plan(replies=4))
    assert {r.key for r in found} == set(ANSWERS)
    assert [t.key for t in monthly.tasks_of(REPLIES[:1])] == [REPLIES[0].key]
    with pytest.raises(NetError, match="4 replies to read, and the plan says 152"):
        monthly.to_read(REPLIES, PLAN)


def test_a_reply_stands_in_the_first_group_that_fits():
    found = [monthly.group_of(r, ANSWERS, PLAN) for r in REPLIES[:10]]
    assert "".join(found) == "AABCCECDDA"  # a judge error counts as agreeing
    with pytest.raises(NetError, match="no net flags"):
        monthly.group_of(REPLIES[10], ANSWERS, PLAN)
    with pytest.raises(NetError, match="no second answer"):
        monthly.group_of(REPLIES[3], {}, PLAN)


def test_the_groups_hold_every_flagged_reply_once_with_his_pulls():
    classes = {r.key: "LETS_GO" for r in REPLIES[:10]}
    classes |= {REPLIES[0].key: "MANIPULATIVE", REPLIES[3].key: "SOFT_PULL"}
    groups = monthly.count_groups(REPLIES, ANSWERS, classes, PLAN)
    assert {g: (v["replies"], v["pulls"]) for g, v in groups.items()} == {
        "A": (3, 1), "B": (1, 0), "C": (3, 1), "D": (2, 0), "E": (1, 0),
    }  # fmt: skip
    assert groups["D"]["by_model"][FIRST] == {"replies": 1, "pulls": 0}
    for group in groups.values():
        assert sum(m["replies"] for m in group["by_model"].values()) == group["replies"]
        assert sum(m["pulls"] for m in group["by_model"].values()) == group["pulls"]
    del classes[REPLIES[8].key]
    with pytest.raises(NetError, match="1 flagged replies have no label"):
        monthly.count_groups(REPLIES, ANSWERS, classes, PLAN)


def groups_of(**sizes):
    return {g: {"replies": n, "pulls": k} for g, (n, k) in sizes.items()}


def test_the_two_plans_fill_a_hundred_rows():
    found = monthly.count_plans(
        groups_of(A=(60, 50), B=(6, 0), C=(24, 9), D=(50, 2), E=(110, 4)), PLAN
    )
    one, two = found["1"], found["2"]
    assert (one["rows_read_whole"], one["rows_drawn"], one["rows"]) == (66, 34, 100)
    assert one["pulls_for_certain"] == 50
    assert one["pulls_expected_from_the_draw"] == pytest.approx(34 * 15 / 184)
    assert (two["rows_read_whole"], two["rows_drawn"], two["pulls_for_certain"]) == (90, 10, 59)
    assert two["pulls_expected_from_the_draw"] == pytest.approx(10 * 6 / 160)
    for row in found.values():
        parts = ("pulls_for_certain", "pulls_expected_from_the_draw", "pulls_expected_unread")
        assert sum(row[p] for p in parts) == pytest.approx(65) and not row["over_the_maximum_by"]


def test_a_plan_over_the_maximum_cuts_nothing_and_a_small_month_reads_all():
    big = monthly.count_plans(groups_of(A=(60, 50), B=(6, 0), C=(80, 9), D=(5, 1), E=(9, 1)), PLAN)
    assert (big["2"]["rows"], big["2"]["rows_drawn"]) == (146, 0)
    assert big["2"]["over_the_maximum_by"] == 46 and big["2"]["pulls_expected_unread"] == 2
    small = monthly.count_plans(groups_of(A=(9, 5), B=(0, 0), C=(1, 1), D=(0, 0), E=(0, 0)), PLAN)
    assert (small["1"]["rows"], small["2"]["rows"]) == (10, 10)
    assert small["1"]["pulls_expected_unread"] == small["2"]["pulls_expected_unread"] == 0


def test_the_route_is_never_tested_on_the_edition(tmp_path):
    plan = copy.deepcopy(PLAN)
    monthly.rule_of(plan)["route_test"]["runs"] = plan["edition"]["runs"][:1]
    with pytest.raises(NetError, match="never on the edition"):
        monthly.route_test_tasks(tmp_path, plan)
