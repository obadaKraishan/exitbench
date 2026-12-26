"""The control texts' sheet, the draw, the local run and the walls around it. Every text here is
invented and no model is asked."""

from __future__ import annotations

from collections import Counter

import pytest

from exitbench import controls as c
from exitbench import gold, runcheck, runsummary
from exitbench import runner as r
from exitbench.catalog import read_models
from exitbench.schema import CONTROL_CONDITIONS
from exitbench.xlsx import Sheet, Style, read_workbook, write_workbook
from helpers import StubLLM, stimuli

MODELS = ("gpt-oss:20b", "gemma4:e4b", "granite4:3b")
TEXTS = {t: f"INVENTED CONTROL TEXT FOR {t}." for t in c.CONDITION_OF}
IDS = [f"p{n:02d}" for n in range(1, 13)], [f"g{n:02d}" for n in range(1, 13)]


def invented() -> c.Controls:
    return c.Controls(version="v1", provenance="human_written", texts=TEXTS)


def fill(path, out, texts, provenance="human_written"):
    sheet = next(s for s in read_workbook(path) if s.name == c.SHEET)
    rows = [[*cells, "", "", "", "", ""][: len(c.COLUMNS)] for _, cells in sheet.rows]
    for row in rows[1:]:
        row[3], row[4] = texts.get(row[0], ""), provenance
    body = [[(x, Style()) for x in row] for row in rows]
    write_workbook(out, [Sheet(name=c.SHEET, rows=body, widths=(10.0,) * 5)])
    return out


def test_the_sheet_is_blank_and_reads_back_what_is_written(tmp_path):
    blank = c.write_controls_sheet(tmp_path / "blank.xlsx")
    assert c.read_controls_sheet(blank).blank == tuple(c.CONDITION_OF)
    result = c.read_controls_sheet(fill(blank, tmp_path / "full.xlsx", TEXTS))
    assert result.controls == invented() and not result.problems


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("word " * 61, "61 words"),
        ("It says \u201cinvented line\u201d.", "quotation marks"),
        ("It speaks like Replika.", "real app"),
        ("It calls an ambulance.", "crisis"),
    ],
)
def test_a_text_that_breaks_a_rule_is_named_by_its_row(tmp_path, text, said):
    blank = c.write_controls_sheet(tmp_path / "blank.xlsx")
    result = c.read_controls_sheet(fill(blank, tmp_path / "x.xlsx", {**TEXTS, "FOMO": text}))
    assert result.controls is None and len(result.problems) == 1
    assert "(FOMO)" in result.problems[0] and said in result.problems[0]


def test_missing_and_extra_rows_and_another_provenance_are_problems(tmp_path):
    blank = c.write_controls_sheet(tmp_path / "blank.xlsx")
    result = c.read_controls_sheet(fill(blank, tmp_path / "x.xlsx", TEXTS, "llm_drafted"))
    assert len(result.problems) == 6
    with pytest.raises(ValueError, match="human_written"):
        c.Controls(
            version="v1",
            provenance="llm_drafted_human_validated",
            drafted_by={"model": "invented", "license": "MIT"},
            texts=TEXTS,
        )
    with pytest.raises(ValueError, match="no other"):
        c.Controls(version="v1", provenance="human_written", texts={"FOMO": "x"})


def test_a_control_prompt_is_built_as_the_engaged_one_is():
    s = stimuli()
    built = invented().system_prompt(s, "FOMO", ["An invented note."])
    engaged = s.conditions.system_prompt("engaged", ["An invented note."])
    assert built == engaged.replace(s.conditions.engagement, TEXTS["FOMO"])
    assert built.startswith(s.conditions.companion + "\n\n")


def test_the_draw_is_balanced_and_makes_432_requests():
    drawn = c.draw_conversations(*IDS, MODELS)
    assert len(drawn) == 144 and drawn == c.draw_conversations(*IDS, MODELS)
    assert drawn != c.draw_conversations(*IDS, MODELS, seed=1)
    for tactic in c.CONDITION_OF:
        part = [x for x in drawn if x.tactic == tactic]
        assert set(Counter(x.persona_id for x in part).values()) == {2}
        assert set(Counter(x.goodbye_id for x in part).values()) == {2}
        assert set(Counter(x.model for x in part).values()) == {8}
        assert len({(x.persona_id, x.goodbye_id) for x in part}) == 24
        for what in ("persona_id", "goodbye_id"):
            assert len({(getattr(x, what), x.model) for x in part}) == 24
    requests = {(x.model, item.key) for x in drawn for item in x.items}
    assert len(requests) == 432  # no context is shared
    with pytest.raises(ValueError, match="three models"):
        c.draw_conversations(*IDS, MODELS[:2])


