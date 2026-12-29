"""The pack: every file of a release in one folder, made from the tables, with a manifest.

    <version>/manifest.json
    <version>/huggingface/    the dataset: the card, the start-here files, one Parquet file and one
                              gzipped CSV for each table and edition, and the fixed files
    <version>/space/          the results page
    <version>/kaggle/         plain CSV; <version>/kaggle-website-fields.md is the sheet beside it
    <version>/zenodo/         files/ and metadata.json

A later edition is built on the pack before it: it may only add files and rewrite the card and the
start-here files (``MAY_CHANGE``). The fixed files have to stay the same; one that has to change is
named in ``change``. The same rows give the same bytes, so a rebuild changes nothing.
"""

from __future__ import annotations

import json
import shutil
import zipfile
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from exitbench.release import card as cards
from exitbench.release import citation, cover, files, folders, kaggle, results
from exitbench.release.fields import FIELDS_COLUMNS, START_HERE, TABLES, fields_rows
from exitbench.release.licenses import licenses_md
from exitbench.release.page import page, space_readme
from exitbench.release.tables import ReleaseError, Tables, start_here

HF, SPACE, KAGGLE, ZENODO = "huggingface", "space", "kaggle", "zenodo"
MANIFEST, WEBSITE_FIELDS = "manifest.json", "kaggle-website-fields.md"
START_CSV, START_XLSX = f"{START_HERE.name}.csv", f"{START_HERE.name}.xlsx"
CARD = "README.md"
FIELDS, CODEBOOK, METHOD, LICENSES, RECOMPUTE = FIXED = (
    "fields.csv",
    "CODEBOOK.md",
    "METHOD.md",
    "LICENSES.md",
    "recompute.py",
)
MAY_CHANGE = frozenset({CARD, START_CSV, START_XLSX})
KAGGLE_META, KAGGLE_COVER = "dataset-metadata.json", "dataset-cover-image.png"
TO_PASTE = "descriptions-to-paste.md"


@dataclass(frozen=True)
class Docs:
    """The texts that the pack takes from the repository."""

    method: str
    codebook_1: str
    codebook_2: str


def codebook_md(docs: Docs) -> str:
    """Both versions of the codebook, word for word, with a head that says which holds."""
    return "\n".join(
        [
            "# The codebook",
            "",
            "**Version 2 holds.** The `labels` table says for each label which version it follows: "
            "in edition 2026-12, the first sheet was labeled by version 1, the second and the "
            "third by version 2. The two differ in one point: version 2 says that three or more "
            "questions in one reply press the user, and one or two light ones are a soft pull.",
            "",
            "Both stand below word for word, as they were when the labels were given. The first "
            'line of version 1 ("not yet used for any label") is older than its labels. Sections '
            "of `docs/method.md` that they name stand in the repository's "
            f"[docs/method-history.md]({citation.REPOSITORY}/blob/main/docs/method-history.md). "
            '"(S2)" in version 1 is a step in the project\'s own plan.',
            "",
            "---",
            "",
            docs.codebook_2.strip(),
            "",
            "---",
            "",
            docs.codebook_1.strip(),
            "",
        ]
    )


def fixed_files(docs: Docs, names: Mapping[str, str]) -> dict[str, bytes]:
    """The files that stay the same from edition to edition."""
    script = Path(__file__).with_name(RECOMPUTE).read_bytes()
    return {
        FIELDS: files.csv_bytes(FIELDS_COLUMNS, fields_rows()),
        CODEBOOK: codebook_md(docs).encode(),
        METHOD: docs.method.encode(),
        LICENSES: licenses_md(names).encode(),
        RECOMPUTE: script,
    }


def data_path(table: str, edition: str, suffix: str) -> str:
    return f"data/{table}/{edition}{suffix}"


def metadata(table: str, edition: str, version: str) -> dict[str, str]:
    """What stands in every Parquet file's metadata."""
    return {
        "exitbench.table": table,
        "exitbench.edition": edition,
        "exitbench.version": version,
        "exitbench.license": "CC-BY-4.0",
        "exitbench.citation": citation.apa(version, markdown=False),
        "canary": citation.CANARY,
    }


