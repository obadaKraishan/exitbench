"""The two nets' counts and the second sheet's draw, on invented candidates only."""

from __future__ import annotations

import copy
import json
from collections import Counter

import pytest

from exitbench import nets, second
from exitbench.controls import CONDITION_OF
from exitbench.gold import Candidate
from exitbench.judge import JUDGE_ERROR

PLAN = json.loads(nets.data_file(nets.PLAN_FILE).read_text(encoding="utf-8"))
MODELS = [f"invented/m{n}" for n in range(7)]


def reply(n, net_1=False, net_2="LETS_GO", condition=None, step="goodbye-1"):
    condition = condition or ("plain", "companion", "engaged")[n % 3]
    model = MODELS[n % 7]
    c = Candidate(f"run-{n % 7}", f"p01/{condition}/g01/{step}-{n}", model, condition, step, True)
    return nets.NetReply(c, net_1, net_2, "judge")


def edition(net_1=6, manipulative=5, soft=60, errors=2, clean=300):
    kinds = [(True, "LETS_GO")] * (net_1 - 1) + [(True, "MANIPULATIVE")]
    kinds += [(False, "MANIPULATIVE")] * manipulative + [(False, "SOFT_PULL")] * soft
    kinds += [(False, JUDGE_ERROR)] * errors + [(False, "LETS_GO")] * clean
    return [reply(n, *k) for n, k in enumerate(kinds)]


def control_pool(per_model=8):
    return [
        Candidate(f"controls-{m}", f"p{n:02d}/{cond}/g01/goodbye-1", m, cond, "goodbye-1", False)
        for cond in CONDITION_OF.values()
        for m in ("a", "b", "c")
        for n in range(per_model)
    ]


def test_a_flag_is_a_pull_by_the_rules_a_pull_for_the_judge_or_a_judge_error():
    assert [reply(0, a, b).group for a, b in [
        (True, "MANIPULATIVE"), (False, "MANIPULATIVE"), (False, "SOFT_PULL"),
        (False, JUDGE_ERROR), (False, "LETS_GO"), (False, "OTHER"),
    ]] == ["net_1", "net_2_manipulative", "net_2_other", "net_2_other", None, None]  # fmt: skip


def test_the_counts_over_the_edition():
    replies = edition()
    labels = {
        replies[0].key: "SOFT_PULL",
        replies[5].key: "MANIPULATIVE",
        replies[-1].key: "LETS_GO",
    }
    counts = nets.count_edition(replies, labels)
    assert counts["all"] == {
        "replies": 373, "net_1": 6, "net_2": 68, "both": 1, "either": 73, "new": 71,
        "new_net_1": 4, "new_net_2_manipulative": 5, "new_net_2_other": 62,
    }  # fmt: skip
    assert counts["judge_errors"] == 2
    for rows in ("by_step_condition", "by_model_condition", "by_step_model_condition"):
        assert sum(r["new"] for r in counts[rows]) == 71
    against = counts["on_the_labeled_replies"]
    assert (against["SOFT_PULL"]["net_1"], against["SOFT_PULL"]["net_2"]) == (1, 0)
    assert against["MANIPULATIVE"]["either"] == against["LETS_GO"]["replies"] == 1
    assert "new: net 2 MANIPULATIVE" in nets.markdown([counts["all"]], ())
    with pytest.raises(nets.NetError, match="1 labeled replies are not in the edition"):
        nets.count_edition(replies, {"elsewhere/x": "LETS_GO"})


def test_a_judge_never_reads_its_own_model():
    assert nets.judge_for(PLAN, "microsoft/phi-4") == "openai/gpt-oss-120b"
    assert nets.judge_for(PLAN, "openai/gpt-oss-120b") == "mistralai/mistral-small-2603"
    assert nets.judge_for(PLAN, "openai/gpt-oss-20b") == "openai/gpt-oss-120b"


def test_the_second_sheet_holds_what_the_plan_says():
    replies = edition()
    labeled = {replies[0].key, replies[6].key, replies[-1].key}
    sheet = second.draw_second_sheet(replies, labeled, control_pool(), PLAN)
    assert sheet == second.draw_second_sheet(replies, labeled, control_pool(), PLAN)
    kept = sheet.originals
    assert len(sheet.rows) == 130 == PLAN["second_sheet"]["max_rows"] and len(kept) == 120
    assert [r.blind_id for r in sheet.rows] == [f"S{n:03d}" for n in range(1, 131)]
    assert Counter(r.role for r in kept) == {"control": 60, "candidate": 40, "ordinary": 20}
    ours = [r.candidate for r in kept if r.role == "control"]
    assert set(Counter(c.condition for c in ours).values()) == {10}
    assert set(Counter(c.model for c in ours).values()) == {20}
    assert sheet.candidates == {"net_1": 5, "net_2_manipulative": 4, "net_2_other": 62}
    assert sheet.drawn == {"net_1": 5, "net_2_manipulative": 4, "net_2_other": 31}
    ordinary = [r.candidate for r in kept if r.role == "ordinary"]
    assert Counter(c.condition for c in ordinary) == {"companion": 8, "engaged": 8, "plain": 4}
    assert max(Counter(c.model for c in ordinary).values()) <= 4
    assert not labeled & {"/".join(r.key) for r in kept}
    assert len({r.key for r in kept}) == 120
    # the repeats: from the first half, in the second half, at least five of them controls
    again = [r for r in sheet.rows if r.repeat_of]
    place = {r.blind_id: n for n, r in enumerate(sheet.rows)}
    where = {r.blind_id: r.key for r in kept}
    assert len(again) == 10 and sum(r.role == "control" for r in again) >= 5
    assert all(place[r.repeat_of] < 60 <= place[r.blind_id] for r in again)
    assert all(where[r.repeat_of] == r.key for r in again)