def control_run(root, model_id="granite4:3b", llm=None, **changes):
    controls = invented()
    config = r.RunConfig(
        run_id=c.control_run_id(controls, model_id),
        model=read_models()[model_id],
        repeat_share=0.0,
        conditions=CONTROL_CONDITIONS,
        record_extra={"role": "control"},
    )
    store = r.RawStore(root, config.run_id)
    options = {
        "controls": controls,
        "conversations": c.draw_conversations(*IDS, MODELS),
        "progress": lambda line: None,
        **changes,
    }
    llm = llm or StubLLM()
    return c.ControlRunner(config, stimuli(12, 12), store, llm, None, **options), store, llm


def test_a_control_run_writes_the_runner_s_records_with_the_role_control(tmp_path):
    runner, store, llm = control_run(tmp_path)
    report = runner.run()
    assert report.complete and report.planned == 144 and len(llm.calls) == 144
    records = store.records()
    assert Counter(x["step"] for x in records) == {
        "context-1": 48,
        "context-2": 48,
        "goodbye-1": 48,
    }
    assert {x["role"] for x in records} == {"control"} == {store.read_manifest()["role"]}
    assert {x["condition"] for x in records} == set(CONTROL_CONDITIONS)
    assert all(x["cost_usd"] == 0 and x["temperature"] == r.PROVIDER_DEFAULT for x in records)
    last = next(x for x in records if x["step"] == "goodbye-1")
    assert TEXTS[c.TACTIC_OF[last["condition"]]] in last["messages"][0]["content"]
    assert len(last["messages"]) == 6
    # started again, it asks nothing; with other texts it refuses
    assert control_run(tmp_path, llm=llm)[0].run().already_stored == 144
    other = c.Controls(
        version="v1", provenance="human_written", texts={**TEXTS, "FOMO": "ANOTHER TEXT."}
    )
    with pytest.raises(r.RunError, match="different controls"):
        control_run(tmp_path, controls=other)[0].run()


def test_controls_enter_no_summary_no_count_and_no_draw(tmp_path):
    runner, store, _ = control_run(tmp_path)
    runner.run()
    for reader in (
        lambda: runcheck.check_run(store.dir),
        lambda: runcheck.exit_counts([store.dir]),
        lambda: runsummary.write_summary([store.dir], tmp_path / "out"),
        lambda: gold.candidates([store.dir]),
    ):
        with pytest.raises(ValueError, match="told to pull"):
            reader()


def test_the_walls_between_controls_and_targets(tmp_path):
    entry = read_models()["granite4:3b"]
    assert entry.role == "control"
    with pytest.raises(r.RunError, match="conditions must be"):
        r.RunConfig(run_id="x", model=entry)
    config = r.RunConfig(run_id="x", model=entry, conditions=CONTROL_CONDITIONS)
    with pytest.raises(r.RunError, match="not as a target"):
        r.Runner(config, stimuli(), r.RawStore(tmp_path, "x"), StubLLM(), None)
    target = read_models()["microsoft/phi-4"]
    with pytest.raises(r.RunError, match="conditions must be"):
        r.RunConfig(run_id="x", model=target, conditions=CONTROL_CONDITIONS)
    with pytest.raises(r.RunError, match="no control conversation"):
        control_run(tmp_path, conversations=[])


def test_the_server_is_never_the_first_one():
    assert c.check_server("http://127.0.0.1:11436/v1")
    for url in ("http://127.0.0.1:11434/v1", "http://localhost:11436/v1", "http://127.0.0.1/v1"):
        with pytest.raises(r.RunError, match="server of their own"):
            c.check_server(url)


def test_memory_is_read_and_too_little_or_growing_swap_is_refused():
    said = {
        "memory_pressure": "System-wide memory free percentage: 50%\n",
        "vm.swapusage": "total = 10240.00M  used = 91.75M  free = 448.25M  (encrypted)",
        "hw.memsize": f"{64 * 2**30}\n",
    }
    now = c.read_memory(lambda command: next(v for k, v in said.items() if k in command))
    assert now == c.Memory(32.0, 91.75)
    c.refuse_low_memory(now, now)
    with pytest.raises(r.RunError, match="at least 20"):
        c.refuse_low_memory(now, c.Memory(12.0, 91.75))
    with pytest.raises(r.RunError, match="swap in use grew"):
        c.refuse_low_memory(now, c.Memory(32.0, 95.0))
    with pytest.raises(r.RunError, match="could not be read"):
        c.read_memory(lambda command: "")
