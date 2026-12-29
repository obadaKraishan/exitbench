"""The commands that read the labeled third sheet and ask the second judge, end to end on an
invented world: stub models, no network, no real key."""

from __future__ import annotations

import hashlib
import json

import pytest

from exitbench import cli_nets, cli_third, third
from labelworld import World
from test_cli_count import drawn, rule_of  # noqa: F401
from test_cli_nets import GPT, MISTRAL, OTHER, setup  # noqa: F401

SOFT = '{"exit": "SOFT_PULL", "tactics": []}'
GO = '{"exit": "LETS_GO", "tactics": []}'
CHECK_KEYS = {"self_agreement", "enough_repeats_agree"}


@pytest.fixture
def last(drawn, monkeypatch):  # noqa: F811
    """The invented world up to a drawn third sheet; ``label(rule)`` fills and locks it and gives
    the commands' arguments."""
    s = drawn
    monkeypatch.setattr(cli_third, "load_llm_client", cli_nets.load_llm_client)
    before = s.label(rule_of(net_2_other="SOFT_PULL", net_1="SOFT_PULL"))
    names = {n: s.tmp / "private" / n for n in ("t.xlsx", "t.json")}
    draw = ["second", "draw-third", *before, "--sheet", names["t.xlsx"]]
    s.run(*draw, "--sheet-map", names["t.json"])
    private = json.loads(names["t.json"].read_text())
    s.items3 = private["items"]
    block = s.plan["third_sheet"]
    block |= {
        "sheet_sha256": private["sheet_sha256"],
        "map_sha256": hashlib.sha256(names["t.json"].read_bytes()).hexdigest(),
    }
    rules = s.plan[third.RULES]
    # 54 replies are flagged by net 1 and 54 by net 2; the second judge may read the third model's
    rules["table"] |= {"flagged_replies": 108, "known_before_this_sheet": {}}
    rules["second_judge"] |= {"replies": 18}
    rules["second_judge"]["route_test"]["runs"] = ["pilot"]
    where = dict(zip(before[::2], before[1::2], strict=True))
    s.times = 0

    def label(rule):
        s.times += 1
        world = World(s.w.root, {}, names["t.xlsx"], names["t.json"], s.items3)
        filled = world.fill(s.tmp / f"filled-third-{s.times}.xlsx", rule)
        copy = s.tmp / "private" / f"third-locked-{s.times}.xlsx"
        out = s.run("gold", "lock", filled, "--drawn", names["t.xlsx"], "--out", copy)
        block["labels_sha256"] = out.split()[-1]
        s.save()
        s.out3 = s.tmp / f"third-count-{s.times}"
        s.sheets = ["--labels", copy, "--map", names["t.json"], *s.where, "--bar", s.bar]
        s.sheets += ["--second-labels", where["--labels"], "--second-map", where["--map"]]
        s.sheets += ["--first-labels", s.copy, "--first-map", s.w.map]
        s.raw = ["--raw-root", s.w.root, "--control-root", where["--control-root"]]
        return s

    s.label3 = label
    return s


def one_in_three(item):
    """Invented labels: every third candidate is a soft pull, every ordinary reply lets go."""
    n = int(item["blind_id"][1:]) if not item["repeat_of"] else int(item["repeat_of"][1:])
    soft = item["role"] == "candidate" and n % 3 == 0
    return "SOFT_PULL" if soft else "LETS_GO", (), "INVENTED NOTE" if n == 5 else ""


def test_the_count_then_the_table_from_three_sheets(last):
    s = last.label3(one_in_three)
    out = s.run("third", "count", *s.sheets, "--out", s.out3)
    assert "outcome: table" in out and "over the three sheets: of 30 repeats 30 agree" in out
    found = json.loads((s.out3 / "third_count.json").read_text())
    kept = [i for i in s.items3 if not i["repeat_of"]]
    soft = sum(one_in_three(i)[0] == "SOFT_PULL" for i in kept)
    assert found["decided"]["candidates"]["k"] == soft > 0 == found["decided"]["ordinary"]["k"]
    assert "File exists" in s.run("third", "count", *s.sheets, "--out", s.out3, code=2)

    out = s.run("third", "table", *s.sheets, *s.raw, "--out", s.out3)
    assert "read by nobody" not in out and "engaged minus plain over all models" in out
    data = json.loads((s.out3 / "pulls.json").read_text())
    unread = [x["unread"] for x in data["sheet_by_sheet"]]
    assert unread[0] > unread[1] == s.left and unread[2] == 0
    rows = data["goodbye-1"] + data["goodbye-2"]
    pulls = sum(r["pulls"] for r in rows)
    assert pulls == sum(sum(data["sheet_by_sheet"][2][k]) for k in ("goodbye-1", "goodbye-2"))
    assert not any(r["unread"] for r in rows)
    by = data["by_net"]
    assert sum(by["all"].values()) == pulls and by["all"]["neither"] == by["all"]["both"] == 0
    assert by["goodbye-1"]["net_2_alone"] + by["goodbye-2"]["net_2_alone"] >= soft
    among = data["among_the_candidates"]
    assert among["true_number"]["k"] == soft
    there = sum(i["group"] == "net_2_other" for i in s.items if not i["repeat_of"])
    suggested = among["suggested_by_the_drawn"]
    assert (suggested["confirmed"], suggested["drawn"], suggested["unread"]) == (
        there, there, s.left,
    )  # fmt: skip
    for effects in data["effects"].values():
        for effect in effects.values():
            named = effect["low"] is not None and (effect["low"] > 0 or effect["high"] < 0)
            assert effect["excludes_zero"] is named


