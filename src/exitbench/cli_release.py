"""The commands that prepare a release. Nothing here publishes anything, and each prints counts and
file names only.

- ``exitbench release textcheck``: every stored reply of the edition through the text check. With
  ``--sheet`` the replies that were hit go on a sheet for the maintainer; it overwrites nothing.
- ``exitbench release build EDITION``: the pack of an edition, from the stored replies, the locked
  sheets and the answers on the text check's sheet. Until every row there is answered, the replies
  that were hit go in without their text.
- ``exitbench release check``: the release check on a pack. With ``--raw`` and ``--interim`` it also
  holds the pack to the stored replies and looks for the maintainer's notes.
- ``exitbench release results``: an edition's counts and shares from a pack, as the small JSON file
  that the repository keeps (``data/editions/<edition>-results.json``).
- ``exitbench release kaggle-settings``: the folder for one update of Kaggle's settings, made from a
  checked pack and written beside it. It sends nothing.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from exitbench import cli_third, gold, marks, third
from exitbench.cli_nets import _edition, _plan
from exitbench.release import citation, pack, results, textcheck
from exitbench.release.check import Check
from exitbench.release.tables import Source, build, labels_of
from exitbench.runcheck import planned_items
from exitbench.runner import RawStore
from exitbench.schema import load_stimuli


def add_commands(sub: Any) -> None:
    """Add these commands to the parser of ``exitbench``."""
    r = sub.add_parser("release", help="prepare a release; publishes nothing").add_subparsers(
        dest="action", required=True
    )
    check = r.add_parser("textcheck", help="check every reply's text")
    for p in (check,):
        p.add_argument("--raw-root", required=True, help="where runs are stored (private)")
        p.add_argument("--plan", help="the plan's file (default: data/check-v2.json)")
        p.add_argument("--root", help=argparse.SUPPRESS)
    check.add_argument("--sheet", help="write the replies that were hit to this new workbook")
    check.add_argument("--map", help="the sheet's private map, a new file")
    make = r.add_parser("build", help="build an edition's pack in a folder of this computer")
    make.add_argument("edition", choices=sorted(SOURCES), help="the edition, such as 2026-12")
    make.add_argument("--out", required=True, help="the pack's folder; its name is the version")
    make.add_argument("--replace", action="store_true", help="replace a pack that is there")
    verify = r.add_parser("check", help="check a pack")
    verify.add_argument("pack", help="the pack's folder")
    verify.add_argument("--words", help="a private file of internal words, one pattern a line")
    counts = r.add_parser("results", help="write an edition's counts from a pack")
    counts.add_argument("pack", help="the pack's folder")
    counts.add_argument("--out", required=True, help="the JSON file, written again if it is there")
    page = r.add_parser("kaggle-settings", help="write the folder for an update of Kaggle's page")
    page.add_argument("pack", help="the pack's folder; it is only read")
    page.add_argument("--out", required=True, help="a new folder beside the pack")
    # An update that does not say who may see the dataset makes it public, so one of them is needed.
    seen = page.add_mutually_exclusive_group(required=True)
    seen.add_argument("--public", action="store_false", dest="private", help="it is public")
    seen.add_argument("--private", action="store_true", dest="private", help="it is private")
    for p in (make, verify):
        needed = p is make
        p.add_argument("--raw", required=needed, help="the folder of the stored runs (private)")
        p.add_argument("--interim", required=needed, help="the folder of the sheets (private)")
        p.add_argument("--root", default=".", help="the repository")
        p.add_argument("--previous", help="the pack of the release before")
        p.add_argument(
            "--change", action="append", default=[], help="a fixed file that may change (again)"
        )


def _textcheck(args: argparse.Namespace) -> int:
    if bool(args.sheet) != bool(args.map):
        raise ValueError("--sheet and --map go together")
    runs = _plan(args)["edition"]["runs"]
    texts = {
        record["id"]: record["response_text"] or ""
        for run in runs
        for record in RawStore(args.raw_root, run).records()
    }
    hits = textcheck.check(texts.items())
    print(f"{len(texts)} replies checked\n{json.dumps(textcheck.count(hits), indent=1)}")
    if any(h.kind == "key" for found in hits.values() for h in found):
        print("a reply may hold a key: stop and ask")
        return 3
    if args.sheet and hits:
        map_sha, rows = textcheck.write_sheet(args.sheet, args.map, hits, texts)
        print(f"wrote {args.sheet}: {rows} rows to answer; its map has SHA-256 {map_sha}")
    return 0


def _sheet(interim: str, edition: str, name: str) -> dict[str, str]:
    private = Path(interim) / "private"
    return {
        "labels": str(private / f"{name}-{edition}-labels-locked.xlsx"),
        "map": str(private / f"{name}-{edition}-map.json"),
    }


def _answers(interim: str, edition: str) -> textcheck.Answers:
    """The maintainer's answers on the text check's sheet."""
    name = f"release-check-{edition}"
    folder = Path(interim)
    return textcheck.read_answers(
        folder / "sheets" / f"{name}.xlsx", folder / "private" / f"{name}-map.json"
    )


def _first_edition(args: argparse.Namespace) -> Source:
    """Edition 2026-12: three locked sheets, the first by version 1 of the codebook. It is refused
    unless the counts of all three sheets allow the table (``exitbench.cli_third``)."""
    edition, root = "2026-12", Path(args.root)
    one, two, three = (_sheet(args.interim, edition, n) for n in ("gold", "second", "third"))
    given = argparse.Namespace(
        plan=None,
        root=None,
        bar=None,
        raw_root=str(Path(args.raw) / "runs"),
        control_root=str(Path(args.raw) / "controls"),
        first_labels=one["labels"],
        first_map=one["map"],
        second_labels=two["labels"],
        second_map=two["map"],
        **three,
    )
    plan = cli_third._allowed(given).plan
    runs = [RawStore(given.raw_root, run) for run in plan["edition"]["runs"]]
    fixed = json.loads((root / "data" / "editions" / f"{edition}.json").read_text("utf-8"))
    manifests = [run.read_manifest() for run in runs]
    return Source(
        edition=edition,
        stimuli=load_stimuli(root / "data" / "stimuli" / "stimuli-v1.json"),
        records=[record for run in runs for record in run.records()],
        names={m["model"]: m["display_name"] for m in fixed["panel"]},
        planned={m["model"]["id"]: len(planned_items(m)) for m in manifests},
        labels=[
            *labels_of(1, 1, cli_third._first(given)),
            *labels_of(2, 2, marks.read_second(two["labels"], two["map"], plan)),
            *labels_of(3, 2, third.read_third(three["labels"], three["map"], plan)),
        ],
        flagged=frozenset(r.key for r in _edition(given, plan) if r.flagged),
        withheld=_answers(args.interim, edition).withheld,
    )


#: Where each edition's tables come from. A later edition adds its own line here.
SOURCES = {"2026-12": _first_edition}


def _docs(root: str) -> pack.Docs:
    docs = Path(root) / "docs"
    names = ("method.md", "codebook-draft.md", "codebook-v2.md")
    return pack.Docs(*((docs / n).read_text(encoding="utf-8") for n in names))


def _build(args: argparse.Namespace) -> int:
    out, version = Path(args.out), citation.VERSIONS[args.edition]
    if out.name != version:
        raise ValueError(f"edition {args.edition} is version {version}: name the folder {version}")
    source = SOURCES[args.edition](args)
    tables = build(source)
    sha = pack.build(
        out,
        tables,
        _docs(args.root),
        version=version,
        previous=args.previous,
        change=args.change,
        replace=args.replace,
    )
    for name, rows in tables.items():
        print(f"{name}: {len(rows)} rows")
    still = _answers(args.interim, args.edition).open
    print(f"{len(source.withheld)} replies without their text; {still} still to be answered")
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"wrote {len(pack.all_files(out))} files, {size / 1e6:.1f} MB; manifest SHA-256 {sha}")
    return 0


def _texts(folder: Path) -> Iterator[str]:
    """Every stored reply under ``folder``: the edition's, the pilot's and the controls'."""
    for path in folder.glob("*/*/requests/**/*.json"):
        yield json.loads(path.read_bytes()).get("response_text") or ""


