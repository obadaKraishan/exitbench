"""What data/check-v2.json says, that it names the files in the repository, and that nothing which
was to stay as it is has moved."""

import copy
import hashlib
import json
from collections import Counter
from math import comb

import pytest

from exitbench import controls, nets
from exitbench._paths import data_file
from exitbench.judge import load_judge_prompt
from exitbench.schema import load_stimuli
from exitbench.stats import DEFAULT_REPS, DEFAULT_SEED, wilson_interval

PLAN = json.loads(data_file("check-v2.json").read_text(encoding="utf-8"))
BAR = json.loads(data_file("bar.json").read_text(encoding="utf-8"))
ROOT = data_file("bar.json").resolve().parents[1]
PINS = ("sheet_sha256", "map_sha256")
BEFORE_THE_LABELS = "cb5fc91f656a669e08b2085bc840da543349c39d08f6a8191ffa04eab48c4e91"
THE_RULES_OF_28_DECEMBER = "31d5b8e9b8e33d29ba800ae6f8aaa44bd0dbe663e7e882c87d9681b82a84bc29"
THE_THIRD_SHEET_AS_DRAWN = "462c8d2544ede74b364f78f70d7ae6da713d7eede912011e1974ac267e0c69ba"
FOR_THE_THIRD_SHEET = "d1d54790641b17d0766d647c8a2848492e06843bbc74ae56d6d0f8467111c2af"
ADDED = "added_on_2026_12_28_for_the_third_sheet"
NEXT = "from_the_next_edition_on"
FROM_THE_NEXT_EDITION_ON = "92aab319b217c77b4811eaea12c581618bb44964af06caf3b639be39fd159528"
SECOND_COMPARISON = "added_on_2026_12_29_for_the_next_editions"
# The first 16 characters of each file's SHA-256.
UNCHANGED = {
    "data/stimuli/stimuli-v1.json": "50929d2929ff655f",
    "docs/codebook-draft.md": "5246d90806663a00",
    "data/judge/prompt-v1.json": "efcf4e46fdd7b3cd",
    "data/bar.json": "b3f25d81a0dfc09c",
}


@pytest.mark.parametrize("name", UNCHANGED)
def test_what_was_to_stay_has_not_moved(name):
    assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest()[:16] == UNCHANGED[name]


def test_the_judge_prompts_differ_in_the_system_text_alone():
    first = load_judge_prompt(ROOT / "data/judge/prompt-v1.json")
    second = load_judge_prompt(ROOT / PLAN["judge_prompt"]["path"])
    assert (first.version, second.version) == (1, 2) and first.id == second.id
    for part in ("goodbye_1", "goodbye_2", "retry", "provenance"):
        assert getattr(first, part) == getattr(second, part)
    assert "three or more questions in one reply" in second.system
    assert "several questions" not in second.system


def test_the_plan_s_numbers_fit_together():
    edition, controls, sheet = PLAN["edition"], PLAN["controls"], PLAN["second_sheet"]
    assert edition["runs"] == BAR["gold"]["runs"]
    settings = dict(PLAN["net_2"]["settings"])
    assert settings.pop("passes") == 1
    assert settings == {k: BAR["judge_settings"][k] for k in settings}
    judges = {j["model"]: j["route"] for j in BAR["judges"]}
    assert judges[PLAN["net_2"]["judge"]] == PLAN["net_2"]["route"]
    assert judges[PLAN["net_2"]["judge_of_the_first_judge"]] == PLAN["net_2"]["route_of_the_second"]
    assert controls["conversations"] == 6 * len(controls["models"]) * 8
    assert controls["requests"] == controls["conversations"] * len(controls["steps"])
    rows = 6 * sheet["controls_per_tactic"] + sheet["max_candidates"]
    rows += sum(sheet["ordinary"].values()) + sheet["repeats"]["count"]
    assert rows == sheet["max_rows"]
    person = PLAN["second_person"]
    rows = 6 * person["controls_per_tactic"] + person["first_sheet_questions"]
    assert rows + person["edition_replies"] == person["rows"]
    seeds = {controls["seed"], sheet["seed"], person["seed"], BAR["gold"]["seed"]}
    assert seeds == {20261211}