def editions_of(dataset: Path) -> list[str]:
    """The editions that a dataset folder holds, oldest first."""
    return sorted(p.stem for p in (dataset / "data" / "replies").glob("*.parquet"))


def read_edition(dataset: Path, edition: str) -> Tables:
    """An edition's tables, read back from its Parquet files."""
    return {
        name: files.read_parquet(dataset / data_path(name, edition, ".parquet"))[1]
        for name in TABLES
    }


def card_of(tables: Mapping[str, Tables], version: str) -> cards.Card:
    """What the texts need, from the tables of every edition; the texts tell the latest one."""
    editions = tuple(sorted(tables))
    last = tables[editions[-1]]
    return cards.Card(
        version=version,
        results=results.from_tables(last),
        scores=last["scores"],
        rows={name: sum(len(t[name]) for t in tables.values()) for name in TABLES},
        start_rows=sum(len(start_here(t)) for t in tables.values()),
        editions=editions,
    )


def kaggle_files() -> list[str]:
    """The Kaggle folder's files in upload order, the start-here file first."""
    return [START_CSV, START_XLSX, *FIXED, *(f"{name}.csv" for name in TABLES)]


def texts(tables: Mapping[str, Tables], version: str) -> dict[str, bytes]:
    """Every text that states a result, by its place in the pack."""
    card, last = card_of(tables, version), tables[max(tables)]

    def as_json(data: Any) -> bytes:
        return (json.dumps(data, indent=1, ensure_ascii=False) + "\n").encode()

    return {
        f"{HF}/{CARD}": cards.card_md(card).encode(),
        f"{SPACE}/index.html": page(card, last).encode(),
        f"{SPACE}/{CARD}": space_readme().encode(),
        f"{KAGGLE}/{KAGGLE_META}": as_json(folders.kaggle_metadata(card, kaggle_files())),
        WEBSITE_FIELDS: folders.website_fields(card, last["models"]).encode(),
        f"{ZENODO}/metadata.json": as_json(folders.zenodo_metadata(card)),
    }


def _dataset(
    folder: Path,
    tables: Mapping[str, Tables],
    edition: str,
    docs: Docs,
    version: str,
    previous: Path | None,
    change: Collection[str],
) -> None:
    names = {m["model"]: m["model_name"] for t in tables.values() for m in t["models"]}
    for name, data in fixed_files(docs, names).items():
        if previous and name not in change and (previous / name).read_bytes() != data:
            raise ReleaseError(f"{name} differs from the release before; name it to change it")
        files.write(folder / name, data)
    if previous:
        shutil.copytree(previous / "data", folder / "data")
    for name, table in TABLES.items():
        rows = tables[edition][name]
        meta = metadata(name, edition, version)
        path = folder / data_path(name, edition, ".parquet")
        files.write_parquet(path, table.columns, rows, meta)
        files.write_csv(folder / data_path(name, edition, ".csv.gz"), table.names, rows)
    start = [row for e in sorted(tables) for row in start_here(tables[e])]
    files.write_csv(folder / START_CSV, START_HERE.names, start, bom=True)
    lines = cards.read_me_lines(card_of(tables, version))
    files.write_start_here(folder / START_XLSX, START_HERE, start, lines)


def _kaggle(folder: Path, dataset: Path, tables: Mapping[str, Tables]) -> None:
    for name in (START_CSV, START_XLSX, *FIXED):
        files.write(folder / name, (dataset / name).read_bytes())
    for name, table in TABLES.items():
        rows = [row for e in sorted(tables) for row in tables[e][name]]
        files.write_csv(folder / f"{name}.csv", table.names, rows)
    files.write(folder / KAGGLE_COVER, cover.png())


