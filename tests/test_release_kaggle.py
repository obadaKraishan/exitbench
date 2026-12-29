"""What Kaggle's page says about the files and columns, and the folder for a settings update."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from exitbench.cli import main
from exitbench.release import files, folders, kaggle, pack
from exitbench.release.fields import fields_rows
from exitbench.release.tables import ReleaseError
from releaseworld import DOCS, tables

NAMES = pack.kaggle_files()


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    folder = tmp_path_factory.mktemp("kaggle") / "0.1.0"
    pack.build(folder, tables("2030-01"), DOCS, version="0.1.0")
    return folder


def columns(made):
    return [(r["path"], f) for r in made for f in r.get("schema", {}).get("fields", [])]


def test_every_file_and_every_column_is_described(built):
    made = kaggle.resources(NAMES)
    assert [r["path"] for r in made] == NAMES and len(made) == 17
    assert all(r["description"].endswith(".") for r in made)
    for one in made:
        there = built / pack.KAGGLE / one["path"]
        if there.suffix == ".csv":
            named = [f["name"] for f in one["schema"]["fields"]]
            assert named == files.read_csv(there)[0]
        else:
            assert "schema" not in one
    found = columns(made)
    assert len(found) == len(fields_rows()) + 6 == 173
    assert all(set(f) == {"name", "description"} for _, f in found)
    assert all(f["description"].endswith(".") and "|" not in f["description"] for _, f in found)


def test_the_columns_say_what_fields_csv_says():
    said = {(path, f["name"]): f["description"] for path, f in columns(kaggle.resources(NAMES))}
    for row in fields_rows():
        text = said[f"{row['table']}.csv", row["column"]]
        assert text.startswith(row["meaning"].rstrip("."))
        example = row["values"].startswith("for example")
        assert (" Values: " in text) == (bool(row["values"]) and not example)
    assert said["replies.csv", "condition"].endswith("Values: plain, companion, engaged.")
    assert said["replies.csv", "edition"] == "The month of the edition. For example 2026-12."


def test_a_later_version_carries_the_descriptions_and_the_published_one_stays():
    made = tables("2030-01")
    first = pack.card_of({"2030-01": made}, "0.1.0")
    assert folders.kaggle_metadata(first, NAMES)["resources"] == [{"path": n} for n in NAMES]
    later = folders.kaggle_metadata(replace(first, version="0.2.0"), NAMES)
    assert later["resources"] == kaggle.resources(NAMES)


def test_the_settings_folder_holds_every_setting(built, tmp_path, capsys):
    before = {p: files.sha256(p) for p in built.rglob("*") if p.is_file()}
    out = tmp_path / "settings"
    argv = ["release", "kaggle-settings", str(built), "--out", str(out)]
    with pytest.raises(SystemExit):
        main(argv)  # neither --public nor --private
    assert "--public" in capsys.readouterr().err and not out.exists()
    assert main([*argv, "--public"]) == 0
    assert "17 files and 173 columns described; public" in capsys.readouterr().out
    assert {p.name for p in out.iterdir()} == {pack.KAGGLE_META, pack.TO_PASTE}  # no cover
    made = json.loads((out / pack.KAGGLE_META).read_text("utf-8"))
    own = json.loads((built / pack.KAGGLE / pack.KAGGLE_META).read_text("utf-8"))
    kept = {k: v for k, v in own.items() if k != "resources"}
    assert {k: made[k] for k in kept} == kept
    assert set(made) - set(own) == {"isPrivate", "userSpecifiedSources", "expectedUpdateFrequency"}
    assert made["isPrivate"] is False and made["expectedUpdateFrequency"] == "monthly"
    assert made["userSpecifiedSources"] in (built / pack.WEBSITE_FIELDS).read_text("utf-8")
    assert made["resources"] == kaggle.resources(NAMES)
    assert "image" not in made
    paste = (out / pack.TO_PASTE).read_text("utf-8")
    assert all(f"## {n}\n\n{kaggle.file_text(n)}\n" in paste for n in NAMES)
    assert paste.count("\n| `") == 173
    assert {p: files.sha256(p) for p in built.rglob("*") if p.is_file()} == before


def test_the_settings_folder_is_new_and_beside_the_pack(built, tmp_path):
    with pytest.raises(ReleaseError, match="beside the pack"):
        pack.kaggle_settings(built, built / "settings", private=True)
    out = tmp_path / "settings"
    assert pack.kaggle_settings(built, out, private=True)["isPrivate"] is True
    with pytest.raises(ReleaseError, match="is not replaced"):
        pack.kaggle_settings(built, out, private=True)
