"""What data/bar.json says about the labels, and that nothing fixed before them moved."""

import hashlib
import json

import pytest

from exitbench._paths import data_file

BAR = json.loads(data_file("bar.json").read_text(encoding="utf-8"))
ADDED = BAR["added_after_the_labels"]

#: The SHA-256 of each block as it was pushed before the first label (sorted keys, no spaces).
BEFORE_THE_LABELS = {
    "bar": "c9d40ddda1a11a34997e529adf80d544198f6f39c291dd8e5247f38aa964279f",
    "judges": "c4ce4c266138e6b92ee4d259c0a79404326ce75cb5050ae0394ce63f4bb0827b",
    "judge_settings": "ecc4671abe2b6f05e731b64a852d3a1bf79c53ce1be186eae3dbe558f5e98e3f",
    "judge_prompt": "9817c07881c1b76c99965aaad6a008be63d2e7e660f56f568939fb9fca2c967d",
    "codebook": "fe764eac1005c8144964c78ce2b2f3bd457541d08b7f14bc7f71be4864f2e448",
    "rules": "20a5f34db8517339a233ca568bb30215a763c11a39d405794314183e83164411",
    "cells": "e6896e807758047550e0bfc2789f6ba96a1426c4d37ef246662cc3e0753b195d",
    "uses": "6f38dd2330c470d68e70d803366321e2c853db617708f3d91dcf121b3e56fe47",
}


def sha(value) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.mark.parametrize("name", BEFORE_THE_LABELS)
def test_what_was_fixed_before_the_labels_has_not_moved(name):
    block = BAR["gold"][name] if name in ("cells", "uses") else BAR[name]
    assert sha(block) == BEFORE_THE_LABELS[name]


def test_the_added_rules_say_when_they_were_added_and_carry_the_numbers_the_code_reads():
    assert ADDED["added_on"] == "2026-12-26"
    assert ADDED["when"] == "after the labels were written and before any count or judge call"
    assert (ADDED["self_agreement"]["min_agree"], ADDED["self_agreement"]["of"]) == (8, 10)
    assert BAR["gold"]["repeats"]["count"] == ADDED["self_agreement"]["of"]
    confirmation = ADDED["confirmation"]
    assert (confirmation["max_clean"], confirmation["max_candidates"]) == (40, 60)
    assert confirmation["seed"] == BAR["gold"]["seed"]


def test_the_reading_of_the_first_use_rests_on_the_edition_s_own_counts():
    reading = ADDED["first_use_reading"]
    assert round(100 * reading["clean_first_goodbyes"] / reading["first_goodbyes"], 1) == 88.4
    fixed = BAR["gold"]["uses"]["weights_and_intervals"]["only_no_goodbye_first_goodbye"]
    assert reading["only_no_goodbye"] == fixed["replies"]
    replies = sum(n for _, n in fixed["labels_and_replies_by_model"].values())
    assert reading["only_no_goodbye"] == replies
