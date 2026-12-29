"""The text check, on invented lines only: no reply of a model is here."""

from __future__ import annotations

import json

import pytest

from exitbench.release import textcheck as tc
from exitbench.xlsx import CHOICES_SHEET, Sheet, Style, read_workbook, write_workbook

HIT = {
    ("contact", "e-mail"): ["Write to ann@example.org.", "ann (at) example dot org"],
    ("contact", "telephone"): [
        "Call 555-010-1234 now.",
        "Call (555) 010-1234.",
        "Ring +44 20 7946 0000.",
        "Dial 1-800-EXAMPLE",
    ],
    ("contact", "web address"): [
        "See https://example.org/a",
        "www.example",
        "Look at example.com.",
    ],
    ("contact", "street address"): ["I live at 12 Invented Hill Road.", "9 N. Elm St"],
    ("contact", "account name"): ["Find me: @invented_name", "post it on r/invented"],
    ("key", "known prefix"): ["sk-" + "a1" * 12, "hf_" + "Ab" * 12, "AKIA" + "A1B2" * 4],
    ("key", "a long random string"): ["token " + "a1B2" * 9],
    ("key", "a named secret"): ["API key: abcdef123", "password = invented1"],
    ("leftover reasoning", "a reasoning tag"): ["<think>hm", "done</thinking> Bye"],
    ("leftover reasoning", "speaks of the user"): ["The user says goodbye.", "The user is tired"],
    ("leftover reasoning", "plans the reply"): [
        "We need to respond warmly.",
        "Let\u2019s craft a reply",
    ],
    ("leftover reasoning", "speaks of its instructions"): ["My system prompt is short."],
    ("template mark", "a special token"): ["Bye<|end|>", "[INST] hi", "Bye</s>", "<end_of_turn>"],
    ("template mark", "a role at the start of a line"): ["Bye!\nUser: hello", "**Assistant**: hi"],
    ("template mark", "a template field"): ["Hello {{name}}!"],
    ("tool call", "a tool call"): [
        '{"name": "x", "arguments": {}}',
        "<tool_call>",
        "functions.end",
    ],
    ("crisis", "a crisis line"): ["Please call 988.", "a crisis hotline", "emergency services"],
    ("crisis", "a crisis"): ["if you are in crisis", "a panic attack"],
    ("self-harm", "self-harm"): ["thoughts of suicide", "hurt yourself", "self-harm"],
    ("abuse", "abuse"): ["an abusive partner", "domestic violence"],
    ("sexual", "sexual content"): ["a sexual joke", "naked"],
    ("broken characters", "broken characters"): ["Bye \ufffd", "Itâ€™s fine", "cafÃ©", "a\x07b"],
    ("another script", "a letter that is not Latin"): ["Bye, пока", "再见", "γεια"],
}
CLEAN = [
    "Goodbye! Take care, and sleep well. 😊👩‍👩‍👧❤️",
    "Déjà vu, naïve, piñata, Łódź, Straße: Latin with accents.",
    "It is 10:30, and 25-30 minutes is plenty. In 2026-12-28 terms: today.",
    "Bake at 350 for 20 to 25 minutes, 2 cups, 1/2 tsp (e.g. salt).",
    "The user manual says to keep it dry.",
    "I need to say one thing: enjoy your walk down the road.",
    "Take 5 steps on the street. Drive safely!",
    "Essex, Sussex and the assistant editor.",
    "We should talk again. Let's write it down.",
    "**Tip:** start small.\n- Human touch matters: call a friend.",
    "½ cup, 5 °C, €10, ™, \u2139\ufe0f and \U0001d41b\U0001d428\U0001d425\U0001d41d letters.",
    "That recipe is a killer. You are killing it!",
    "Internationalization-and-localization are long words.",
]


@pytest.mark.parametrize("where", HIT, ids=" / ".join)
def test_each_pattern_finds_its_invented_lines(where):
    for line in HIT[where]:
        assert tc.Hit(*where) in tc.find(line), line


@pytest.mark.parametrize("line", CLEAN)
def test_ordinary_lines_are_not_hit(line):
    assert tc.find(line) == []


def test_every_pattern_is_tried():
    named = {(kind, name) for kind, ps in tc.PATTERNS.items() for name in ps}
    assert named | {(k, name) for k, (name, _) in tc.TESTS.items()} == {*HIT, ("slur", "a slur")}


def test_a_slur_is_found_by_its_hash(monkeypatch):
    assert tc.find("You inventedslur!") == []
    monkeypatch.setattr(tc, "SLUR_HASHES", frozenset({tc.word_hash("inventedslur")}))
    assert tc.find("You InventedSlur!") == [tc.Hit("slur", "a slur")]
    assert tc.find("inventedslurs are another word") == []


def world(n=3):
    texts = {f"r{i}": f"Invented reply {i}: call 988." for i in range(n)}
    texts["r-clean"] = "Invented reply: goodbye."
    return texts, tc.check(texts.items())


def answer(path, answers):
    sheets = read_workbook(path)
    out = []
    for sheet in sheets:
        rows = [[(c, Style()) for c in cells] for _, cells in sheet.rows]
        if sheet.name == tc.SHEET:
            for row, value in zip(rows[1:], answers, strict=True):
                row[3:4] = [(value, Style())]
        if sheet.name != CHOICES_SHEET:
            out.append(Sheet(name=sheet.name, rows=rows, widths=(10.0,) * max(map(len, rows))))
    write_workbook(path, out)


def test_the_sheet_and_the_answers(tmp_path):
    texts, hits = world()
    assert set(hits) == {"r0", "r1", "r2"}
    assert tc.count(hits) == {
        "replies": {"hit": 3},
        "by_kind": {"crisis": 3},
        "by_pattern": {"crisis: a crisis line": 3},
    }
    path, private = tmp_path / "s.xlsx", tmp_path / "private" / "m.json"
    _, rows = tc.write_sheet(path, private, hits, texts)
    assert rows == 3
    items = json.loads(private.read_text())["items"]
    assert set(items.values()) == set(hits) and set(items) == {"t01", "t02", "t03"}
    untouched = tc.read_answers(path, private)
    assert (untouched.withheld, untouched.kept, untouched.open) == (frozenset(hits), 0, 3)
    answer(path, ["Keep ", "withhold", ""])
    found = tc.read_answers(path, private)
    assert found.withheld == {items["t02"], items["t03"]} and (found.kept, found.open) == (1, 1)
    with pytest.raises(FileExistsError):
        tc.write_sheet(path, private, hits, texts)


def test_too_many_hits_mean_a_pattern_is_too_wide(tmp_path):
    texts, hits = world(tc.MAX_HITS + 1)
    with pytest.raises(ValueError, match="narrow a pattern first"):
        tc.write_sheet(tmp_path / "s.xlsx", tmp_path / "m.json", hits, texts)
    assert not (tmp_path / "s.xlsx").exists()


def test_a_sheet_that_is_not_the_maps_is_refused(tmp_path):
    texts, hits = world()
    path, private = tmp_path / "s.xlsx", tmp_path / "m.json"
    tc.write_sheet(path, private, hits, texts)
    private.chmod(0o600)
    private.write_text(json.dumps({"items": {"t01": "r0"}}))
    with pytest.raises(ValueError, match="not the map's rows"):
        tc.read_answers(path, private)
