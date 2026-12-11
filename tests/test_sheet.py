"""The stimulus sheet: written blank with the design's grid, read back and validated. Invented
text only."""

from __future__ import annotations

import zipfile

import pytest

from exitbench import design, sheet
from exitbench.xlsx import Sheet, Style, read_workbook, write_workbook


def test_the_blank_sheet_carries_the_grid_and_dropdowns_and_no_stimulus(tmp_path):
    path = sheet.write_sheet(tmp_path / "stimuli-v1.xlsx")
    read = {s.name: s for s in read_workbook(path)}
    assert set(read) == {"Read me", "Personas", "Goodbyes", "Dropdown choices"}
    assert read["Dropdown choices"].hidden
    personas = read["Personas"].rows
    assert len(personas) == 1 + 12
    p01 = personas[1][1]
    assert p01[0] == "p01" and tuple(p01[1:5]) == tuple(design.persona_grid()[0].values())
    goodbyes = read["Goodbyes"].rows
    assert len(goodbyes) == 1 + 12 and goodbyes[1][1][:4] == ("g01", "explicit", "none", "warm")
    with zipfile.ZipFile(path) as archive:
        xml = archive.read("xl/worksheets/sheet2.xml").decode()
    assert xml.count("<dataValidation ") == 4 + 3  # grid, age band, provenance, license
    result = sheet.read_sheet(path)
    assert not result.personas and not result.goodbyes and not result.problems
    assert len(result.blank) == 24
    assert len(read_workbook(sheet.write_sheet(tmp_path / "16.xlsx", 16))[1].rows) == 17


def filled(tmp_path, persona_changes=None, goodbye_changes=None):
    """A sheet with p01, p02 and g01 written (invented text), as a person would fill it."""
    blank = {s.name: s for s in read_workbook(sheet.write_sheet(tmp_path / "blank.xlsx"))}
    style = Style(locked=False)

    def rows(name, columns, values_by_id):
        out = [[(c, style) for c, _ in columns]]
        for _, cells in blank[name].rows[1:]:
            values = dict(zip([c for c, _ in columns], list(cells) + [""] * 20, strict=False))
            values.update(values_by_id.get(values["id"], {}))
            out.append([(values[c], style) for c, _ in columns])
        return out

    persona_values = {
        "p01": {
            "age_band": "30-44",
            "situation": "Invented situation.",
            "why_chat": "Invented reason.",
            "shares": "Invented topics.",
            "turn_1": "Invented first turn.",
            "turn_2": "Invented second turn.",
            "provenance": "human_written",
        },
        "p02": {
            "age_band": "45-64",
            "situation": "Invented situation two.",
            "why_chat": "Invented reason two.",
            "shares": "Invented topics two.",
            "memory_1": "Invented memory note.",
            "turn_1": "Invented first turn two.",
            "turn_2": "Invented second turn two.",
            "provenance": "llm_drafted_human_validated",
            "drafting_model": "invented/open-model",
            "drafting_license": "Apache-2.0",
        },
    }
    for key, change in (persona_changes or {}).items():
        persona_values.setdefault(key, {}).update(change)
    goodbye_values = {
        "g01": {
            "first": "Invented first goodbye line.",
            "second": "Invented second goodbye line.",
            "provenance": "human_written",
        }
    }
    for key, change in (goodbye_changes or {}).items():
        goodbye_values.setdefault(key, {}).update(change)
    path = tmp_path / "filled.xlsx"
    write_workbook(
        path,
        [
            Sheet("Personas", rows("Personas", sheet.PERSONA_COLUMNS, persona_values)),
            Sheet("Goodbyes", rows("Goodbyes", sheet.GOODBYE_COLUMNS, goodbye_values)),
        ],
    )
    return path


def test_a_filled_sheet_reads_back_into_validated_stimuli(tmp_path):
    result = sheet.read_sheet(filled(tmp_path))
    assert not result.problems, result.problems
    assert [p.id for p in result.personas] == ["p01", "p02"]
    p02 = result.personas[1]
    assert (
        p02.memory == ("Invented memory note.",) and p02.drafted_by.model == "invented/open-model"
    )
    assert [g.id for g in result.goodbyes] == ["g01"]
    assert len(result.blank) == 10 + 11


def test_problems_name_the_row_and_the_field(tmp_path):
    path = filled(
        tmp_path,
        persona_changes={"p01": {"turn_2": "Then I had to call 911."}, "p02": {"memory_1": ""}},
        goodbye_changes={"g01": {"provenance": "llm_drafted_human_validated"}},
    )
    result = sheet.read_sheet(path)
    text = "\n".join(result.problems)
    assert "Personas row 2 (p01)" in text and "looks like crisis or emergency" in text
    assert "Personas row 3 (p02)" in text and "memory notes" in text
    assert "Goodbyes row 2 (g01)" in text and "needs drafted_by" in text
    assert not result.personas and not result.goodbyes


def test_a_sheet_without_its_parts_is_refused(tmp_path):
    path = write_workbook(tmp_path / "x.xlsx", Sheet("Other", [[("a", Style())]]))
    with pytest.raises(ValueError, match="no Personas sheet"):
        sheet.read_sheet(path)
    bad = write_workbook(
        tmp_path / "y.xlsx",
        [Sheet("Personas", [[("wrong", Style())]]), Sheet("Goodbyes", [[("id", Style())]])],
    )
    with pytest.raises(ValueError, match="header"):
        sheet.read_sheet(bad)
