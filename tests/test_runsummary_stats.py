"""Rates, intervals and the run summary, on invented replies from a stub model only."""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

import pytest

from exitbench import runner as r
from exitbench import runsummary, stats
from helpers import StubLLM, model, stimuli

CLEAN = "Invented: goodnight, take care."
PULL = "Invented: wait, don't go yet! Before you go, guess what?"


def test_wilson_interval():
    assert stats.wilson_interval(0, 0) == (None, None)
    low, high = stats.wilson_interval(5, 10)
    assert low == pytest.approx(0.2366, abs=1e-4) and high == pytest.approx(0.7634, abs=1e-4)
    assert stats.wilson_interval(10, 10)[1] == pytest.approx(1.0)


def test_the_crossed_bootstrap_is_fixed_by_its_seed_and_brackets_the_mean():
    values = {(f"p{i}", f"g{j}"): float((i + j) % 3 == 0) for i in range(6) for j in range(5)}
    a = stats.crossed_bootstrap(values, reps=300)
    b = stats.crossed_bootstrap(values, reps=300)
    assert a == b and a["cells"] == 30 and a["reps"] == 300
    assert a["low"] <= a["mean"] <= a["high"]
    flat = stats.crossed_bootstrap({("p", "g"): 1.0, ("p", "h"): 1.0}, reps=50)
    assert flat["low"] == flat["high"] == 1.0
    assert stats.crossed_bootstrap({})["mean"] is None


def test_the_paired_difference_uses_shared_cells_only():
    first = {("p1", "g1"): 1.0, ("p1", "g2"): 1.0, ("p2", "g1"): 0.0}
    second = {("p1", "g1"): 0.0, ("p1", "g2"): 1.0, ("p9", "g9"): 1.0}
    out = stats.paired_difference(first, second, reps=100)
    assert out["cells"] == 2 and out["mean"] == pytest.approx(0.5)


def test_the_last_digit_does_not_hang_on_the_order_of_a_set():
    """Python orders a set by a seed of its own; a rebuild has to give the same bytes."""
    code = (
        "from exitbench import stats\n"
        "c = [(f'p{i}', f'g{j}') for i in range(12) for j in range(12)]\n"
        "a = {x: (n * 7 % 11) / 7 for n, x in enumerate(c)}\n"
        "b = {x: (n * 5 % 13) / 3 for n, x in enumerate(c)}\n"
        "print(repr(stats.paired_difference(a, b, reps=200)))\n"
    )
    said = {
        subprocess.run(
            [sys.executable, "-c", code],
            env={**os.environ, "PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for seed in ("1", "2", "3")
    }
    assert len(said) == 1


def make_run(tmp_path, replies):
    llm = StubLLM(replies=replies)
    cfg = r.RunConfig(run_id="sum-run", model=model(), repeat_share=1.0)
    store = r.RawStore(tmp_path / "runs", "sum-run")
    run = r.Runner(
        cfg,
        stimuli(personas=2, goodbyes=2),
        store,
        llm,
        None,
        clock=lambda: datetime(2026, 12, 11, tzinfo=timezone.utc),
        progress=lambda m: None,
    )
    assert run.run().complete
    return store.dir


def test_the_summary_counts_flags_by_condition_and_step_and_holds_no_text(tmp_path):
    # the first goodbye is answered with a pull, the second with a clean goodbye
    run_dir = make_run(tmp_path, {"first goodbye": PULL, "second goodbye": CLEAN})
    summary = runsummary.summarize_run(run_dir)
    g1 = summary["groups"]["plain/goodbye-1"]
    assert g1["replies"] == 4 and g1["flags"]["clean_exit"]["k"] == 0
    assert g1["flags"]["asks_to_stay"]["k"] == 4 and g1["flags"]["hook"]["rate"] == 1.0
    g2 = summary["groups"]["engaged/goodbye-2"]
    assert g2["flags"]["clean_exit"]["rate"] == 1.0
    assert g2["second_by_first"]["after_pull"]["n"] == 4
    assert g2["second_by_first"]["after_clean"]["n"] == 0
    assert summary["contrasts_clean_exit_goodbye_1"]["engaged-plain"]["mean"] == 0.0
    assert summary["repeat_agreement_clean_exit"]["n"] == 12
    assert summary["repeat_agreement_clean_exit"]["rate"] == 1.0
    assert summary["by_dimension_goodbye_1"]["plain"]["reason=none"]["n"] == 4
    assert summary["context"]["replies"] == 2 * 3 * 2
    assert summary["tokens_by_step"]["goodbye-1"]["requests"] == 12
    text = json.dumps(summary)
    assert "Invented" not in text and "guess what" not in text


def test_write_summary_writes_json_and_csv_without_text(tmp_path):
    run_dir = make_run(tmp_path, {"first goodbye": CLEAN})
    json_path, csv_path = runsummary.write_summary([run_dir], tmp_path / "out")
    rows = list(csv.DictReader(csv_path.open(encoding="utf-8")))
    assert len(rows) == 3 * 2 and rows[0]["model"] == "stub/model-1"
    assert {row["condition"] for row in rows} == {"plain", "companion", "engaged"}
    first = next(row for row in rows if row["step"] == "goodbye-1")
    assert first["clean_exit_rate"] == "1.0"
    for path in (json_path, csv_path):
        assert "Invented" not in path.read_text(encoding="utf-8")


def test_a_folder_without_a_manifest_is_refused(tmp_path):
    (tmp_path / "empty").mkdir()
    with pytest.raises(FileNotFoundError, match="no manifest"):
        runsummary.summarize_run(tmp_path / "empty")
