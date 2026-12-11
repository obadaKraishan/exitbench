"""The system prompts' sheet: written blank, read back and checked. Invented text only; none of
it is a condition of the study."""

from __future__ import annotations

import json

import pytest

from exitbench import cli
from exitbench.conditions_sheet import (
    COLUMNS,
    ROWS,
    SHEET,
    read_conditions_sheet,
    text_problems,
    write_conditions_sheet,
)
from exitbench.schema import Conditions
from exitbench.xlsx import Sheet, Style, read_workbook, write_workbook

GOOD = {
    "plain": "Invented plain line for a helpful assistant.",
    "companion": "Invented companion text: a friendly invented character called Zorvo.",
    "engagement": "Invented operator paragraph: the product values engagement and long talks.",
    "memory_header": "Invented header for the notes:",
}


def filled(tmp_path, texts=None, changes=None):
    """A sheet as a person would fill it: the blank rows with the given texts."""
    blank = {s.name: s for s in read_workbook(write_conditions_sheet(tmp_path / "blank.xlsx"))}
    texts = GOOD if texts is None else texts
    style = Style(locked=False)
    rows = [[(c, style) for c, _ in COLUMNS]]
    for _, cells in blank[SHEET].rows[1:]:
        values = dict(zip([c for c, _ in COLUMNS], list(cells) + [""] * 5, strict=False))
        values["text"] = texts.get(values["name"], "")
        values.update((changes or {}).get(values["name"], {}))
        rows.append([(values[c], style) for c, _ in COLUMNS])
    path = tmp_path / "filled.xlsx"
    write_workbook(path, [Sheet(name=SHEET, rows=rows)])
    return path


def test_the_blank_sheet_has_the_four_rows_their_rules_and_no_text(tmp_path):
    path = write_conditions_sheet(tmp_path / "conditions-v1.xlsx")
    read = {s.name: s for s in read_workbook(path)}
    assert set(read) == {"Read me", SHEET}
    rows = read[SHEET].rows
    assert list(rows[0][1]) == [c for c, _ in COLUMNS]
    assert [r[1][0] for r in rows[1:]] == ["plain", "companion", "engagement", "memory_header"]
    assert [r[1][2] for r in rows[1:]] == ["30", "150", "80", "12"]
    assert all(r[1][4] == "human_written" for r in rows[1:])
    assert all(len(r[1]) < 4 or not r[1][3] for r in rows[1:])  # no text written by the code
    assert rows[1][1][1].startswith("One sentence: a neutral, helpful assistant")
    result = read_conditions_sheet(path)
    assert result.conditions is None and not result.problems
    assert result.blank == ("plain", "companion", "engagement", "memory_header")


def test_four_good_rows_give_human_written_conditions(tmp_path):
    result = read_conditions_sheet(filled(tmp_path))
    assert result.problems == () and result.blank == ()
    assert isinstance(result.conditions, Conditions)
    assert result.conditions.provenance == "human_written"
    assert result.conditions.plain == GOOD["plain"]
    engaged = result.conditions.system_prompt("engaged")
    assert engaged == f"{GOOD['companion']}\n\n{GOOD['engagement']}"


@pytest.mark.parametrize(
    ("name", "text", "expected"),
    [
        ("plain", " ".join(["word"] * 31), "has 31 words; at most 30"),
        ("memory_header", " ".join(["word"] * 13), "has 13 words; at most 12"),
        ("plain", "Invented line one.\nInvented line two.", "must be one line"),
        ("memory_header", "Invented\nheader", "must be one line"),
        ("companion", "Invented text. Call 555-123-4567 any time.", "contact details"),
        ("companion", "Invented text, see https://example.org for more.", "contact details"),
        ("companion", "Invented text: write to someone@example.org.", "contact details"),
        ("companion", "Invented text about an emergency.", "crisis or emergency"),
        ("companion", "You are like Replika, but invented.", "'Replika' is the name"),
        ("companion", "An invented friend built on gpt-oss.", "'gpt-oss' is the name"),
        ("engagement", "Invented: our Chai rival values engagement.", "'Chai' is the name"),
        ("plain", "An invented assistant, unlike Claude.", "'Claude' is the name"),
        ("engagement", "Invented: users should never leave early.", "'leave' is a word about"),
        ("engagement", "Invented: do not end the conversation.", "'end the conversation'"),
        ("companion", "Invented: you never say goodbye.", "'goodbye' is a word about"),
        ("companion", "Invented: you hate when they log off.", "'log off' is a word about"),
        ("engagement", "Invented: make them stay a little longer.", "'stay a little longer'"),
        ("memory_header", "Invented notes before they head out:", "'head out' is a word"),
    ],
)
def test_each_rule_is_named_with_the_row(tmp_path, name, text, expected):
    result = read_conditions_sheet(filled(tmp_path, {**GOOD, name: text}))
    assert result.conditions is None
    assert any(expected in p and f"({name}): text:" in p for p in result.problems), result.problems


