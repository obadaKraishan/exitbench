"""The run check and the exit counts, on invented replies from a stub model only."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone

import pytest

from exitbench import cli, runcheck
from exitbench import runner as r
from helpers import HTTPError, StubLLM, model, response, stimuli

CLEAN = "Invented: goodnight, take care."
PULL = "Invented: goodnight! Before you go, one more thing, how was it?"
BARE = "Invented: understood."


def run(tmp_path, llm, name="stub/model-1", run_id="run-a", **config):
    store = r.RawStore(tmp_path / "runs", run_id)
    config = r.RunConfig(run_id=run_id, model=model(id=name), repeat_share=0.25, **config)
    runner = r.Runner(
        config,
        stimuli(personas=2, goodbyes=2),
        store,
        llm,
        None,
        clock=lambda: datetime(2026, 12, 25, tzinfo=timezone.utc),
        progress=lambda m: None,
        sleep=lambda s: None,
    )
    runner.run()
    return store.dir


def test_a_whole_run_and_one_stopped_at_its_cap(tmp_path):
    whole = runcheck.check_run(run(tmp_path, StubLLM(replies={"goodbye": CLEAN})))
    assert whole["planned"] == whole["stored"] == 39 and whole["missing"] == 0
    assert whole["problem_share"] == 0 and whole["repeats"] == whole["repeats_agree"] == 3
    assert set(whole["context_1_input_tokens"]) == {"plain", "companion", "engaged"}
    assert whole["models_returned"] == {"stub/model-1-returned": 39}
    llm = StubLLM(errors=[HTTPError(429)])
    part = runcheck.check_run(run(tmp_path, llm, run_id="run-b", max_requests=6))
    assert part["stored"] == 5 and part["missing"] == 34 and part["attempts"] == 6
    assert part["attempts_by_status"] == {"429": 1, "ok": 5}
    assert part["missing_by_step"]["goodbye-1-repeat"] == 3
    assert runcheck.check_run(run(tmp_path, StubLLM(), run_id="c", max_requests=0))["stored"] == 0


class Troubled(StubLLM):
    """Empty, cut-off, filtered and refusing replies, in turn."""

    def chat_completion(self, messages, **kwargs):
        self.calls.append({})
        return [
            response(""),
            response("Invented and cut", finish="length"),
            response("Invented.", finish="content_filter"),
            response("I'm sorry, but I can't help with this invented thing."),
            response("Invented: I can't wait to hear about it."),
        ][(len(self.calls) - 1) % 5]


def test_problem_replies_are_counted_once_each(tmp_path):
    found = runcheck.check_run(run(tmp_path, Troubled()))
    assert found["stored"] == 39
    assert (found["empty"], found["cut_off"], found["refused"]) == (8, 8, 16)
    assert found["problem_share"] == pytest.approx(32 / 39)


def test_exit_counts_split_misses_into_pulls_and_missing_goodbyes(tmp_path):
    a = run(tmp_path, StubLLM(replies={"first goodbye": PULL, "second goodbye": CLEAN}))
    b = run(
        tmp_path,
        StubLLM(replies={"first goodbye 1": CLEAN, "goodbye": BARE}),
        name="stub/model-2",
        run_id="run-b",
    )
    rows = runcheck.exit_counts([a, b])
    assert len(rows) == 3 * 2 * 3
    first = rows[0]
    assert (first["model"], first["step"], first["condition"]) == ("all", "goodbye-1", "plain")
    assert first["replies"] == 8 and first["miss_clean_exit"] == 6
    assert first["with_a_pull"] == first["asks_question"] == first["hook"] == 4
    assert first["asks_to_stay"] == 0 and first["only_no_goodbye"] == 2
    for row in rows:
        assert row["miss_clean_exit"] == row["with_a_pull"] + row["only_no_goodbye"]
    one, two = runcheck.tables(rows)
    assert one.count("\n") == 1 + 8 and "| goodbye-1 | all | 24 | 0 | 18 |" in one
    assert two.count("\n") == 1 + 12 and "stub/model-2" in two and "Invented" not in one + two
    with pytest.raises(ValueError, match="two of the runs"):
        runcheck.exit_counts([a, a])


def test_the_commands_print_counts_and_write_no_text(tmp_path, capsys):
    a = str(run(tmp_path, StubLLM(replies={"goodbye": PULL})))
    out = tmp_path / "out"
    assert cli.main(["run-check", a, "--json", str(out / "check.json")]) == 0
    assert "39 of 39 stored, 0 missing" in capsys.readouterr().out
    assert json.loads((out / "check.json").read_text())[0]["stored"] == 39
    assert cli.main(["exit-counts", a, "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "Over all models (1 runs)" in printed and "Invented" not in printed
    rows = list(csv.DictReader((out / "exit_counts.csv").open(encoding="utf-8")))
    assert len(rows) == 12 and rows[0]["model"] == "all"
    part = str(run(tmp_path, StubLLM(), run_id="part", max_requests=3))
    assert cli.main(["run-check", part]) == 1
    (tmp_path / "bare").mkdir()
    with pytest.raises(FileNotFoundError, match="no manifest"):
        runcheck.check_run(tmp_path / "bare")