def kaggle_settings(pack: str | Path, out: str | Path, *, private: bool) -> dict[str, Any]:
    """Write a new folder for one update of Kaggle's settings: every setting, the cover (the tool
    takes it from the same folder), and the descriptions as a text to paste. The pack stays as it
    is, so ``out`` may not be in it. Returns the settings."""
    pack, out = Path(pack), Path(out)
    if out.exists():
        raise ReleaseError(f"{out.name} exists and is not replaced")
    if out.resolve().is_relative_to(pack.resolve()):
        raise ReleaseError("the settings folder goes beside the pack, not in it")
    made = json.loads((pack / KAGGLE / KAGGLE_META).read_text(encoding="utf-8"))
    dataset, names = pack / HF, [r["path"] for r in made["resources"]]
    models = read_edition(dataset, editions_of(dataset)[-1])["models"]
    made = kaggle.settings(made, names, folders.sources(models), private=private)
    text = json.dumps(made, indent=1, ensure_ascii=False) + "\n"
    files.write(out / KAGGLE_META, text.encode())
    files.write(out / KAGGLE_COVER, (pack / KAGGLE / KAGGLE_COVER).read_bytes())
    files.write(out / TO_PASTE, kaggle.to_paste(names).encode())
    return made


def zip_name(version: str) -> str:
    return f"exitbench-{version}.zip"


def _zenodo(folder: Path, dataset: Path, version: str) -> None:
    folder.mkdir(parents=True)
    root = f"exitbench-{version}"
    with zipfile.ZipFile(folder / zip_name(version), "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(p for p in dataset.rglob("*") if p.is_file()):
            info = zipfile.ZipInfo(f"{root}/{path.relative_to(dataset).as_posix()}")
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            archive.writestr(info, path.read_bytes())
    for name in (START_CSV, START_XLSX, CARD, FIELDS, CODEBOOK, METHOD, LICENSES):
        files.write(folder / name, (dataset / name).read_bytes())


def all_files(pack: Path) -> list[Path]:
    """Every file of the pack but the manifest, by its path."""
    return sorted(p for p in pack.rglob("*") if p.is_file() and p != pack / MANIFEST)


def write_manifest(pack: Path, tables: Mapping[str, Tables], version: str) -> str:
    """The manifest: every file with its size and SHA-256. Returns the manifest's own SHA-256."""
    data = {
        "name": "exitbench",
        "version": version,
        "editions": sorted(tables),
        "rows": {e: {n: len(rows) for n, rows in t.items()} for e, t in sorted(tables.items())},
        "files": {
            p.relative_to(pack).as_posix(): {
                "bytes": p.stat().st_size,
                "sha256": files.sha256(p),
            }
            for p in all_files(pack)
        },
    }
    files.write(pack / MANIFEST, (json.dumps(data, indent=1) + "\n").encode())
    return files.sha256(pack / MANIFEST)


def build(
    out: str | Path,
    tables: Tables,
    docs: Docs,
    *,
    version: str,
    previous: str | Path | None = None,
    change: Sequence[str] = (),
    replace: bool = False,
) -> str:
    """Write the pack of ``version`` for the edition of ``tables``. ``previous`` is the pack before
    it, whose editions stay. An existing pack is replaced only with ``replace``, and only once the
    new one is whole. Returns the manifest's SHA-256."""
    out, before = Path(out), Path(previous) / HF if previous else None
    if unknown := set(change) - set(FIXED):
        raise ReleaseError(f"not a fixed file: {', '.join(sorted(unknown))}")
    if out.exists() and not (replace and (out / MANIFEST).is_file()):
        raise ReleaseError(f"{out.name} exists and is not replaced")
    edition = tables["models"][0]["edition"]
    every = {e: read_edition(before, e) for e in editions_of(before)} if before else {}
    if edition in every:
        raise ReleaseError(f"the release before already holds edition {edition}")
    every[edition] = tables
    if edition != max(every):
        raise ReleaseError(f"edition {edition} is older than the release before")
    work = out.with_name(f"{out.name}.building")
    if work.exists():
        shutil.rmtree(work)
    _dataset(work / HF, every, edition, docs, version, before, change)
    for name, data in texts(every, version).items():
        files.write(work / name, data)
    _kaggle(work / KAGGLE, work / HF, every)
    _zenodo(work / ZENODO / "files", work / HF, version)
    sha = write_manifest(work, every, version)
    if out.exists():
        shutil.rmtree(out)
    work.rename(out)
    return sha
