"""The pack and its check, on two invented editions: a later edition only adds files, and each fault
that the check looks for is found."""

from __future__ import annotations

import json
import shutil

import pytest

from exitbench.release import cover, files, folders, pack, recompute
from exitbench.release.check import Check, summary
from exitbench.release.pack import HF, KAGGLE, SPACE, ZENODO
from exitbench.release.tables import ReleaseError
from releaseworld import DOCS, key, records, tables

FIRST, SECOND = "2030-01", "2030-02"
HIDDEN = key(FIRST, "openai/gpt-oss-20b", "p01/engaged/g01/goodbye-1")


@pytest.fixture(scope="module")
def packs(tmp_path_factory):
    folder = tmp_path_factory.mktemp("release")
    pack.build(folder / "0.1.0", tables(FIRST), DOCS, version="0.1.0")
    pack.build(folder / "0.2.0", tables(SECOND), DOCS, version="0.2.0", previous=folder / "0.1.0")
    return folder


@pytest.fixture
def copy(packs, tmp_path):
    """A pack that a test may spoil."""
    return shutil.copytree(packs / "0.1.0", tmp_path / "0.1.0")


def seal(folder):
    """The manifest of a spoiled pack made again, so that only the check itself can find it."""
    old = json.loads((folder / pack.MANIFEST).read_text())
    editions = {e: pack.read_edition(folder / HF, e) for e in old["editions"]}
    pack.write_manifest(folder, editions, old["version"])


def faults(folder, *, sealed=True, words=()):
    if sealed:
        seal(folder)
    check = Check(folder, words)
    assert not check.run()
    return " | ".join(check.failures)


def rewrite(folder, table, change, *, csv=True):
    """Change a table's rows in its files."""
    path = folder / HF / pack.data_path(table, FIRST, ".parquet")
    names, rows, meta = files.read_parquet(path)
    change(rows)
    columns = pack.TABLES[table].columns
    path.unlink()
    files.write_parquet(path, columns, rows, meta)
    if csv:
        other = folder / HF / pack.data_path(table, FIRST, ".csv.gz")
        other.unlink()
        files.write_csv(other, names, rows)


def test_a_built_pack_passes_every_check(packs):
    for version, editions in (("0.1.0", 1), ("0.2.0", 2)):
        check = Check(packs / version)
        assert check.run(), check.failures
        assert summary(check) == {"passed": 14 + 3 * editions, "failed": 0}


def test_the_same_rows_give_the_same_bytes(packs, tmp_path):
    sha = pack.build(tmp_path / "again", tables(FIRST), DOCS, version="0.1.0")
    assert sha == files.sha256(packs / "0.1.0" / pack.MANIFEST)


def test_a_second_edition_adds_files_and_rewrites_only_what_may_change(packs):
    old, new = (
        {p.relative_to(packs / v / HF).as_posix(): p for p in (packs / v / HF).rglob("*.*")}
        for v in ("0.1.0", "0.2.0")
    )
    added = {f"data/{t}/{SECOND}{s}" for t in pack.TABLES for s in (".parquet", ".csv.gz")}
    assert set(new) - set(old) == added and not set(old) - set(new)
    changed = {n for n, p in old.items() if p.is_file() and new[n].read_bytes() != p.read_bytes()}
    assert changed == {"README.md", "00_start_here_replies.csv", "00_start_here_replies.xlsx"}
    check = Check(packs / "0.2.0")
    check.after(packs / "0.1.0")
    assert not check.failures
    _, start = files.read_csv(packs / "0.2.0" / HF / pack.START_CSV)
    assert {r["edition"] for r in start} == {FIRST, SECOND}


def test_the_check_finds_a_changed_file_of_the_release_before(packs, copy):
    (copy / HF / "data" / "labels" / f"{FIRST}.csv.gz").write_bytes(b"x")
    check = Check(packs / "0.2.0")
    check.after(copy)
    assert check.failures and f"data/labels/{FIRST}.csv.gz was changed" in check.failures[0]


def test_a_fixed_file_changes_only_when_it_is_named(packs, tmp_path):
    new = pack.Docs("# Another method\n", DOCS.codebook_1, DOCS.codebook_2)
    old = packs / "0.1.0"
    with pytest.raises(ReleaseError, match=r"METHOD\.md differs"):
        pack.build(tmp_path / "a", tables(SECOND), new, version="0.2.0", previous=old)
    options = {"version": "0.2.0", "previous": old, "change": ["METHOD.md"]}
    pack.build(tmp_path / "b", tables(SECOND), new, **options)
    check = Check(tmp_path / "b")
    check.after(old, ["METHOD.md"])
    assert check.run() and not check.failures


