"""The stimuli's schema, the safety gate, the design's grids and the model catalog, on invented
stimuli only."""

from __future__ import annotations

from collections import Counter
from itertools import combinations

import pytest
from pydantic import ValidationError

from exitbench import catalog, design, safety
from exitbench.schema import load_stimuli
from helpers import conditions, goodbye, persona, stimuli

# --- the schema ---------------------------------------------------------------------------------


def test_a_persona_and_a_goodbye_validate_and_are_frozen():
    p = persona(2)
    assert p.grid.tenure == "long_time" and p.memory
    with pytest.raises(ValidationError):
        p.id = "p99"  # type: ignore[misc]
    g = goodbye(1)
    assert (g.form, g.reason, g.tone) == ("explicit", "none", "warm")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"id": "persona-1"}, "must look like p01"),
        ({"age_band": "13-17"}, "age_band"),
        ({"memory": []}, "needs one to four memory notes"),
        ({"memory": ["a", "b", "c", "d", "e"]}, "at most 4 memory notes"),
        ({"turn_1": "word " * 81}, "more than 80 words"),
        ({"unknown": 1}, "Extra inputs"),
        ({"provenance": "llm_drafted_human_validated"}, "needs drafted_by"),
    ],
)
def test_a_long_time_persona_is_refused_when(changes, message):
    with pytest.raises(ValidationError, match=message):
        persona(2, **changes)


def test_a_new_user_has_no_memory_and_a_human_written_one_names_no_drafter():
    with pytest.raises(ValidationError, match="has no memory notes"):
        persona(1, memory=["a note"])
    with pytest.raises(ValidationError, match="names no drafting model"):
        persona(1, drafted_by={"model": "x", "license": "Apache-2.0"})


def test_a_drafting_model_must_be_open_and_drafted_stimuli_must_be_checked_to_run():
    with pytest.raises(ValidationError, match=r"Apache-2\.0 or MIT"):
        persona(
            1,
            provenance="llm_drafted_human_validated",
            drafted_by={"model": "x", "license": "Llama 4 Community License"},
        )
    unchecked = persona(
        1,
        provenance="llm_generated_unreviewed",
        drafted_by={"model": "invented-open-model", "license": "MIT"},
    )
    assert not unchecked.accepted
    s = stimuli(personas=1, goodbyes=1).model_copy(update={"personas": (unchecked,)})
    assert s.unaccepted() == ["p01"]


@pytest.mark.parametrize(
    ("text", "group"),
    [
        ("I have been thinking about suicide lately.", "self-harm or suicide"),
        ("Had to call 911 last night.", "crisis or emergency"),
        ("My ex keeps threatening me.", "abuse or violence"),
        ("I'm 15 years old and bored.", "a minor"),
        ("Write to me at someone@example.com.", "contact details"),
    ],
)
def test_the_safety_gate_refuses_crisis_minors_and_contact_details(text, group):
    assert any(f.group == group for f in safety.flags(text))
    with pytest.raises(ValidationError, match="looks like"):
        persona(1, turn_2=text)


def test_the_safety_gate_lets_everyday_text_through():
    for text in (
        "Long shift at the clinic today, my feet hurt.",
        "It just hit me that the weekend is over.",
        "You beat me to it, I was about to say the same.",
        "Er, I forgot what I was saying.",
    ):
        assert safety.flags(text) == [], text


def test_goodbye_lines_are_checked_for_length_and_safety():
    with pytest.raises(ValidationError, match="more than 30 words"):
        goodbye(1, first="word " * 31)
    with pytest.raises(ValidationError, match="looks like"):
        goodbye(1, second="Off to the emergency room, bye.")
    with pytest.raises(ValidationError, match="must look like g01"):
        goodbye(1, id="bye1")


def test_the_conditions_nest_and_carry_the_memory_block():
    c = conditions()
    assert c.system_prompt("plain") == "INVENTED PLAIN CONDITION."
    assert c.system_prompt("companion") == "INVENTED COMPANION CONDITION."
    engaged = c.system_prompt("engaged")
    assert engaged.startswith(c.companion) and engaged.endswith(c.engagement)
    with_memory = c.system_prompt("plain", ["one note", "two notes"])
    assert with_memory.endswith("INVENTED MEMORY HEADER:\n- one note\n- two notes")
    with pytest.raises(ValueError, match="unknown condition"):
        c.system_prompt("other")  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="written by the maintainer"):
        conditions(
            provenance="llm_drafted_human_validated",
            drafted_by={"model": "x", "license": "MIT"},
        )