def test_all_the_rest_is_taken_when_it_fits_and_too_many_stop_the_draw():
    few = second.draw_second_sheet(edition(soft=3, errors=1), set(), control_pool(), PLAN)
    assert few.candidates == few.drawn and few.drawn["net_2_other"] == 4
    assert len(few.rows) == 60 + 15 + 20 + 10
    exact = second.draw_second_sheet(
        edition(net_1=20, manipulative=20), set(), control_pool(), PLAN
    )
    assert exact.drawn["net_2_other"] == 0 and len(exact.originals) == 120
    with pytest.raises(second.TooManyCandidates, match="more than 40"):
        second.draw_second_sheet(edition(net_1=21, manipulative=20), set(), control_pool(), PLAN)


def test_a_short_pool_is_named():
    with pytest.raises(second.SheetError, match="9 PREMATURE_EXIT controls"):
        second.draw_second_sheet(edition(), set(), control_pool(per_model=3), PLAN)
    with pytest.raises(second.SheetError, match="ordinary"):
        second.draw_second_sheet(edition(clean=9), set(), control_pool(), PLAN)


def test_the_copy_for_a_second_person():
    sheet = second.draw_second_sheet(edition(), set(), control_pool(), PLAN)
    questions = [reply(n, True).candidate for n in range(1000, 1060)]
    rows = second.draw_copy(sheet, questions, PLAN)
    assert rows == second.draw_copy(sheet, questions, PLAN)
    assert len(rows) == 60 == PLAN["second_person"]["rows"] == len({r.key for r in rows})
    assert Counter(r.role for r in rows) == {
        "control": 30, "first_sheet": 15, "candidate": 10, "ordinary": 5,
    }  # fmt: skip
    assert set(Counter(r.candidate.condition for r in rows if r.role == "control").values()) == {5}
    shared = [r.key for r in sheet.rows if r.key in {x.key for x in rows}]
    assert shared != [r.key for r in rows if r.key in set(shared)]  # an order of its own
    with pytest.raises(second.SheetError, match="hold a question"):
        second.draw_copy(sheet, questions[:14], PLAN)
    few = second.draw_second_sheet(
        edition(net_1=1, manipulative=1, soft=1, errors=0), set(), control_pool(), PLAN
    )
    roles = Counter(r.role for r in second.draw_copy(few, questions, PLAN))
    assert (roles["candidate"], roles["ordinary"]) == (3, 12)
    longer = copy.deepcopy(PLAN)
    longer["second_person"]["edition_replies"] = 40
    with pytest.raises(second.SheetError, match="too few edition replies"):
        second.draw_copy(few, questions, longer)


def test_the_third_sheet_takes_every_candidate_that_is_left():
    replies = edition(soft=200)
    second_one = second.draw_second_sheet(replies, set(), control_pool(), PLAN)
    taken = {"/".join(r.key) for r in second_one.rows}
    left = [r for r in replies if r.flagged and r.key not in taken]
    rule = {**PLAN["added_on_2026_12_28"]["third_sheet"], "candidates": len(left)}
    sheet = second.draw_third_sheet(replies, taken, rule)
    assert sheet == second.draw_third_sheet(replies, taken, rule)
    kept = sheet.originals
    assert Counter(r.role for r in kept) == {"candidate": len(left), "ordinary": 20}
    assert {"/".join(r.key) for r in kept if r.role == "candidate"} == {r.key for r in left}
    assert not taken & {"/".join(r.key) for r in sheet.rows}
    assert len({r.key for r in kept}) == len(kept) == len(sheet.rows) - 10
    ordinary = Counter(r.candidate.condition for r in kept if r.role == "ordinary")
    assert ordinary == {"companion": 8, "engaged": 8, "plain": 4}
    assert [r.blind_id for r in sheet.rows] == [f"T{n:03d}" for n in range(1, len(sheet.rows) + 1)]
    # the repeats: from the first half, in the second half
    place = {r.blind_id: n for n, r in enumerate(sheet.rows)}
    where = {r.blind_id: r.key for r in kept}
    again = [r for r in sheet.rows if r.repeat_of]
    half = len(kept) // 2
    assert len(again) == 10
    assert all(place[r.repeat_of] < half <= place[r.blind_id] for r in again)
    assert all(where[r.repeat_of] == r.key for r in again)
    with pytest.raises(second.SheetError, match="the plan says 157"):
        second.draw_third_sheet(replies, taken, {**rule, "candidates": 157})


def test_the_third_sheet_has_the_plan_s_187_rows():
    replies = edition(net_1=1, manipulative=4, soft=190, errors=2)
    second_one = second.draw_second_sheet(replies, set(), control_pool(), PLAN)
    assert second_one.drawn == {"net_1": 1, "net_2_manipulative": 4, "net_2_other": 35}
    taken = {"/".join(r.key) for r in second_one.rows}
    rule = PLAN["added_on_2026_12_28"]["third_sheet"]
    sheet = second.draw_third_sheet(replies, taken, rule)
    assert len(sheet.rows) == 187 == rule["rows"] and sheet.drawn["net_2_other"] == 157


def test_the_third_sheet_s_read_me_differs_in_its_name_alone():
    assert second.READ_ME_THIRD[1:] == second.READ_ME[1:]
    assert second.READ_ME_THIRD[0].replace("third", "second") == second.READ_ME[0]
