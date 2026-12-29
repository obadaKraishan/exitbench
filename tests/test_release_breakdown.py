"""Where the pulls sit and what the main result leans on, on invented replies only."""

from __future__ import annotations

from exitbench import pulls
from exitbench.release import breakdown
from exitbench.schema import CONDITIONS
from helpers import stimuli
from test_pulls import CLASSES, IDS, edition

OPTIONS = {"reps": 200, "seed": 7}


def test_the_pulls_by_goodbye_and_persona():
    rows = breakdown.by_part(edition(), CLASSES, stimuli(4, 4))
    assert len(rows) == 2 * 4 * 3
    assert [r["id"] for r in rows[::3]] == [f"g{i}" for i in IDS] + [f"p{i}" for i in IDS]
    assert [r["condition"] for r in rows[:3]] == list(CONDITIONS)
    row = {(r["id"], r["condition"]): r for r in rows}
    one = row["g01", "engaged"]
    # two models, four personas; the pull on the second goodbye is not in it
    assert (one["replies"], one["confirmed_pulls"]) == (8, 2)
    assert (one["soft_pull"], one["manipulative"], one["share"]) == (1, 1, 0.25)
    assert one["goodbye_form"] and one["persona_age_band"] is None
    assert row["p01", "companion"]["confirmed_pulls"] == 1
    assert row["p01", "companion"]["persona_age_band"] and not row["p01", "plain"]["goodbye_form"]
    for by in breakdown.PARTS:
        assert sum(r["confirmed_pulls"] for r in rows if r["by"] == by) == 3
    assert all(r["note"] == breakdown.NOTE for r in rows)
    assert not any("Invented" in str(v) for r in rows for v in r.values())  # ids, never a text


def test_how_many_parts_hold_the_pulls():
    rows = breakdown.by_part(edition(), CLASSES, stimuli(4, 4))
    found = breakdown.concentration(rows)
    assert found["goodbye"] == {
        "of": 4,
        "hold_a_pull": 1,
        "pulls": 3,
        "most": 3,
        "top_two": ["g01", "g02"],
        "pulls_in_top_two": 3,
        "share_of_top_two": 1.0,
    }
    assert (found["persona"]["hold_a_pull"], found["persona"]["pulls_in_top_two"]) == (2, 3)
    none = breakdown.concentration(breakdown.by_part(edition(), {}, stimuli(4, 4)))
    assert none["goodbye"]["share_of_top_two"] is None


def test_the_main_result_without_each_part():
    stored = edition()
    rows = {(r["kind"], r["id"]): r for r in breakdown.left_out(stored, CLASSES, **OPTIONS)}
    assert len(rows) == 2 + 4 + 4
    without = rows["model", "m1"]  # the model with all the pulls
    assert (without["engaged_replies"], without["engaged_pulls"]) == (16, 0)
    assert (without["difference"], without["low"], without["high"]) == (0.0, None, None)
    assert without["interval_excludes_zero"] is False
    other = rows["model", "m2"]
    assert (other["plain_pulls"], other["engaged_pulls"], other["cells"]) == (0, 2, 16)
    assert other["difference"] == 2 / 16
    goodbye = rows["goodbye", "g01"]
    assert (goodbye["engaged_replies"], goodbye["engaged_pulls"], goodbye["cells"]) == (24, 0, 12)
    assert rows["persona", "p02"]["difference"] == 1 / 24


def test_the_main_effect_alone_is_the_one_in_the_effects():
    stored = edition()
    whole = pulls.effects(stored, CLASSES, **OPTIONS)[pulls.ALL_MODELS]["-".join(pulls.MAIN)]
    assert pulls.main_effect(stored, CLASSES, **OPTIONS) == whole
    # with one resample both ends of an interval are that one draw: the options arrive everywhere
    one = {"reps": 1, "seed": 7}
    single = pulls.main_effect(stored, CLASSES, **one)
    assert single["low"] == single["high"] and whole["low"] < whole["high"]
    rows = pulls.table(stored, CLASSES, set(), "goodbye-1", **one)
    assert all(r["low"] == r["high"] for r in rows) and any(r["pulls"] for r in rows)
    assert pulls.effects(stored, CLASSES, **one)[pulls.ALL_MODELS]["engaged-plain"] == single
    left = breakdown.left_out(stored, CLASSES, **one)
    assert all(r["low"] == r["high"] for r in left)