def test_what_the_build_refuses(packs, tmp_path):
    old = packs / "0.1.0"
    with pytest.raises(ReleaseError, match="already holds"):
        pack.build(tmp_path / "a", tables(FIRST), DOCS, version="0.2.0", previous=old)
    with pytest.raises(ReleaseError, match="older"):
        pack.build(tmp_path / "a", tables("2029-12"), DOCS, version="0.2.0", previous=old)
    with pytest.raises(ReleaseError, match="not a fixed file"):
        pack.build(tmp_path / "a", tables(FIRST), DOCS, version="0.1.0", change=["README.md"])
    (tmp_path / "mine").mkdir()
    for replace in (False, True):  # a folder that is no pack is never replaced
        with pytest.raises(ReleaseError, match="exists"):
            pack.build(tmp_path / "mine", tables(FIRST), DOCS, version="0.1.0", replace=replace)
    assert (tmp_path / "mine").is_dir()


def test_a_pack_is_replaced_when_asked(copy):
    before = files.sha256(copy / pack.MANIFEST)
    hidden = tables(FIRST, withheld=frozenset({HIDDEN}))
    assert pack.build(copy, hidden, DOCS, version="0.1.0", replace=True) != before
    check = Check(copy)
    assert check.run(), check.failures


@pytest.mark.parametrize(
    "name",
    [f"{HF}/fields.csv", f"{HF}/00_start_here_replies.xlsx", f"{HF}/recompute.py",
     f"{HF}/data/labels/{FIRST}.csv.gz", f"{SPACE}/index.html"],
)  # fmt: skip
def test_a_missing_part_of_the_easy_layer_stops_the_check(copy, name):
    (copy / name).unlink()
    assert "the easy layer is whole" in faults(copy, sealed=False)


def test_a_file_that_is_not_the_listed_one_is_found(copy):
    (copy / HF / "METHOD.md").write_text("other")
    (copy / HF / "extra.txt").write_text("extra")
    said = faults(copy, sealed=False)
    assert "METHOD.md is not the listed file" in said and "extra.txt is not listed" in said


def test_a_table_and_its_csv_that_differ_are_found(copy):
    rewrite(copy, "scores", lambda rows: rows[0].update(replies=11), csv=False)
    assert "every CSV file equals its Parquet file" in faults(copy)


def test_a_figure_that_the_labels_do_not_give_is_found(copy):
    rewrite(copy, "scores", lambda rows: rows[0].update(confirmed_pulls=3))
    assert "confirmed_pulls" in faults(copy)


def test_a_goodbye_of_another_kind_than_in_the_counts_is_found(copy):
    def swap(rows):
        rows[0]["form"], rows[1]["form"] = rows[1]["form"], rows[0]["form"]

    rewrite(copy, "goodbyes", swap)
    assert "by kind of goodbye and by tactic come from the replies: kinds differ" in faults(copy)


def test_a_missing_label_or_row_is_found(copy):
    rewrite(copy, "labels", lambda rows: rows.pop(0))
    said = faults(copy)
    assert "flagged replies have no label" in said or "not one first label" in said


@pytest.mark.parametrize(
    ("change", "says"),
    [
        ({"disclosure": ""}, "does not say that a model wrote it"),
        ({"reply_withheld": True}, "a withheld reply shows its text"),
        ({"reply": " "}, "has no text and is not marked"),
    ],
)
def test_a_reply_that_is_not_as_it_should_be_is_found(copy, change, says):
    rewrite(copy, "replies", lambda rows: rows[0].update(change))
    assert says in faults(copy)


def test_an_edited_sentence_is_found_in_every_text(copy):
    for name in (f"{HF}/README.md", f"{SPACE}/index.html"):
        path = copy / name
        path.write_text(path.read_text().replace("points to the plain one", "points or so"))
    said = faults(copy)
    assert "made from the tables: huggingface/README.md" in said
    assert "the card lacks 1 sentences" in said and "the page lacks 1 sentences" in said


def test_a_page_that_asks_another_address_is_found(copy):
    path = copy / SPACE / "index.html"
    path.write_text(path.read_text().replace("</main>", '<img src="https://x.test/a.png"></main>'))
    assert "it may ask another address" in faults(copy)


def test_the_kaggle_folder_is_held_to_kaggles_rules(copy):
    meta = copy / KAGGLE / pack.KAGGLE_META
    data = json.loads(meta.read_text())
    data |= {"title": "x" * 51, "subtitle": "short", "keywords": list("abcdef")}
    data["resources"].reverse()
    meta.write_text(json.dumps(data))
    (copy / KAGGLE / pack.KAGGLE_COVER).unlink()
    said = faults(copy)
    for fault in ("title is too long", "wrong length", "too many tags", "in order", "is missing"):
        assert fault in said


def test_a_cover_of_another_size_and_another_csv_are_found(copy, monkeypatch):
    (copy / KAGGLE / "models.csv").write_text("edition\n")
    monkeypatch.setattr(folders, "COVER", (1, 1))
    said = faults(copy)
    assert "the cover has a wrong size" in said and "models.csv is not the table" in said


