"""The third sheet's labels and what they decide, on invented labels only."""

from __future__ import annotations

import copy

import pytest

from exitbench import marks, third
from exitbench.goldlabels import LabelsError
from test_marks import PLAN, label


def sheet(pulls=3, ordinary=0, agree=10):
    """157 candidates, the first ``pulls`` of them a pull, 20 ordinary replies with ``ordinary``
    pulls, and 10 repeats of the first rows, of which ``agree`` get the same class again."""
    rows = [
        label(n, "SOFT_PULL" if n < pulls else "LETS_GO", role="candidate", group="net_2_other")
        for n in range(157)
    ]
    rows += [
        label(200 + n, "SOFT_PULL" if n < ordinary else "LETS_GO", role="ordinary")
        for n in range(20)
    ]
    again = []
    for n in range(10):
        first = rows[n].exit
        other = "LETS_GO" if first == "SOFT_PULL" else "SOFT_PULL"
        given = first if n < agree else other
        again.append(label(300 + n, given, role="candidate", repeat_of=rows[n].blind_id))
    return [*rows, *again]


def test_the_plan_s_own_sheet_is_counted_without_its_repeats():
    labels = sheet(pulls=5)
    counts = third.count_labels(labels)
    assert (counts["rows"], counts["replies"]) == (187, 177)
    by = {tuple(r["group"]): r for r in counts["by_role"]}
    assert by["candidate",]["SOFT_PULL"] == 5 and by["ordinary",]["LETS_GO"] == 20
    assert sum(r["replies"] for r in counts["candidates_by_model"]) == 157
    first, second = counts["halves"]
    assert (first["rows"], second["rows"]) == ([1, 93], [94, 187])
    assert first["replies"] + second["replies"] == 177
    assert (first["candidates_a_pull"], second["candidates_a_pull"]) == (5, 0)
    assert counts["notes"] == first["notes"] + second["notes"]


@pytest.mark.parametrize(
    ("ordinary", "wanted"), [(0, marks.TABLE), (1, marks.ORDINARY_PULL), (2, marks.ORDINARY_PULL)]
)
def test_one_pull_among_the_ordinary_replies_stops_the_table(ordinary, wanted):
    found = third.outcome(sheet(ordinary=ordinary), PLAN)
    assert found["outcome"] == wanted and found["follows"] == third.FOLLOWS[wanted]
    assert (found["ordinary"]["k"], found["candidates"]["k"]) == (ordinary, 3)
    assert found["candidates"]["n"] == 157


def test_a_sheet_that_is_not_the_plan_s_is_refused():
    with pytest.raises(LabelsError, match="156 candidates and 20 ordinary replies"):
        third.outcome(sheet()[1:], PLAN)
    with pytest.raises(LabelsError, match="the plan says 157 and 20"):
        third.outcome([*sheet(), label(500)], PLAN)  # a control has no place on it


@pytest.mark.parametrize(("agree", "steady"), [(10, True), (8, True), (7, False)])
def test_eight_of_the_ten_repeats_have_to_agree(agree, steady):
    himself = marks.self_agreement(sheet(agree=agree))
    assert himself["agree_on_a_pull_or_not"] == agree
    assert third.steady(himself, PLAN) is steady
    over = third.over_the_sheets([himself, himself, himself])
    assert over["repeats"] == 30 and over["agree_on_a_pull_or_not"] == 3 * agree
    assert set(over) == set(third.AGREEMENTS)


def test_nothing_is_read_before_the_rules_and_the_lock(tmp_path):
    plan = copy.deepcopy(PLAN)
    rules = plan.pop(third.RULES)
    with pytest.raises(LabelsError, match="does not say yet how the third sheet"):
        third.read_third(tmp_path / "x", tmp_path / "y", plan)
    plan[third.RULES] = rules
    del plan["third_sheet"]["labels_sha256"]
    with pytest.raises(LabelsError, match="check and lock"):
        third.read_third(tmp_path / "x", tmp_path / "y", plan)
    (tmp_path / "x").write_text("another file")
    with pytest.raises(LabelsError, match="not the locked copy"):
        third.read_third(tmp_path / "x", tmp_path / "y", PLAN)