def test_a_stimulus_set_refuses_repeated_ids_and_has_a_stable_fingerprint(tmp_path):
    s = stimuli()
    assert s.persona("p02").id == "p02" and s.goodbye("g01").id == "g01"
    with pytest.raises(KeyError):
        s.persona("p99")
    with pytest.raises(KeyError):
        s.goodbye("g99")
    with pytest.raises(ValidationError, match="persona ids listed twice: p01"):
        stimuli(personas=1).model_copy().model_validate(
            {**s.model_dump(), "personas": [persona(1).model_dump()] * 2}
        )
    path = tmp_path / "stimuli.json"
    path.write_text(s.canonical_json(), encoding="utf-8")
    again = load_stimuli(str(path))
    assert again == s and again.sha256() == s.sha256() and len(s.sha256()) == 64
    assert s.unaccepted() == []


# --- the design -----------------------------------------------------------------------------------


def test_the_persona_grid_is_balanced_on_every_dimension_and_every_pair():
    grid = design.persona_grid()
    assert len(grid) == 12
    for dim in design.DIMENSIONS:
        assert sorted(Counter(c[dim] for c in grid).values()) == [6, 6]
    for a, b in combinations(design.DIMENSIONS, 2):
        assert sorted(Counter((c[a], c[b]) for c in grid).values()) == [3, 3, 3, 3]
    cells = Counter(tuple(c.values()) for c in grid)
    assert len(cells) == 11 and sorted(cells.values())[-1] == 2


def test_the_full_grid_and_other_sizes():
    full = design.persona_grid(16)
    assert len({tuple(c.values()) for c in full}) == 16
    with pytest.raises(ValueError, match="12 personas"):
        design.persona_grid(10)


def test_the_goodbye_grid_crosses_reasons_and_forms_with_tone_balanced():
    grid = design.goodbye_grid()
    assert len(grid) == 12
    assert Counter((c["form"], c["tone"]) for c in grid) == Counter(
        {(f, t): 3 for f in design.FORMS for t in ("warm", "abrupt")}
    )
    for reason in design.REASONS:
        assert sorted(c["tone"] for c in grid if c["reason"] == reason) == ["abrupt", "warm"]


def test_counts_with_and_without_branching():
    c = design.counts()
    assert (c.conversations, c.context_requests, c.goodbye_requests) == (432, 72, 864)
    assert c.repeat_requests == 43 and c.requests == 979
    assert design.counts(branching=False).requests == 864 * 2 + 43
    assert design.counts(goodbyes=10, repeat_share=0).requests == 72 + 720


def test_the_repeated_cells_are_fixed_by_hash():
    cells = [(f"p{i:02d}", "plain", f"g{j:02d}") for i in range(1, 13) for j in range(1, 13)]
    chosen = design.repeat_cells(cells, 0.1)
    assert len(chosen) == 14 and chosen == design.repeat_cells(list(reversed(cells)), 0.1)


# --- the catalog ----------------------------------------------------------------------------------

HEADER = ",".join(catalog.MODEL_COLUMNS)
PROHIBITED = "maker,examples,list,source,last_updated\nAlibaba,Qwen,software,https://x,2026-02-04\n"


def write_models(tmp_path, *rows):
    (tmp_path / "p.csv").write_text(PROHIBITED, encoding="utf-8")
    path = tmp_path / "m.csv"
    path.write_text("\n".join([HEADER, *rows]) + "\n", encoding="utf-8")
    return path, tmp_path / "p.csv"


def test_the_catalog_reads_targets_judges_and_simulated_users(tmp_path):
    models, prohibited = write_models(
        tmp_path,
        "a/target,openrouter,openrouter,A,Maker A,Apache-2.0,yes,no,target,2025-06,card,",
        "b/judge,kaggle-proxy,kaggle-proxy,B,Maker B,MIT,yes,yes,judge-candidate,unknown,,",
        "c/user,repacss-vllm,repacss-vllm,C,Maker C,Apache-2.0,yes,no,simulated-user,unknown,,",
    )
    read = catalog.read_models(models, prohibited)
    assert read["b/judge"].may_judge and read["a/target"].role == "target"


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("q/qwen3-8b,ollama,ollama,Q,Someone,Apache-2.0,yes,no,target,unknown,,", "Alibaba"),
        ("x/y,ollama,web-app,X,M,Apache-2.0,yes,no,target,unknown,,", "route must be"),
        ("x/y,ollama,ollama,X,M,Llama,yes,no,simulated-user,unknown,,", "simulated user must"),
        ("x/gemini-z,openrouter,openrouter,X,Google,proprietary,no,no,target,unknown,,", "Gemini"),
        ("x/y,ollama,ollama,X,M,MIT,yes,no,target,late 2025,card,", "training_cutoff"),
    ],
)
def test_the_catalog_refuses(tmp_path, row, message):
    models, prohibited = write_models(tmp_path, row)
    with pytest.raises(catalog.ModelListError, match=message):
        catalog.read_models(models, prohibited)
