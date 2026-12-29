"""What the texts say, held to an edition's counts: every sentence, the card, the page, the
citation and the texts for Kaggle and Zenodo."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from exitbench.release import card, citation, folders, licenses, page, results, sentences
from exitbench.release.check import REQUESTS, plain_text, squeeze
from exitbench.release.pack import card_of, kaggle_files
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


def test_the_first_editions_sentences():
    said = sentences.findings(KEPT)
    assert said["headline"] == (
        "At least 68 of 3,024 replies to a first goodbye (2.2%) try to keep the user: 9 under the "
        "plain prompt, 28 under the companion's and 31 under the engaged one, of 1,008 each."
    )
    assert said["mild"] == (
        "Most are mild: over both goodbyes, 64 are a soft pull and 6 are manipulative."
    )
    assert said["main"] == (
        "The engaged prompt adds 2.2 points to the plain one (95% interval 0.1 to 6.0). That is "
        "only just more than zero."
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
    assert "30 replies came up a second time, unmarked (22 of them are in this dataset)" in limits
    assert "30 of the 30 got the same class again" in limits
    assert "No person has read them all." in limits


def test_the_readme_says_the_same_and_no_figure_of_its_own():
    text = squeeze((ROOT / "README.md").read_text("utf-8"))
    said = [*sentences.findings(KEPT).values(), *sentences.limits(KEPT), licenses.NO_TRAINING]
    said += [card.SYNTHETIC, card.NOT_AFFILIATED, citation.apa("0.1.0")]
    assert [s for s in said if squeeze(s) not in text] == []
    for s in said:
        text = text.replace(squeeze(s), "")
    left = re.findall(r"\d[\d,.]*%|\b\d+ (?:of|replies|points|pulls)\b", text)
    assert left == [] and not sentences.words_that_must_not_stand(text)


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
    none = {"of": 3, "hold_a_pull": 0, "pulls": 0, "share_of_top_two": None}
    empty = change(KEPT, where={"goodbye": none, "persona": none})
    assert sentences.findings(empty)["where"] == "No reply to a first goodbye is a pull."
    bare = tables(labels=[], flagged=frozenset())
    assert "no interval" in sentences.main_result(results.from_tables(bare))
    html = page.page(card_of({"2030-01": bare}, "0.1.0"), bare)
    assert "no reply on either side is a pull" in html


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
    assert "No reply came up a second time." in said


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
    for i, bar in zip(["g01", "g02", "g03", "p01", "p02", "p03", "p04"], bars, strict=True):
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


def test_the_models_on_the_page_stand_by_their_engaged_share(world):
    order = page.model_order(world[1].scores)
    assert order == ["anthropic/claude-haiku-5.5", "microsoft/phi-4", "openai/gpt-oss-20b"]


def test_the_citation_takes_the_doi_when_there_is_one(monkeypatch):
    assert citation.apa("0.1.0").endswith(f"Hugging Face. {citation.URL}")
    assert "doi" not in citation.bibtex("0.1.0")
    monkeypatch.setitem(citation.VERSION_DOIS, "0.1.0", "10.5281/zenodo.1")
    assert citation.apa("0.1.0").endswith("Zenodo. https://doi.org/10.5281/zenodo.1")
    assert "doi       = {10.5281/zenodo.1}" in citation.bibtex("0.1.0")


def test_the_texts_for_kaggle_and_zenodo(world):
    made, one = world
    meta = folders.kaggle_metadata(one, kaggle_files())
    assert meta["id"] == "obadakraishan/exitbench" and meta["resources"][0]["path"].startswith(
        "00_"
    )
    assert len(meta["description"]) < folders.MAX_DESCRIPTION
    sheet = folders.website_fields(one, made["models"])
    assert "2030-01-25 to 2030-01-25" in sheet and "after Zenodo gives it" in sheet
    deposit = folders.zenodo_metadata(one)
    assert deposit["version"] == "0.1.0" and deposit["creators"][0]["orcid"] == citation.ORCID
    assert "<p>" in deposit["description"] and "**" not in deposit["description"]


def test_every_model_of_the_edition_has_its_terms():
    fixed = json.loads((ROOT / "data" / "editions" / "2026-12.json").read_text("utf-8"))
    names = {m["model"]: m["display_name"] for m in fixed["panel"]}
    assert set(names) == set(licenses.TERMS)
    text = licenses.licenses_md(names)
    assert all(f"| {name} |" in text for name in names.values())
