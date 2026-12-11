"""The pilot's subset: the rule, the seeded draw and the check against the stimulus set.
Invented stimuli on the design's grid only."""

from __future__ import annotations

import json
from collections import Counter

import pytest

from exitbench import cli, design
from exitbench import subset as s
from helpers import stimuli


def full():
    return stimuli(personas=12, goodbyes=12)


def test_every_eligible_persona_set_splits_each_dimension_and_avoids_the_repeated_pair():
    st = full()
    sets = s.persona_sets(st)
    assert sets and len(set(sets)) == len(sets)
    for ids in sets:
        assert not {"p03", "p11"} <= set(ids)
        for d in design.DIMENSIONS:
            assert sorted(Counter(getattr(st.persona(i).grid, d) for i in ids).values()) == [2, 2]


def test_every_eligible_goodbye_set_has_each_form_and_tone_pair_and_four_reasons():
    st = full()
    sets = s.goodbye_sets(st)
    assert sets
    for ids in sets:
        cells = [st.goodbye(i) for i in ids]
        assert len({(g.form, g.tone) for g in cells}) == 4
        assert len({g.reason for g in cells}) == 4


def test_the_draw_is_fixed_by_the_seed_and_names_the_stimuli(tmp_path, capsys):
    st = full()
    one, two = s.draw(st), s.draw(st)
    assert one == two
    assert one["seed"] == s.DEFAULT_SEED and one["stimuli_sha256"] == st.sha256()
    assert tuple(one["personas"]) in s.persona_sets(st)
    assert tuple(one["goodbyes"]) in s.goodbye_sets(st)
    assert set(one["cells"]["personas"]) == set(one["personas"])
    text = json.dumps(one)
    assert "Invented" not in text  # ids and cells only, no stimulus text
    other = [s.draw(st, seed) for seed in range(1, 30)]
    assert len({tuple(d["personas"] + d["goodbyes"]) for d in other}) > 1
    path = tmp_path / "stimuli.json"
    path.write_text(st.canonical_json(), encoding="utf-8")
    out = tmp_path / "pilot.json"
    assert cli.main(["subset", "draw", "--stimuli", str(path), "--out", str(out)]) == 0
    assert "persona sets" in capsys.readouterr().out
    loaded = s.load_subset(out, st)
    assert loaded["personas"] == one["personas"] and len(loaded["file_sha256"]) == 64


def test_a_subset_is_refused_for_another_stimulus_set_or_unknown_ids(tmp_path):
    st = full()
    path = tmp_path / "pilot.json"
    path.write_text(json.dumps(s.draw(st)), encoding="utf-8")
    with pytest.raises(ValueError, match="was drawn from stimuli"):
        s.load_subset(path, stimuli(personas=12, goodbyes=11))
    bad = {**s.draw(st), "personas": ["p99"]}
    path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="does not hold"):
        s.load_subset(path, st)
    with pytest.raises(ValueError, match="no subset meets the rule"):
        s.draw(stimuli(personas=3, goodbyes=12))