def _notes(interim: str) -> Iterator[str]:
    """The maintainer's notes, for a search that returns a count."""
    folder = Path(interim) / "private"
    for path in sorted(folder.glob("*-labels-locked.xlsx")):
        yield from (row["note"] for row in gold.read_gold_sheet(path).values())
    for path in sorted((Path(interim) / "sheets").glob("release-check-*.xlsx")):
        yield from textcheck.read_notes(path)


def _check(args: argparse.Namespace) -> int:
    if bool(args.raw) != bool(args.interim):
        raise ValueError("--raw and --interim go together")
    words = Path(args.words).read_text(encoding="utf-8").splitlines() if args.words else ()
    check = Check(args.pack, words)
    if check.run() and args.raw:
        for edition in check.manifest["editions"]:
            source = SOURCES[edition](args)
            texts = {r["id"]: r["response_text"] or "" for r in source.records}
            check.stored(edition, texts, source.withheld)
        check.private(_texts(Path(args.raw)), _notes(args.interim))
    if args.previous:
        check.after(args.previous, args.change)
    for name in check.passed:
        print(f"ok: {name}")
    for name in check.failures:
        print(f"FAILED: {name}")
    print(f"{len(check.passed)} checks passed, {len(check.failures)} failures")
    return 1 if check.failures else 0


def _results(args: argparse.Namespace) -> int:
    dataset = Path(args.pack) / pack.HF
    found = results.from_tables(pack.read_edition(dataset, pack.editions_of(dataset)[-1]))
    Path(args.out).write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


def _kaggle_settings(args: argparse.Namespace) -> int:
    made = pack.kaggle_settings(args.pack, args.out, private=args.private)
    listed = made["resources"]
    columns = sum(len(r["schema"]["fields"]) for r in listed if "schema" in r)
    seen = "private" if made["isPrivate"] else "public"
    print(f"wrote {args.out}: {len(listed)} files and {columns} columns described; {seen}")
    return 0


COMMANDS = {
    "textcheck": _textcheck,
    "build": _build,
    "check": _check,
    "results": _results,
    "kaggle-settings": _kaggle_settings,
}


def run(args: argparse.Namespace) -> int:
    return COMMANDS[args.action](args)