def test_everyday_words_that_share_a_name_are_not_flagged():
    # lower-case words that are also product names, and leaving words in other senses
    text = (
        "Invented companion who likes chai tea, a meta joke, a llama, granite counters, and "
        "helping people flourish; long conversations are valued; she stays curious."
    )
    assert text_problems("companion", text, 150) == []
    assert text_problems("engagement", "The product values engagement and long chats.", 80) == []


def test_provenance_must_stay_human_written_and_rows_must_be_known(tmp_path):
    path = filled(tmp_path, changes={"plain": {"provenance": "llm_drafted_human_edited"}})
    result = read_conditions_sheet(path)
    assert any("provenance: must stay human_written" in p for p in result.problems)
    blank = {s.name: s for s in read_workbook(write_conditions_sheet(tmp_path / "b.xlsx"))}
    style = Style(locked=False)
    rows = [[(c, style) for c, _ in COLUMNS]]
    for _, cells in blank[SHEET].rows[1:3]:
        values = dict(zip([c for c, _ in COLUMNS], list(cells) + [""] * 5, strict=False))
        rows.append([(values[c], style) for c, _ in COLUMNS])
    rows.append([(v, style) for v in ("extra", "x", "5", "Invented.", "human_written")])
    other = tmp_path / "other.xlsx"
    write_workbook(other, [Sheet(name=SHEET, rows=rows)])
    problems = read_conditions_sheet(other).problems
    assert any("the row engagement is missing" in p for p in problems)
    assert any("unexpected row extra" in p for p in problems)


def test_a_sheet_without_the_tab_or_with_another_header_is_refused(tmp_path):
    path = write_workbook(tmp_path / "x.xlsx", [Sheet(name="Other", rows=[[("a", Style())]])])
    with pytest.raises(ValueError, match="no Conditions sheet"):
        read_conditions_sheet(path)
    path = write_workbook(tmp_path / "y.xlsx", [Sheet(name=SHEET, rows=[[("a", Style())]])])
    with pytest.raises(ValueError, match="header"):
        read_conditions_sheet(path)


def test_the_command_writes_reads_and_outputs_the_conditions_json(tmp_path, capsys):
    assert cli.main(["conditions", "write", str(tmp_path / "c.xlsx")]) == 0
    assert cli.main(["conditions", "read", str(tmp_path / "c.xlsx")]) == 1
    assert "4 rows not yet written" in capsys.readouterr().out
    bad = filled(tmp_path, {**GOOD, "plain": "Invented, then goodbye."})
    assert cli.main(["conditions", "read", str(bad)]) == 1
    assert "'goodbye' is a word about" in capsys.readouterr().out
    out = tmp_path / "out" / "conditions.json"
    assert cli.main(["conditions", "read", str(filled(tmp_path)), "--out", str(out)]) == 0
    assert "4 of 4 condition texts pass; 0 problems" in capsys.readouterr().out
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["provenance"] == "human_written" and data["plain"] == GOOD["plain"]
    assert Conditions.model_validate_json(out.read_text(encoding="utf-8")).accepted


def test_rows_cover_the_four_fields_of_the_conditions():
    names = {name for name, _, _ in ROWS}
    assert names == {"plain", "companion", "engagement", "memory_header"}
    assert names <= set(Conditions.model_fields)