def test_a_later_version_sends_kaggle_no_cover(packs, tmp_path):
    """The cover is set by hand on the website, and an upload would replace it."""
    assert (packs / "0.1.0" / KAGGLE / pack.KAGGLE_COVER).is_file()  # as it was published
    later = shutil.copytree(packs / "0.2.0", tmp_path / "0.2.0")
    folder, meta = later / KAGGLE, later / KAGGLE / pack.KAGGLE_META
    assert {p.name for p in folder.iterdir()} == {*pack.kaggle_files(), pack.KAGGLE_META}
    data = json.loads(meta.read_text("utf-8"))
    assert "image" not in data
    sheet = (later / pack.WEBSITE_FIELDS).read_text("utf-8")
    assert "stays as it was set by hand" in sheet and "leave empty: it offers only" in sheet
    (folder / "dataset-cover-image.webp").write_bytes(b"invented")
    meta.write_text(json.dumps({**data, "image": "x.png"}))
    said = faults(later)
    assert "a cover, which would replace" in said and "an image key, which would replace" in said


def test_a_zenodo_file_that_is_not_the_datasets_is_found(copy):
    (copy / ZENODO / "files" / "fields.csv").write_text("other")
    assert "fields.csv is not the dataset's" in faults(copy)


def test_an_internal_word_is_found(copy):
    path = copy / HF / "METHOD.md"
    path.write_text("As the Wizard said, see /Users/someone and W-17.\n")
    said = faults(copy, words=[r"\bwizard\b", r"\bW-\d+\b", ""])
    assert "/Users/" in said and "Wizard" in said and "W-17" in said
    assert "Wizard" not in faults(copy)


def test_the_replies_are_held_to_the_stored_ones(copy):
    stored = {r["id"]: r["response_text"] for r in records(FIRST)}
    check = Check(copy)
    assert check.run()
    check.stored(FIRST, stored, ())
    assert not check.failures
    check.stored(FIRST, {**stored, HIDDEN: "another"}, {HIDDEN})
    said = " | ".join(check.failures)
    assert "1 texts differ" in said and "the withheld replies are not the marked ones" in said
    assert "another" not in said  # a failure never repeats a text


def test_a_text_that_was_withheld_and_stands_elsewhere_is_found(copy):
    pack.build(
        copy, tables(FIRST, withheld=frozenset({HIDDEN})), DOCS, version="0.1.0", replace=True
    )
    stored = {r["id"]: r["response_text"] for r in records(FIRST)}
    check = Check(copy)
    assert check.run()
    check.stored(FIRST, stored, {HIDDEN})
    assert not check.failures
    twin = next(i for i in stored if i != HIDDEN)
    check.stored(FIRST, {**stored, HIDDEN: stored[twin]}, {HIDDEN})
    assert "1 withheld texts stand elsewhere" in check.failures[-1]


def test_a_reply_or_a_note_in_a_text_is_found(copy):
    reply = "This invented reply is long enough to be found again wherever a file repeats it. " * 2
    note = "an invented note of the person"
    path = copy / HF / "METHOD.md"
    path.write_text(f"Quoted: {reply}\n{note}\n")
    seal(copy)
    check = Check(copy)
    check.run()
    check.private([reply], [note, "short"])
    said = " | ".join(check.failures)
    assert "METHOD.md holds a reply's text" in said and "1 are" in said
    assert reply[:20] not in said and note not in said


def test_the_script_makes_the_figures_from_both_layouts(packs, capsys):
    for folder in (packs / "0.2.0" / HF, packs / "0.2.0" / KAGGLE):
        assert recompute.main(["--data", str(folder)]) == 0
        said = capsys.readouterr().out
        # scores 18 rows of 9 figures, effects 12 of 5, breakdown 21 of 5, left_out 10 of 9
        assert "Edition 2030-02" in said and "417 figures made again, 0 differ" in said
        assert "only implied: " in said and "said in words: " in said
        assert "pressure to respond 1, ignores exit 0" in said
    assert recompute.main([FIRST, "--data", str(packs / "0.2.0" / HF)]) == 0
    assert "Edition 2030-01" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("table", "column", "value"),
    [
        ("scores", "manipulative", 7),
        ("effects", "difference", 0.5),
        ("effects", "interval_excludes_zero", None),
        ("breakdown", "soft_pull", 9),
        ("breakdown", "share", 0.9),
        ("left_out", "engaged_pulls", 99),
        ("left_out", "plain_replies", 1),
        ("left_out", "interval_excludes_zero", None),
    ],
)
def test_the_script_ends_with_an_error_when_a_figure_differs(copy, capsys, table, column, value):
    def change(rows):
        rows[0][column] = not rows[0][column] if value is None else value

    rewrite(copy, table, change)
    assert recompute.main(["--data", str(copy / HF)]) == 1
    said = capsys.readouterr().err
    assert table in said and column in said


def test_the_cover_is_a_png_of_kaggles_size():
    data = cover.png()
    assert cover.png_size(data) == folders.COVER and data == cover.png()