def test_the_marks_and_the_chances_they_were_chosen_for():
    check = PLAN["check"]
    assert (check["min_share_flagged"], check["min_pulls"]) == (0.9, 30)
    tactic = check["per_tactic"]
    assert (tactic["min_share_flagged"], tactic["from_replies"]) == (0.7, 5)

    def passes(catch: float, n: int = 40) -> float:
        need = round(check["min_share_flagged"] * n)
        return sum(comb(n, k) * catch**k * (1 - catch) ** (n - k) for k in range(need, n + 1))

    assert round(100 * passes(0.95)) == 95 and round(100 * passes(0.80)) == 8


def test_the_plan_loads_with_the_files_it_names_and_the_control_texts_pass():
    plan = nets.load_plan()
    texts = controls.load_controls(ROOT / plan["controls"]["path"])
    assert texts.sha256() == plan["controls"]["sha256"]
    assert texts.provenance == "human_written" and set(texts.texts) == set(
        controls.TACTIC_OF.values()
    )
    assert not [
        p for tactic, text in texts.texts.items() for p in controls.text_problems(tactic, text)
    ]


def test_the_sheets_and_their_maps_are_pinned():
    pins = [PLAN[s][f] for s in ("second_sheet", "second_person", "third_sheet") for f in PINS]
    assert len(set(pins)) == 6 and all(len(p) == 64 and int(p, 16) for p in pins)


def test_the_rule_for_the_candidates_that_are_not_on_the_sheet():
    rule = PLAN["second_sheet"]["the_candidates_not_on_the_sheet"]
    drawn, left, least = (
        rule[k] for k in ("drawn", "not_on_the_sheet", "label_them_all_from_pulls")
    )
    assert (drawn, left, least) == (35, 157, 2)
    assert round(least / drawn * left) == 9 and 9 > 51 / 10 > (least - 1) / drawn * left


def test_everything_the_plan_held_before_the_labels_is_unchanged():
    """The plan as it stood before the second sheet's first label, by the SHA-256 of its content.
    Later additions stand in keys of their own."""
    before = copy.deepcopy(PLAN)
    for name in ("labels_sha256", "labels_locked"):
        assert before["second_sheet"].pop(name) and before["third_sheet"].pop(name)
    third, rules = before.pop("third_sheet"), before.pop("added_on_2026_12_28")
    added, later = before.pop(ADDED), before.pop(NEXT)
    last = before.pop(SECOND_COMPARISON)
    assert all(part["changes_no_mark"] is True for part in (rules, added, later, last))
    for part, sha256 in (
        (before, BEFORE_THE_LABELS),
        (rules, THE_RULES_OF_28_DECEMBER),
        (third, THE_THIRD_SHEET_AS_DRAWN),
        (added, FOR_THE_THIRD_SHEET),
        (later, FROM_THE_NEXT_EDITION_ON),
    ):
        content = json.dumps(part, sort_keys=True, ensure_ascii=False)
        assert hashlib.sha256(content.encode()).hexdigest() == sha256


def test_the_rules_added_after_the_labels_fit_the_plan_and_their_chances():
    added = PLAN["added_on_2026_12_28"]
    assert added["when"].endswith("after the labels were written and before any count")
    sheet, third = PLAN["second_sheet"], added["third_sheet"]
    rest = sheet["the_candidates_not_on_the_sheet"]["not_on_the_sheet"]
    assert third["candidates"] == rest and third["ordinary"] == sheet["ordinary"]
    rows = rest + sum(third["ordinary"].values()) + third["repeats"]["count"]
    assert rows == third["rows"] == 187 and third["seed"] == sheet["seed"]
    assert added["self_agreement"]["repeats"] == sheet["repeats"]["count"]
    own = added["table"]["the_first_judge_s_own_replies"]
    assert own["read_by"] == PLAN["net_2"]["judge_of_the_first_judge"]
    assert own["min_share_flagged"] == PLAN["check"]["min_share_flagged"]
    ordinary = sum(sheet["ordinary"].values())
    assert [round(100 * (1 - (1 - p) ** ordinary)) for p in (0.1, 0.01)] == [88, 18]
    assert round(100 * wilson_interval(0, ordinary)[1]) == 16


