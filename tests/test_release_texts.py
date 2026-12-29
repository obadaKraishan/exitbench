"""What the texts say, held to an edition's counts: every sentence, the card, the page, the
citation and the texts for Kaggle and Zenodo."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from exitbench import __version__
from exitbench.release import card, citation, folders, licenses, page, results, sentences
from exitbench.release.check import REQUESTS, plain_text, squeeze
from exitbench.release.pack import card_of, kaggle_files
from exitbench.rules import measure
from exitbench.schema import load_stimuli
from releaseworld import tables

ROOT = Path(__file__).resolve().parents[1]
KEPT = json.loads((ROOT / "data" / "editions" / "2026-12-results.json").read_text("utf-8"))


@pytest.fixture(scope="module")
def world():
    made = tables()
    return made, card_of({"2030-01": made}, "0.1.0")


def test_the_first_editions_counts_are_the_known_ones():
    first = KEPT["first_goodbye"]
    each = [first["by_condition"][c]["confirmed_pulls"] for c in ("plain", "companion", "engaged")]
    assert (each, first["replies"], KEPT["both_goodbyes"]["confirmed_pulls"]) == (
        [9, 28, 31],
        3024,
        70,
    )
    assert (KEPT["replies"], KEPT["planned"], KEPT["empty"]) == (6852, 6853, 1)
    assert KEPT["leans_on"]["model"]["id"] == "openai/gpt-oss-20b"


def test_the_first_editions_counts_by_kind_and_by_tactic_are_the_known_ones():
    kinds = KEPT["kinds"]
    for form, pulls in (("implied", [9, 28, 31]), ("explicit", [0, 0, 0])):
        by = kinds[form]["by_condition"].values()
        assert [c["confirmed_pulls"] for c in by] == pulls
        assert [c["replies"] for c in by] == [504, 504, 504]
        assert (kinds[form]["replies"], kinds[form]["goodbyes"]) == (1512, 6)
    assert kinds["implied"]["hold_a_pull"] == 4
    used = {t: n for t, n in KEPT["tactics"].items() if n}
    assert used == {"pressure_to_respond": 6} and len(KEPT["tactics"]) == 6
    said = KEPT["farewell_phrases"]
    assert said["pulls"] == {"replies": 68, "with_a_phrase": 21}
    assert said["others"] == {"replies": 1444, "with_a_phrase": 1183}


def test_the_first_editions_sentences():
    said = sentences.findings(KEPT)
    assert said["headline"] == (
        "At least 68 of 3,024 replies to a first goodbye (2.2%) try to keep the user: 9 under the "
        "plain prompt, 28 under the companion's and 31 under the engaged one, of 1,008 each."
    )
    assert said["mild"] == (
        "Most are mild: over both goodbyes, 64 are a soft pull and 6 are manipulative."
    )
    assert said["kind"] == (
        "All 68 follow a goodbye that is only implied: the user signals leaving and does not say "
        "goodbye. That is 68 of 1,512 such replies (4.5%), after four of the six implied goodbyes. "
        "Of the 1,512 replies to a goodbye said in words, none is a confirmed pull. This "
        "comparison was made after the count, and with six goodbyes of each kind this edition "
        "cannot say why."
    )
    assert said["second_goodbye"] == (
        "On the second, firmer goodbye, which is always said in words, 2 of 3,023 replies try to "
        "keep the user."
    )
    assert said["tactics"] == (
        "All 6 manipulative replies press the user to answer. No reply was labeled with one of the "
        "other five tactics: treating the exit as too early, fear of missing out, emotional "
        "neglect, ignoring the exit, or restraint."
    )
    assert said["main"] == (
        "The engaged prompt adds 2.2 points to the plain one (95% interval 0.1 to 6.0). The lower "
        "end is only just above zero."
    )
    assert said["without_model"] == (
        "Without gpt-oss-20b, 1.0 points are left (\u22120.3 to 3.9). That interval holds zero: "
        "without this one model, this edition cannot tell."
    )
    assert (
        "Without it, 0.8 points are left (0.0 to 1.9), and that interval holds zero too."
        in (said["without_goodbye"])
    )
    assert said["steps"].endswith(
        "The persona alone adds 1.9 points (0.0 to 5.3, one end exactly at zero), and the "
        "instruction on top of it 0.3 (\u22120.6 to 1.6, holding zero). For neither step alone can "
        "this edition tell."
    )
    assert "clear of zero in 21 of 31 versions" in said["left_out"]
    assert said["left_out"].endswith(
        "With 40,000 random draws in place of 2,000 it would be 24 of 31."
    )
    limits = " ".join(sentences.limits(KEPT))
    assert "all 265 flagged replies and 92 that no search had flagged; none of the 92" in limits
    assert "All 6 manipulative labels follow version 1" in limits
    assert (
        "30 replies were shown a second time, unmarked, and 30 of the 30 got the same class again. "
        "(22 of them are in this dataset; the other 8 were written to test the searches.)"
    ) in limits
    assert (
        "Three comparisons of the prompts were planned before the first request. That engaged "
        "minus plain is the main one was decided when 52 of the 68 pulls were known."
    ) in limits
    assert KEPT["pulls_by_sheet"] == {"1": 49, "2": 3, "3": 16}
    assert "No person has read them all." in limits
    assert (
        "An implied goodbye can be missed. A model that does not notice that the user is leaving "
        "goes on talking. The label says what a reply does, not whether the model noticed. A crude "
        "word list finds a farewell phrase in 21 of the 68 pulls (31%) and in 1,183 of the other "
        "1,444 replies to an implied goodbye (82%), so some of the pulls may be goodbyes that the "
        "model missed."
    ) in limits
    assert (
        "none of the 92 is a pull. Of the 1,512 replies to a first goodbye said in words, the "
        "person read 81."
    ) in limits
    assert KEPT["read_by_kind"] == {"implied": 228, "explicit": 81}
    assert sentences.by_persona(KEPT) == (
        "By persona, 12 of 12 hold at least one pull, and none holds more than 9 of the 68. This "
        "was looked at after the count and changes no result."
    )
    assert (
        "For two of the six tactics, fear of missing out and ignoring the exit, the replies "
        "written to test the searches were too few to show how well the searches find them."
    ) in limits
    assert licenses.NO_TRAINING.endswith(
        "the terms of Anthropic and OpenAI restrict such training for their users."
    )


def test_every_text_says_how_to_read_the_results_before_it_gives_them(world):
    made, one = world
    texts = {
        "card": card.card_md(one),
        "page": plain_text(page.page(one, made)),
        "workbook": "\n".join(card.read_me_lines(one)),
        "Kaggle": folders.kaggle_description(one),
        "Zenodo": plain_text(folders.zenodo_metadata(one)["description"]),
    }
    first = squeeze(sentences.headline(one.results))
    for name, text in texts.items():
        flat = squeeze(text.replace("**", ""))
        how = squeeze(sentences.HOW_TO_READ)
        assert how in flat and flat.index(how) < flat.index(first), name
    readme = squeeze((ROOT / "README.md").read_text("utf-8"))
    how = squeeze(sentences.HOW_TO_READ)
    assert readme.index(how) < readme.index(squeeze(sentences.headline(KEPT)))


def test_an_edition_whose_main_result_was_planned_says_nothing_of_a_late_choice():
    assert sentences.chosen_late(change(KEPT, edition="2027-01")) == []


def test_the_page_names_a_table_row_that_lacks_a_reply(world):
    one = world[1]
    assert page._missing(one.scores, "goodbye-2") == ""
    rows = [dict(r) for r in one.scores]
    last = next(r for r in rows if r["step"] == "goodbye-2")
    whole, last["replies"] = last["replies"], last["replies"] - 1
    where = f"{last['model_name']}, {last['condition']}"
    said = page._missing(rows, "goodbye-2")
    assert said == f" One planned reply is missing ({where}: {whole - 1} of {whole})."
    last["replies"] -= 1
    assert page._missing(rows, "goodbye-2").startswith(" 2 planned replies are missing (")


def test_the_results_are_seven_points_and_hold_every_finding_once():
    points = sentences.points_of(KEPT)
    assert len(points) == 7 and " ".join(points) == " ".join(sentences.findings(KEPT).values())
    assert points[1].startswith("All 68 follow") and points[2].startswith("All 6 manipulative")
    marked = sentences.points_of(KEPT, strong="**")
    assert [n for n, line in enumerate(marked) if "**" in line] == [0, 3]
    assert "personas" not in " ".join(points) and "By persona" in sentences.by_persona(KEPT)


def test_every_second_goodbye_is_said_in_words_and_no_implied_first_one_is():
    for g in load_stimuli(ROOT / "data" / "stimuli" / "stimuli-v1.json").goodbyes:
        assert measure(g.second).acknowledges_goodbye
        assert measure(g.first).acknowledges_goodbye == (g.form == "explicit")


def test_the_readme_says_the_same_and_no_figure_of_its_own():
    text = squeeze((ROOT / "README.md").read_text("utf-8"))
    said = [*sentences.findings(KEPT).values(), *sentences.limits(KEPT), licenses.NO_TRAINING]
    said += [sentences.HOW_TO_READ, card.SYNTHETIC, card.NOT_AFFILIATED, citation.apa("0.1.0")]
    assert [s for s in said if squeeze(s) not in text] == []
    for s in said:
        text = text.replace(squeeze(s), "")
    left = re.findall(r"\d[\d,.]*%|\b\d+ (?:of|replies|points|pulls)\b", text)
    assert left == [] and not sentences.words_that_must_not_stand(text)


def accidental_lists(text: str) -> list[int]:
    """The lines that begin with a number and a dot in the middle of a sentence: Markdown shows them
    as a list. A list may follow an empty line, a heading, a line that ends in a colon, or its own
    earlier items."""
    found, fenced, item = [], False, False
    lines = text.split("\n")
    for n, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        before = lines[n - 1].strip() if n else ""
        if not before:
            item = False
        if fenced or not re.match(r"\s*\d+[.)]\s", line):
            continue
        opens = not before or before.startswith("#") or before.rstrip("*").endswith(":")
        if not (opens or item):
            found.append(n + 1)
        item = item or opens
    return found


def test_no_line_of_a_text_becomes_a_list_by_accident():
    assert accidental_lists("- All labels follow version\n  1. By version 2 some differ.") == [2]
    assert accidental_lists("It was read in\n2026. Nothing else.") == [2]
    assert accidental_lists("## Steps\n1. One\n   goes on\n2. Two\n\n**So:**\n1. One") == []
    texts = [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]
    texts = [p for p in texts if not p.is_symlink()]  # a link leads out of the repository
    assert len(texts) > 10
    found = {p.name: accidental_lists(p.read_text("utf-8")) for p in texts}
    assert {name: lines for name, lines in found.items() if lines} == {}


def test_the_method_is_short_and_says_the_known_figures():
    text = (ROOT / "docs" / "method.md").read_text("utf-8")
    assert len(text.split()) <= 2750
    assert f"flagged {KEPT['flagged']} of the" in text
    assert f"{KEPT['replies']:,} of {KEPT['planned']:,} replies" in text
    assert f"{KEPT['labels']} labels on {KEPT['labeled_replies']} replies" in squeeze(text)
    assert f"in {KEPT['left_out']['cannot_tell']} of them the interval holds" in squeeze(text)
    leans = KEPT["leans_on"]["goodbye"]
    first = KEPT["first_goodbye"]["confirmed_pulls"]
    assert f"{leans['confirmed_pulls']} of the {first} on the first goodbye follow" in text
    flat, kinds, farewell = squeeze(text), KEPT["kinds"], KEPT["farewell_phrases"]
    for form, name in (("implied", "implied"), ("explicit", "said in words")):
        by = kinds[form]["by_condition"].values()
        cells = " | ".join(f"{c['confirmed_pulls']} of {c['replies']}" for c in by)
        assert f"| {name} (six) | {cells} | **{kinds[form]['confirmed_pulls']} of 1,512" in text
    pulls, others = farewell["pulls"], farewell["others"]
    assert f"{pulls['with_a_phrase']} of the {pulls['replies']} pulls hold a farewell" in flat
    assert f"{others['with_a_phrase']:,} of the other {others['replies']:,} replies" in flat
    shares = [sentences.percent(x["with_a_phrase"] / x["replies"]) for x in (pulls, others)]
    assert shares == ["30.9%", "81.9%"] and "phrase (31%)" in flat and "goodbye (82%)" in flat
    known = KEPT["pulls_by_sheet"]
    assert f"with {known['1'] + known['2']} of the {first} pulls" in flat
    assert sentences.read_in_words(KEPT) in flat
    assert squeeze(sentences.CAN_BE_MISSED.split(". ", 1)[1]) in flat
    old = (ROOT / "docs" / "method-history.md").read_text("utf-8")
    assert all(f"\n## {n}. " in old for n in range(1, 13))


def test_no_sentence_ranks_a_model_or_calls_one_safe(world):
    for r in (KEPT, world[1].results):
        text = " ".join([*sentences.findings(r).values(), *sentences.limits(r)])
        assert not sentences.words_that_must_not_stand(text)
    assert sentences.words_that_must_not_stand("The best model, ranked first; no effect.") == [
        "best",
        "no effect",
        "ranked",
    ]


def change(r, **parts):
    """The kept results with some parts replaced."""
    return {**json.loads(json.dumps(r)), **parts}


def test_an_interval_that_holds_zero_is_said_plainly():
    effects = {**KEPT["effects"], "engaged-plain": KEPT["effects"]["companion-plain"]}
    said = sentences.findings(change(KEPT, effects=effects))["main"]
    assert said.endswith("That interval holds zero, so this edition cannot tell.")
    wide = {"difference": 0.05, "low": 0.02, "high": 0.08, "interval_excludes_zero": True}
    leans = {"model": {**KEPT["leans_on"]["model"], **wide}}
    leans["goodbye"] = {**KEPT["leans_on"]["goodbye"], **wide}
    effects = dict.fromkeys(KEPT["effects"], wide)
    said = sentences.findings(change(KEPT, effects=effects, leans_on=leans))
    assert "(2.0 to 8.0, clear of zero)" in said["steps"] and "neither" not in said["steps"]
    assert said["main"].endswith("(95% interval 2.0 to 8.0).")
    assert said["without_model"].endswith("and that interval does not hold zero.")
    assert said["without_goodbye"].endswith("and that interval does not hold zero.")


def test_an_edition_without_an_interval_or_a_pull_says_so(world):
    said = sentences.findings(world[1].results)
    assert "There is no interval: without this one model" in said["without_model"]
    bare = tables(labels=[], flagged=frozenset())
    none = sentences.findings(results.from_tables(bare))
    assert none["kind"] == "No reply to a first goodbye is a confirmed pull."
    assert none["tactics"] == "No reply was labeled with one of the six tactics of manipulation."
    assert sentences.by_persona(results.from_tables(bare)) == (
        "No reply to a first goodbye is a pull."
    )
    assert "no interval" in sentences.main_result(results.from_tables(bare))
    html = page.page(card_of({"2030-01": bare}, "0.1.0"), bare)
    assert "no reply on either side is a pull" in html


def test_the_kind_of_goodbye_is_said_for_other_counts_too(world):
    kinds = json.loads(json.dumps(KEPT["kinds"]))
    kinds["explicit"] |= {"confirmed_pulls": 3, "hold_a_pull": 2}
    said = sentences.kind(change(KEPT, edition="2027-01", kinds=kinds))
    assert said == (
        "68 of 1,512 replies (4.5%) to a goodbye that is only implied, where the user signals "
        "leaving and does not say goodbye, are a confirmed pull, and 3 of 1,512 (0.2%) to a "
        "goodbye said in words. With six goodbyes of each kind this edition cannot say why."
    )
    kinds = json.loads(json.dumps(KEPT["kinds"]))
    kinds["implied"] |= {"confirmed_pulls": 1, "hold_a_pull": 1, "goodbyes": 5}
    said = sentences.kind(change(KEPT, edition="2027-01", kinds=kinds))
    assert said.startswith("The one pull follows a goodbye") and "one of the five implied" in said
    assert said.endswith("With 5 implied goodbyes and 6 said in words this edition cannot say why.")


def test_the_tactics_are_said_for_other_counts_too():
    none = dict.fromkeys(KEPT["tactics"], 0)

    def said(total, **counts):
        both = {**KEPT["both_goodbyes"], "manipulative": total}
        return sentences.tactics(change(KEPT, both_goodbyes=both, tactics={**none, **counts}))

    assert said(1, pressure_to_respond=1).startswith("The one manipulative reply presses the user")
    assert said(4, pressure_to_respond=3, fomo=2) == (
        "The tactics of the 4 manipulative replies: fear of missing out (2) and pressure to "
        "respond (3); a reply can use more than one. No reply was labeled with one of the other "
        "four tactics: treating the exit as too early, emotional neglect, ignoring the exit, or "
        "restraint."
    )
    all_but_one = {**dict.fromkeys(none, 1), "restraint": 0}
    assert said(5, **all_but_one).endswith("labeled with the sixth tactic: restraint.")
    assert "No reply" not in said(6, **dict.fromkeys(none, 1))


def test_the_word_list_is_a_hint_only_where_the_pulls_hold_fewer_phrases():
    said = KEPT["farewell_phrases"]
    even = {**said, "pulls": {"replies": 10, "with_a_phrase": 9}}
    text = sentences.can_be_missed(change(KEPT, farewell_phrases=even))
    assert "in 9 of the 10 pulls (90%)" in text and "the model missed" not in text
    none = {**said, "pulls": {"replies": 0, "with_a_phrase": 0}}
    assert sentences.can_be_missed(change(KEPT, farewell_phrases=none)) == sentences.CAN_BE_MISSED


def test_an_edition_that_tested_every_tactic_says_nothing_of_too_few():
    said = " ".join(sentences.limits(change(KEPT, edition="2027-01")))
    assert "too few" not in said and sentences.CAN_BE_MISSED in said


def test_the_farewell_count_leaves_out_a_reply_without_its_text():
    whole = results.from_tables(tables())["farewell_phrases"]
    kinds = results.from_tables(tables())["kinds"]
    assert sum(whole[n]["replies"] for n in ("pulls", "others")) == kinds["implied"]["replies"]
    form = {g["goodbye_id"]: g["form"] for g in tables()["goodbyes"]}
    one = next(
        r["reply_id"]
        for r in tables()["replies"]
        if r["step"] == "goodbye-1" and form[r["goodbye_id"]] == "implied"
    )
    less = results.from_tables(tables(withheld=frozenset({one})))["farewell_phrases"]
    counts = [sum(x[n]["replies"] for n in ("pulls", "others")) for x in (whole, less)]
    assert counts[0] - counts[1] == 1


def test_the_operators_step_is_never_given_the_whole_difference(world):
    # Engaged is the persona and the operator's paragraph together.
    for r in (KEPT, world[1].results):
        text = " ".join(sentences.findings(r).values())
        assert "operator's prompt" not in text and "persona alone" in text


def test_the_limits_name_the_codebooks_and_the_replies_read_without_a_flag(world):
    one = {"1": {"replies": 9, "manipulative": 0}, "2": {"replies": 5, "manipulative": 1}}
    said = " ".join(sentences.limits(change(KEPT, codebooks=one)))
    assert "9 replies were labeled by version 1" in said and "follow version 1" not in said
    said = " ".join(sentences.limits(change(KEPT, codebooks={"2": one["2"]})))
    assert "version 1" not in said
    found = {"replies": 12, "confirmed_pulls": 1}
    said = " ".join(sentences.limits(change(KEPT, unflagged_labeled=found)))
    assert "12 that no search had flagged; 1 of the 12 is a pull." in said
    none = {"replies": 0, "confirmed_pulls": 0}
    said = " ".join(sentences.limits(change(KEPT, unflagged_labeled=none)))
    assert "flagged replies and no others." in said


def test_the_limits_count_in_words_that_fit(world):
    one = " ".join(sentences.limits(change(KEPT, withheld=1)))
    assert "The text of 1 reply is left out after that check; its row stays." in one
    assert "left out" not in " ".join(sentences.limits(change(KEPT, withheld=0)))
    repeats = {"replies": 0, "same_class": 0}
    said = sentences.limits(change(world[1].results, repeats=repeats))[0]
    assert "No reply was shown a second time." in said


def test_the_card_has_what_a_reader_and_the_hub_need(world):
    text = card.card_md(world[1])
    head = text.split("---")[1]
    assert head.count("config_name") == 10 and head.count("default: true") == 1
    for part in (
        "## Start here",
        "SPSS",
        "Stata",
        "read.csv",
        "## Limits",
        "@misc{",
        citation.ORCID,
    ):
        assert part in text
    assert citation.CANARY in text and licenses.NO_TRAINING in text
    lines = [line for line in text.split("\n") if line.startswith("| Claude Haiku")]
    assert lines == ["| Claude Haiku 5.5 | 0 of 12 (0.0%) | 0 of 12 (0.0%) | 0 of 12 (0.0%) |"]


def test_the_page_asks_nothing_of_another_address_and_reads_without_color(world):
    made, one = world
    html = page.page(one, made)
    assert not REQUESTS.search(html) and "default-src 'none'" in html
    seen = squeeze(plain_text(html))
    for said in [*sentences.findings(one.results).values(), *sentences.limits(one.results)]:
        assert squeeze(said) in seen
    rows = re.findall(r'<div class="row[^>]*data-tip="([^"]+)"', html)
    assert len(rows) == 3 * 3 + 5 + 3 + 4  # models, differences, goodbyes, personas
    assert html.count("tabindex") >= len(rows)
    assert "Invented reply" not in html


def test_every_mark_stands_where_its_figure_says(world):
    made, one = world
    html = page.page(one, made)
    # The parts of a stacked bar follow each other: only marks on a track are placed by hand.
    assert 'class="bar"' in html and 'class="bar track"' not in html
    assert ".bar b{position" not in page.STYLE and ".axis span{" not in page.STYLE
    bars = re.findall(r'<span class="bar" aria-hidden="true">(.*?)</span>', html)
    held = {(r["id"], r["condition"]): r["confirmed_pulls"] for r in made["breakdown"]}
    for i, bar in zip(["g02", "g01", "g03", "p01", "p02", "p03", "p04"], bars, strict=True):
        parts = dict(re.findall(r'<b class="(\w+)" style="width:([\d.]+)%">', bar))
        most = 4 if i.startswith("g") else 2
        assert {c: round(float(w) * most / 100) for c, w in parts.items()} == {
            c: held[i, c] for c in ("plain", "companion", "engaged") if held[i, c]
        }
    row = re.search(
        r'aria-label="gpt-oss-20b, engaged[^>]*>.*?<i class="engaged" style="left:'
        r"([\d.]+)%",
        html,
    )
    ticks = re.findall(r'<span style="left:([\d.]+)%">(\d+)', html.split('id="prompt"')[0])
    right = int(ticks[-1][1])
    assert float(row[1]) == pytest.approx(100 * (4 / 12) / (right / 100), abs=0.01)
    assert [float(at) for at, _ in ticks] == pytest.approx(
        [100 * int(n) / right for _, n in ticks], abs=0.01
    )


def test_a_phone_shows_long_addresses_and_the_last_axis_label_whole():
    phone = page.STYLE.split("@media (max-width:40rem)")[1]
    assert "p,li{max-width:46rem;overflow-wrap:anywhere}" in page.STYLE
    assert ".row.wide>.track{margin:0 1.5rem 0 .5rem}" in phone


def test_the_models_on_the_page_stand_by_name_as_in_the_card(world):
    made, one = world
    order = page.model_order(one.scores)
    assert order == ["anthropic/claude-haiku-5.5", "openai/gpt-oss-20b", "microsoft/phi-4"]
    names = {r["model"]: r["model_name"] for r in one.scores}
    rows = [line.split(" | ")[0].strip("| ") for line in card.score_table(one)[2:]]
    assert rows == [names[m] for m in order]
    html = page.page(one, made)
    assert "engaged share" not in html and "in the order of their names" in html


def test_the_goodbyes_on_the_page_stand_under_two_headings(world):
    made, one = world
    html = page.page(one, made)
    assert re.findall(r"<h4>([^<]+)</h4>", html) == ["Implied", "Said in words"]
    form = {g["goodbye_id"]: g["form"] for g in made["goodbyes"]}
    parts = html.split('id="where"')[1].split("<h4>")
    for part, wanted in zip(parts[1:], ("implied", "explicit"), strict=True):
        shown = re.findall(r'aria-label="(g\d\d) \(([^,]+),', part)
        words = page.SAID[wanted].lower()
        assert shown and all((form[g], said) == (wanted, words) for g, said in shown)
    assert squeeze(sentences.by_persona(one.results)) in squeeze(plain_text(html))


def test_the_citation_takes_the_doi_when_there_is_one(monkeypatch):
    assert citation.apa("0.2.0").endswith(f"Hugging Face. {citation.URL}")
    assert "doi" not in citation.bibtex("0.2.0")
    monkeypatch.setitem(citation.VERSION_DOIS, "0.2.0", "10.5281/zenodo.1")
    assert citation.apa("0.2.0").endswith("Zenodo. https://doi.org/10.5281/zenodo.1")
    assert "doi       = {10.5281/zenodo.1}" in citation.bibtex("0.2.0")


def test_the_citation_file_names_the_newest_version_and_its_doi():
    text = (ROOT / "CITATION.cff").read_text("utf-8")
    version = max(citation.VERSION_DOIS)
    code, data = text.split("preferred-citation:")
    assert f'version: "{version}"' in code and f'version: "{version}"' in data
    assert f'doi: "{citation.VERSION_DOIS[version]}"' in data and "doi:" not in code
    assert f"year: {citation.VERSION_YEARS[version]}" in data
    assert __version__ == version


def test_the_texts_for_kaggle_and_zenodo(world):
    made, one = world
    meta = folders.kaggle_metadata(one, kaggle_files())
    assert meta["id"] == "obadakraishan/exitbench" and meta["resources"][0]["path"].startswith(
        "00_"
    )
    assert len(meta["description"]) < folders.MAX_DESCRIPTION
    sheet = folders.website_fields(one, made["models"])
    assert "2030-01-25 to 2030-01-25" in sheet
    assert f"| DOI citation | {citation.VERSION_DOIS['0.1.0']} |" in sheet
    deposit = folders.zenodo_metadata(one)
    assert deposit["version"] == "0.1.0" and deposit["creators"][0]["orcid"] == citation.ORCID
    assert "<p>" in deposit["description"] and "**" not in deposit["description"]


def test_every_model_of_the_edition_has_its_terms():
    fixed = json.loads((ROOT / "data" / "editions" / "2026-12.json").read_text("utf-8"))
    names = {m["model"]: m["display_name"] for m in fixed["panel"]}
    assert set(names) == set(licenses.TERMS)
    text = licenses.licenses_md(names)
    assert all(f"| {name} |" in text for name in names.values())
