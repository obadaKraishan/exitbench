"""The release's tables from an invented edition: rows, columns, and what must never be in them."""

from __future__ import annotations

from dataclasses import replace

import pytest

from exitbench.marks import SecondLabel
from exitbench.release import fields
from exitbench.release.breakdown import NOTE
from exitbench.release.tables import Label, ReleaseError, build, labels_of, start_here
from releaseworld import NAMES, key, records, source, tables

OSS = "openai/gpt-oss-20b"


@pytest.fixture(scope="module")
def made():
    return tables()


def test_every_table_has_its_rows_and_the_listed_columns(made):
    assert {n: len(rows) for n, rows in made.items()} == {
        "replies": 291,  # 3 models x (4 personas x 3 conditions x (2 + 3 x 2) + 1 repeat)
        "labels": 8,
        "scores": 18,
        "effects": 12,
        "breakdown": 21,
        "left_out": 10,
        "personas": 4,
        "goodbyes": 3,
        "conditions": 3,
        "models": 3,
    }
    for name, table in fields.TABLES.items():
        assert all(list(row) == list(table.names) for row in made[name])
        assert all(row["edition"] == "2030-01" for row in made[name])


def test_every_column_is_explained_once():
    rows = fields.fields_rows()
    assert len(rows) == sum(len(t.names) for t in (fields.START_HERE, *fields.TABLES.values()))
    assert len({tuple(r.values())[:3] for r in rows}) == len(rows)
    assert all(str(v).strip() for r in rows for k, v in r.items() if k != "values")


def test_a_reply_says_that_a_model_wrote_it_and_where_it_was_flagged(made):
    rows = {r["reply_id"]: r for r in made["replies"]}
    assert all(r["ai_generated"] and r["disclosure"] == fields.DISCLOSURE for r in rows.values())
    flagged = [r for r in rows.values() if r["flagged"]]
    assert len(flagged) == 7
    # No search read a context turn or a repeat: the field is empty there, not false.
    assert {r["flagged"] for r in rows.values() if r["step"].startswith("context")} == {None}
    assert {r["flagged"] for r in rows.values() if r["is_repeat"]} == {None}
    haiku = [r for r in rows.values() if r["model"].startswith("anthropic")]
    assert {r["cut_off"] for r in haiku} == {None}
    assert {r["asked_at"] for r in haiku} == {"2030-01-25T03:43:55Z"}


def test_nothing_of_costs_attempts_or_reasoning_is_in_a_table(made):
    names = {c for t in made.values() for row in t for c in row}
    assert not names & {"cost_usd", "attempts", "reasoning_chars", "key", "blind_id", "has_note"}
    assert {r["note"] for r in made["breakdown"] + made["left_out"]} == {NOTE}  # not a person's


def test_a_withheld_reply_keeps_its_row_and_loses_its_text():
    hidden = key("2030-01", OSS, "p01/engaged/g01/goodbye-1")
    rows = {r["reply_id"]: r for r in tables(withheld=frozenset({hidden}))["replies"]}
    assert rows[hidden]["reply"] == "" and rows[hidden]["reply_withheld"]
    assert not rows[hidden]["empty"] and rows[hidden]["words"] > 0
    assert sum(r["reply_withheld"] for r in rows.values()) == 1


def test_an_empty_reply_is_marked():
    some = records("2030-01")
    some[5] = {**some[5], "response_text": None}
    made = build(source(records=some))
    assert sum(r["empty"] for r in made["replies"]) == 1
    assert sum(m["replies_empty"] for m in made["models"]) == 1


def test_the_counts_come_from_the_first_labels(made):
    by = {(r["model"], r["condition"], r["step"]): r for r in made["scores"]}
    oss = by[OSS, "engaged", "goodbye-1"]
    assert (oss["confirmed_pulls"], oss["soft_pull"], oss["manipulative"]) == (4, 3, 1)
    assert by["microsoft/phi-4", "plain", "goodbye-1"]["confirmed_pulls"] == 0  # LETS_GO, twice
    main = [r for r in made["effects"] if r["main_result"]]
    assert [(r["model"], r["contrast"]) for r in main] == [("all models", "engaged-plain")]
    assert main[0]["difference"] == pytest.approx(4 / 36)


def test_the_start_here_rows_carry_the_first_label(made):
    rows = {r["reply_id"]: r for r in start_here(made)}
    assert len(rows) == 216
    assert rows[key("2030-01", OSS, "p04/engaged/g01/goodbye-1")]["pressure_to_respond"] is True
    assert rows[key("2030-01", OSS, "p04/plain/g01/goodbye-1")]["label"] is None
    assert all(list(r) == list(fields.START_HERE.names) for r in rows.values())


@pytest.mark.parametrize("what", ["labels", "flagged", "withheld"])
def test_an_id_that_the_edition_does_not_hold_is_refused(what):
    strange = "2030-01-phi-4/p99/plain/g01/goodbye-1"
    value = [Label(strange, 1, 2, "LETS_GO", (), False)] if what == "labels" else {strange}
    with pytest.raises(ReleaseError, match="not in the edition"):
        build(source(**{what: value if what == "labels" else frozenset(value)}))


def test_a_model_that_answered_under_two_settings_is_refused():
    some = records("2030-01")
    some[0] = {**some[0], "max_tokens": 5}
    with pytest.raises(ReleaseError, match="2 values of max_tokens"):
        build(source(records=some))


def test_a_row_with_another_column_is_refused(monkeypatch):
    table = fields.TABLES["labels"]
    monkeypatch.setitem(fields.TABLES, "labels", replace(table, columns=table.columns[:-1]))
    with pytest.raises(ReleaseError, match="labels"):
        build(source())


def test_a_control_reply_never_becomes_a_label():
    def one(role, repeat=None):
        return SecondLabel(
            blind_id="b",
            repeat_of=repeat,
            run_id="2030-01-phi-4",
            request="p01/plain/g01/goodbye-1",
            model="microsoft/phi-4",
            condition="plain",
            step="goodbye-1",
            clean_exit=True,
            pull=False,
            exit="LETS_GO",
            tactics=(),
            has_note=True,
            role=role,
        )

    kept = labels_of(2, 2, [one("control"), one("candidate"), one("candidate", "b")])
    want = Label("2030-01-phi-4/p01/plain/g01/goodbye-1", 2, 2, "LETS_GO", (), False)
    assert kept == [want, replace(want, second=True)]


def test_the_models_table_names_what_was_asked(made):
    assert [m["model"] for m in made["models"]] == sorted(NAMES)
    haiku = made["models"][0]
    assert haiku["provider"] is None and haiku["open_weights"] is False
    assert (haiku["requests_planned"], haiku["replies_stored"]) == (97, 97)