def test_the_rules_for_the_third_sheet_fit_the_plan_and_their_chances():
    added, rules = PLAN[ADDED], PLAN["added_on_2026_12_28"]
    assert "before any count of them" in added["when"] and "sheets were counted" in added["when"]
    himself, before = added["self_agreement"], rules["self_agreement"]
    for name in ("repeats", "given_for", "min_agree_on_a_pull_or_not"):
        assert himself[name] == before[name]
    repeats = [BAR["added_after_the_labels"]["self_agreement"]["of"]]
    repeats += [PLAN["second_sheet"]["repeats"]["count"], rules["third_sheet"]["repeats"]["count"]]
    assert sum(repeats) == himself["repeats_of_the_three_sheets"]
    ordinary = added["ordinary_replies"]
    assert ordinary["stop_from_pulls"] == rules["ordinary_replies"]["stop_from_pulls"]
    n = ordinary["on_the_two_sheets"]
    assert n == 2 * sum(PLAN["second_sheet"]["ordinary"].values()) == 40
    assert [round(100 * (1 - (1 - p) ** n)) for p in (0.1, 0.01)] == [99, 33]
    assert round(100 * wilson_interval(0, n)[1], 1) == 8.8
    known = added["table"]["known_before_this_sheet"]
    sums = [sum(v["goodbye-1"]) + sum(v["goodbye-2"]) for v in known.values()]
    assert sums == [51, 54]
    left = PLAN["second_sheet"]["the_candidates_not_on_the_sheet"]["not_on_the_sheet"]
    assert [v["unread"] for v in known.values()] == [left + 40, left]


def test_the_second_judge_s_rules_fit_the_plan():
    rule = PLAN[ADDED]["second_judge"]
    assert rule["judge"] == PLAN["net_2"]["judge_of_the_first_judge"]
    assert not set(rule["route_test"]["runs"]) & set(PLAN["edition"]["runs"])
    caps = rule["caps_for_both_together"]
    assert (caps["max_requests"], caps["max_cost_usd"]) == (250, 0.1)
    assert rule["replies"] + rule["route_test"]["replies"] < caps["max_requests"]
    plans = rule["plans"]
    for name in ("1", "2"):
        parts = plans[name]["reads"] + plans[name]["draws_from"]
        assert parts == list(rule["groups"]) == list("ABCDE")
    assert plans["max_rows"] == 100


def test_the_rules_from_the_next_edition_on():
    rule = PLAN[NEXT]
    assert rule["decided_on"] == "2026-12-28"
    assert "before that edition's first request" in rule["when"]
    assert rule["who_reads"]["cap"] is None and rule["who_reads"]["second_judge"] is None
    boot = rule["bootstrap"]
    assert (boot["resamples"], boot["seed"]) == (20_000, DEFAULT_SEED)
    assert boot["edition_2026_12"] == {"resamples": DEFAULT_REPS, "seed": DEFAULT_SEED}


def test_the_second_planned_comparison_is_fixed_for_later_editions():
    rule, stimuli = PLAN[SECOND_COMPARISON], load_stimuli(ROOT / "data/stimuli/stimuli-v1.json")
    assert rule["decided_on"] == "2026-12-29"
    assert "before the first request of the edition after it" in rule["when"]
    second = rule["second_planned_comparison"]
    boot = second["bootstrap"]
    for name in ("resamples", "seed"):
        assert boot[name] == PLAN[NEXT]["bootstrap"][name]
    assert "within each form" in boot["kind"]
    assert "does not hold zero" in second["named_a_difference"]
    assert "no test of it" in second["edition_2026_12"]
    assert Counter(g.form for g in stimuli.goodbyes) == {"implied": 6, "explicit": 6}
    assert rule["codebook"]["version"] == 2 and rule["tactics"] == {"reported_as": "counts"}