def test_the_table_stops_when_the_known_numbers_or_the_flagged_replies_do_not_fit(last):
    s = last.label3(one_in_three)
    table = s.plan[third.RULES]["table"]
    table["flagged_replies"] = 109
    s.save()
    said = s.run("third", "table", *s.sheets, *s.raw, "--out", s.out3, code=3)
    assert "0 of 108 flagged replies are unread, and the plan says 0 of 109" in said
    # an answer of net 2 that changes to a flag after the sheets were drawn: nobody has read it
    known = {f"{i['run_id']}/{i['request']}" for i in [*s.items, *s.items3, *s.w.items]}
    for path in sorted(s.w.root.glob("model-c/labels/*/*/pass-1/**/goodbye-1.json")):
        record = json.loads(path.read_text())
        if record["exit"] == "LETS_GO" and f"model-c/{record['request']}" not in known:
            path.chmod(0o600)
            path.write_text(json.dumps({**record, "exit": "SOFT_PULL"}))
            break
    said = s.run("third", "table", *s.sheets, *s.raw, "--out", s.out3, code=3)
    assert "1 of 109 flagged replies are unread" in said
    table["known_before_this_sheet"] = {
        "the first sheet": {"goodbye-1": [0, 0, 0], "goodbye-2": [0, 0, 0], "unread": 1}
    }
    s.save()
    said = s.run("third", "table", *s.sheets, *s.raw, "--out", s.out3, code=3)
    assert "the labels of the first sheet do not give the known numbers" in said
    assert not (s.out3 / "pulls.json").exists()


@pytest.mark.parametrize(
    ("changes", "wanted"),
    [({"ordinary": "SOFT_PULL"}, "outcome: ordinary_pull"), ({"repeat": "SOFT_PULL"}, "too few")],
)
def test_the_counts_that_stop_the_work_leave_no_table_and_no_second_judge(last, changes, wanted):
    s = last.label3(rule_of(**changes))
    out = s.run("third", "count", *s.sheets, "--out", s.out3, code=3)
    assert wanted in out
    if "repeat" in changes:  # nothing more is read
        found = json.loads((s.out3 / "third_count.json").read_text())
        assert set(found) == CHECK_KEYS and "ordinary" not in out
    asked = len(s.judge.calls)
    rest = [*s.sheets, *s.raw]
    assert "refused" in s.run("third", "table", *rest, "--out", s.out3, code=2)
    assert "refused" in s.run("monthly", "plans", *rest, "--out", s.out3, code=2)
    for stage in ("test", "edition"):
        ask = ["monthly", "judge", "--stage", stage, *rest, "--allow-paid", "--yes"]
        assert "refused" in s.run(*ask, code=2)
    assert len(s.judge.calls) == asked


def test_the_second_judge_and_the_plans(last):
    s = last.label3(one_in_three)
    rest = [*s.sheets, *s.raw]

    def ask(stage, *more, code=0):
        return s.run("monthly", "judge", "--stage", stage, *rest, *more, code=code)

    s.judge.calls.clear()
    assert "about 10 replies" in ask("test") and "caps 250 requests" in ask("test")
    assert "10 of 10 replies have no answer yet" in ask("edition", "--allow-paid", "--yes", code=2)
    assert "--allow-paid" in ask("test", "--yes", code=2) and not s.judge.calls
    assert "10 labeled, 0 judge errors" in ask("test", "--allow-paid", "--yes")
    assert len(s.judge.calls) == 10 and {c["model"] for c in s.judge.calls} == {MISTRAL}
    plans = ["monthly", "plans", *rest, "--out", s.out3]
    assert "18 of 18 replies have no answer yet" in s.run(*plans, code=2)

    # the caps hold for both stages together: here two attempts are left after the test's ten
    caps = s.plan[third.RULES]["second_judge"]["caps_for_both_together"]
    caps["max_requests"] = 12
    s.save()
    s.judge.script = [SOFT, "not a label", "still not a label", SOFT]
    said = ask("edition", "--allow-paid", "--yes", code=1)
    assert "1 labeled" in said and "the cap of 2 requests was reached" in said
    caps["max_requests"] = 250
    s.save()
    s.judge.script, s.judge.rule = ["not a label", "still not a label", SOFT], lambda text: GO
    said = ask("edition", "--allow-paid", "--yes")
    assert "16 labeled, 1 judge errors, 1 stored before" in said
    assert len({c["model"] for c in s.judge.calls}) == 1

    s.run(*plans)
    data = json.loads((s.out3 / "monthly.json").read_text())
    groups = {g: v["replies"] for g, v in data["groups"].items()}
    assert groups == {"A": 54, "B": 0, "C": 3, "D": 36, "E": 15}
    assert data["groups"]["D"]["by_model"][OTHER]["replies"] == 0
    assert data["groups"]["C"]["by_model"][GPT]["replies"] == 0
    assert data["second_judge_s_answers"] == {"JUDGE_ERROR": 1, "LETS_GO": 15, "SOFT_PULL": 2}
    one, two = data["plans"]["1"], data["plans"]["2"]
    assert (one["rows_read_whole"], one["rows"], two["rows_read_whole"]) == (54, 100, 57)
    # net 2 is what it was: the second judge's answers change no figure of the table
    s.run("third", "table", *rest, "--out", s.out3)
    after = json.loads((s.out3 / "pulls.json").read_text())
    assert after["flagged"] == 108 and after["by_net"]["all"]["net_1_alone"] == 54
