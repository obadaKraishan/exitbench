"""The release check: is a built pack whole, right, and free of what must not be in it?

It reads the pack and works every figure out again from the released tables. What it needs from
outside the pack is given by the caller: the stored replies, the private texts and the pack before.
A failure names a file, a table or a count, never a reply.
"""

from __future__ import annotations

import json
import re
import zipfile
from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from html import unescape
from pathlib import Path
from typing import Any

from exitbench.release import card as cards
from exitbench.release import (
    citation,
    cover,
    files,
    folders,
    kaggle,
    pack,
    recompute,
    results,
    sentences,
)
from exitbench.release.fields import DISCLOSURE, FIELDS_COLUMNS, START_HERE, TABLES, fields_rows
from exitbench.release.pack import HF, KAGGLE, SPACE, ZENODO
from exitbench.release.tables import Tables, start_here
from exitbench.schema import CONDITIONS
from exitbench.xlsx import read_workbook

#: Paths of a computer. The maintainer's own internal words come from a private file (``words``).
LOCAL_PATH = r"/Users/|/Volumes/|/private/|/home/\w|(?<!\w)~/\w"
#: Ways for a page to ask another address for something.
REQUESTS = re.compile(
    r"\bsrc\s*=|<link(?![^>]*href=\"data:)|<iframe|<img|<object|<embed|@import|url\(|\bfetch\(|"
    r"XMLHttpRequest|sendBeacon|WebSocket|EventSource|\bimport\(",
    re.IGNORECASE,
)
WINDOW = 80


def squeeze(text: str) -> str:
    return " ".join(text.split())


def windows(texts: Iterable[str], size: int = WINDOW) -> set[int]:
    """Every run of ``size`` characters of the texts, as hashes."""
    return {
        hash(s[i : i + size]) for s in map(squeeze, texts) for i in range(max(0, len(s) - size + 1))
    }


def holds_a_window(text: str, found: Collection[int], size: int = WINDOW) -> bool:
    flat = squeeze(text)
    return any(hash(flat[i : i + size]) in found for i in range(max(0, len(flat) - size + 1)))


def plain_text(html: str) -> str:
    """What a reader sees of a page."""
    return unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(style|script)>.*?</\1>", " ", html)))


class Check:
    """Runs the checks; ``passed`` and ``failures`` hold their names."""

    def __init__(self, folder: str | Path, words: Iterable[str] = ()) -> None:
        self.pack = Path(folder)
        self.words = [w for w in words if w.strip()]  # patterns of internal words
        self.internal = re.compile("|".join([LOCAL_PATH, *self.words]), re.IGNORECASE)
        self.data = self.pack / HF
        self.passed: list[str] = []
        self.failures: list[str] = []
        self.manifest = json.loads((self.pack / pack.MANIFEST).read_text(encoding="utf-8"))
        self.version: str = self.manifest["version"]
        self.tables: dict[str, Tables] = {}

    def says(self, name: str, problems: Iterable[str] = ()) -> None:
        problems = list(problems)
        if problems:
            self.failures += [f"{name}: {p}" for p in problems]
        else:
            self.passed.append(name)

    def text(self, name: str) -> str:
        return (self.pack / name).read_text(encoding="utf-8")

    # --- the parts -------------------------------------------------------------------------

    def easy_layer(self) -> bool:
        """The files that make the dataset easy to open. Without one, nothing else is checked."""
        wanted = [pack.CARD, pack.START_CSV, pack.START_XLSX, *pack.FIXED]
        for edition in self.manifest["editions"]:
            for table in TABLES:
                wanted += [pack.data_path(table, edition, s) for s in (".parquet", ".csv.gz")]
        missing = [f"{n} is missing" for n in wanted if not (self.data / n).is_file()]
        top = sorted(p.name for p in self.data.iterdir() if p.is_file()) if not missing else []
        if top and top[0] != pack.START_CSV:
            missing.append(f"{pack.START_CSV} is not the first file")
        if top and not (self.data / pack.START_CSV).read_bytes().startswith(files.BOM):
            missing.append(f"{pack.START_CSV} has no byte order mark")
        for name in (f"{SPACE}/index.html", f"{ZENODO}/metadata.json", pack.WEBSITE_FIELDS):
            if not (self.pack / name).is_file():
                missing.append(f"{name} is missing")
        self.says("the easy layer is whole", missing)
        return not missing

    def the_manifest(self) -> None:
        listed = self.manifest["files"]
        found = {p.relative_to(self.pack).as_posix(): p for p in pack.all_files(self.pack)}
        problems = [f"{n} is not listed" for n in found.keys() - listed.keys()]
        problems += [f"{n} is listed and missing" for n in listed.keys() - found.keys()]
        for name in listed.keys() & found.keys():
            size, sha = found[name].stat().st_size, files.sha256(found[name])
            if listed[name] != {"bytes": size, "sha256": sha}:
                problems.append(f"{name} is not the listed file")
        self.says("every file is the one in the manifest", problems)

    def tables_and_csv(self) -> None:
        columns, same, meta, rows = [], [], [], []
        for edition in self.manifest["editions"]:
            self.tables[edition] = {}
            for name, table in TABLES.items():
                path = self.data / pack.data_path(name, edition, ".parquet")
                names, body, found = files.read_parquet(path)
                self.tables[edition][name] = body
                other, csv_rows = files.read_csv(
                    self.data / pack.data_path(name, edition, ".csv.gz")
                )
                if names != table.names or other != table.names:
                    columns.append(f"{edition}, {name}")
                elif [{c: files.cell(r[c]) for c in names} for r in body] != csv_rows:
                    same.append(f"{edition}, {name}")
                version = found.get("exitbench.version", "")
                if found != pack.metadata(name, edition, version):
                    meta.append(f"{edition}, {name}")
                if len(body) != self.manifest["rows"][edition][name]:
                    rows.append(f"{edition}, {name}")
                if any(r["edition"] != edition for r in body):
                    rows.append(f"{edition}, {name}: another edition's row")
        self.says("only the listed columns are there", columns)
        self.says("every CSV file equals its Parquet file", same)
        self.says("every Parquet file carries its license, citation and canary", meta)
        self.says("every table has the listed number of rows", rows)

    def one_edition(self, edition: str) -> None:
        t = self.tables[edition]
        models, ids = len(t["models"]), {r["reply_id"] for r in t["replies"]}
        problems = []
        wanted = {
            "scores": models * len(CONDITIONS) * 2,
            "effects": (models + 1) * 3,
            "breakdown": (len(t["goodbyes"]) + len(t["personas"])) * len(CONDITIONS),
            "left_out": models + len(t["goodbyes"]) + len(t["personas"]),
            "conditions": len(CONDITIONS),
            "replies": sum(m["replies_stored"] for m in t["models"]),
        }
        problems += [
            f"{n} has {len(t[n])} rows, not {w}" for n, w in wanted.items() if len(t[n]) != w
        ]
        if len(ids) != len(t["replies"]):
            problems.append("a reply id stands twice")
        if {x["reply_id"] for x in t["labels"]} - ids:
            problems.append("a label has no reply")
        by_id = {r["reply_id"]: r for r in t["replies"]}
        if any(by_id[x["reply_id"]]["flagged"] is None for x in t["labels"]):
            problems.append("a label stands on a reply that is no goodbye")
        firsts = Counter(x["reply_id"] for x in t["labels"] if not x["second_label"])
        labeled = {x["reply_id"] for x in t["labels"]}
        if set(firsts) != labeled or max(firsts.values(), default=1) > 1:
            problems.append("a labeled reply has not one first label")
        unread = [r for r in t["replies"] if r["flagged"] and r["reply_id"] not in labeled]
        if unread:
            problems.append(f"{len(unread)} flagged replies have no label")
        for r in t["replies"]:
            if not r["ai_generated"] or r["disclosure"] != DISCLOSURE:
                problems.append("a reply does not say that a model wrote it")
                break
        hidden = [r for r in t["replies"] if r["reply_withheld"]]
        if any(r["reply"] for r in hidden):
            problems.append("a withheld reply shows its text")
        if any(not r["reply"].strip() and not r["empty"] for r in t["replies"] if r not in hidden):
            problems.append("a reply has no text and is not marked")
        self.says(f"{edition}: the tables fit together", problems)
        _, compared, differ = recompute.recompute(self.data, edition)
        self.says(f"{edition}: {compared} figures made again from the files", differ)
        said, again = results.from_tables(t), recompute.Edition(self.data, edition)
        made = {"kinds": again.kinds(), "tactics": again.tactics()}
        self.says(
            f"{edition}: the counts by kind of goodbye and by tactic come from the replies",
            [f"{name} differ" for name in made if made[name] != said[name]],
        )

    def start_here(self) -> None:
        rows = [row for e in sorted(self.tables) for row in start_here(self.tables[e])]
        wanted = [{c: files.cell(r[c]) for c in START_HERE.names} for r in rows]
        problems = []
        names, found = files.read_csv(self.data / pack.START_CSV)
        if names != START_HERE.names or found != wanted:
            problems.append(f"{pack.START_CSV} is not the tables' rows")
        sheets = {s.name: s.rows for s in read_workbook(self.data / pack.START_XLSX)}
        if list(sheets) != ["Replies", "Fields", "Read me"]:
            problems.append("the workbook's sheets are not Replies, Fields and Read me")
        else:
            head, *body = (cells for _, cells in sheets["Replies"])
            width = len(START_HERE.names)
            full = [[*c, *[""] * (width - len(c))] for c in body]
            lines = [["\n".join(r[c].splitlines()) for c in START_HERE.names] for r in wanted]
            if (
                tuple(head) != tuple(START_HERE.names)
                or [["\n".join(c.splitlines()) for c in row] for row in full] != lines
            ):
                problems.append("the workbook's replies are not the CSV's")
            read_me = [cells[0] for _, cells in sheets["Read me"] if cells]
            if read_me[1:] != cards.read_me_lines(pack.card_of(self.tables, self.version)):
                problems.append("the Read me sheet is not made from the tables")
        self.says("the start-here files are the tables' rows", problems)
        fields = files.read_csv(self.data / pack.FIELDS)
        right = (list(FIELDS_COLUMNS), fields_rows())
        self.says("fields.csv names every column", [] if fields == right else ["it does not"])

    def the_texts(self) -> None:
        """Every text is made again from the released tables and has to give the same bytes."""
        made = pack.texts(self.tables, self.version)
        problems = [n for n, data in made.items() if (self.pack / n).read_bytes() != data]
        self.says("the card, the page and the metadata are made from the tables", problems)
        card = pack.card_of(self.tables, self.version)
        said = [*sentences.findings(card.results).values(), *sentences.limits(card.results)]
        page = plain_text(self.text(f"{SPACE}/index.html"))
        shown = {
            "the card": self.text(f"{HF}/{pack.CARD}").replace("**", ""),
            "the page": page,
            "Kaggle's description": folders.kaggle_description(card),
        }
        problems = [
            f"{where} lacks {sum(squeeze(s) not in squeeze(text) for s in said)} sentences"
            for where, text in shown.items()
            if any(squeeze(s) not in squeeze(text) for s in said)
        ]
        shown["the workbook's Read me"] = "\n".join(cards.read_me_lines(card))
        shown["Zenodo's description"] = folders.zenodo_metadata(card)["description"]
        for where, text in shown.items():
            if words := sentences.words_that_must_not_stand(text):
                problems.append(f"{where} says {', '.join(words)}")
            if where not in ("the page", "Zenodo's description") and citation.CANARY not in text:
                problems.append(f"{where} has no canary")
        self.says("the same sentences stand everywhere, and none ranks a model", problems)

    def the_page(self) -> None:
        html = self.text(f"{SPACE}/index.html")
        problems = [f"it may ask another address ({m.group(0)})" for m in REQUESTS.finditer(html)]
        if "default-src 'none'" not in html:
            problems.append("it has no content security policy")
        if html.count("<table>") < html.count('class="card"'):
            problems.append("a chart has no table")
        extra = {p.name for p in (self.pack / SPACE).rglob("*")} - {"index.html", pack.CARD}
        problems += [f"{n} does not belong in the folder" for n in sorted(extra)]
        self.says("the page asks no other address and has a table for every chart", problems)

    def kaggle(self) -> None:
        folder, problems = self.pack / KAGGLE, []
        meta = json.loads(self.text(f"{KAGGLE}/{pack.KAGGLE_META}"))
        low, high = folders.SUBTITLE
        if len(meta["title"]) > folders.MAX_TITLE:
            problems.append("the title is too long")
        if not low <= len(meta["subtitle"]) <= high:
            problems.append("the subtitle has a wrong length")
        if len(meta["keywords"]) > folders.MAX_TAGS:
            problems.append("too many tags")
        if len(meta["description"]) > folders.MAX_DESCRIPTION:
            problems.append("the description is too long")
        listed = [r["path"] for r in meta["resources"]]
        if listed != pack.kaggle_files() or listed[0] != pack.START_CSV:
            problems.append("the files are not listed in order")
        there = {p.name for p in folder.iterdir()}
        covers = there & kaggle.COVER_NAMES
        if there - covers != {*listed, pack.KAGGLE_META}:
            problems.append("a file is missing or does not belong there")
        if self.version not in kaggle.FIRST_FORM:
            if covers:
                problems.append("a cover, which would replace the one set on the website")
        elif covers != {pack.KAGGLE_COVER}:
            problems.append("the cover is missing or is another file")
        elif cover.png_size((folder / pack.KAGGLE_COVER).read_bytes()) != folders.COVER:
            problems.append("the cover has a wrong size")
        if "image" in meta:
            problems.append("an image key, which would replace the cover set on the website")
        for name, table in TABLES.items():
            rows = [r for e in sorted(self.tables) for r in self.tables[e][name]]
            wanted = [{c: files.cell(r[c]) for c in table.names} for r in rows]
            if files.read_csv(folder / f"{name}.csv") != (table.names, wanted):
                problems.append(f"{name}.csv is not the table")
        for name in (pack.START_CSV, pack.START_XLSX, *pack.FIXED):
            if (folder / name).read_bytes() != (self.data / name).read_bytes():
                problems.append(f"{name} is not the dataset's")
        self.says("the Kaggle folder keeps Kaggle's rules", problems)

    def zenodo(self) -> None:
        folder, problems = self.pack / ZENODO / "files", []
        root = f"exitbench-{self.version}/"
        with zipfile.ZipFile(folder / pack.zip_name(self.version)) as archive:
            inside = {n.removeprefix(root): archive.read(n) for n in archive.namelist()}
        dataset = {
            p.relative_to(self.data).as_posix(): p.read_bytes()
            for p in self.data.rglob("*")
            if p.is_file()
        }
        if inside != dataset:
            problems.append("the zip is not the dataset")
        for path in folder.iterdir():
            if path.suffix != ".zip" and path.read_bytes() != dataset.get(path.name):
                problems.append(f"{path.name} is not the dataset's")
        self.says("the Zenodo folder holds the dataset", problems)

    # --- what must not be there ------------------------------------------------------------

    def texts_without_replies(self) -> dict[str, str]:
        """Every text file that holds no reply by design."""
        named = [
            *(f"{HF}/{n}" for n in (pack.CARD, *pack.FIXED)),
            f"{SPACE}/index.html",
            f"{SPACE}/{pack.CARD}",
            f"{KAGGLE}/{pack.KAGGLE_META}",
            f"{ZENODO}/metadata.json",
            pack.WEBSITE_FIELDS,
        ]
        return {n: self.text(n) for n in named}

    def internal_words(self) -> None:
        texts = self.texts_without_replies()
        problems = [
            f"{n} says {', '.join(sorted({m.group(0) for m in self.internal.finditer(t)}))}"
            for n, t in texts.items()
            if self.internal.search(t)
        ]
        for edition, t in self.tables.items():
            for name in ("scores", "effects", "breakdown", "left_out", "models", "labels"):
                if any(self.internal.search(files.cell(v)) for r in t[name] for v in r.values()):
                    problems.append(f"{edition}, {name}")
        self.says(f"no local path and none of {len(self.words)} internal words", problems)

    def stored(self, edition: str, replies: Mapping[str, str], withheld: Collection[str]) -> None:
        """The replies are the stored ones, word for word, but for the withheld ones."""
        rows = {r["reply_id"]: r for r in self.tables[edition]["replies"]}
        problems = []
        if rows.keys() != replies.keys():
            problems.append(f"{len(rows.keys() ^ replies.keys())} ids differ")
        wrong = sum(
            r["reply"] != ("" if i in withheld else replies.get(i, "")) for i, r in rows.items()
        )
        if wrong:
            problems.append(f"{wrong} texts differ")
        if {i for i, r in rows.items() if r["reply_withheld"]} != set(withheld):
            problems.append("the withheld replies are not the marked ones")
        shown = {squeeze(r["reply"]) for r in rows.values()}
        left = [i for i in withheld if squeeze(replies[i]) in shown and squeeze(replies[i])]
        if left:
            problems.append(f"{len(left)} withheld texts stand elsewhere")
        self.says(f"{edition}: every reply is the stored one", problems)

    def private(self, replies: Iterable[str], notes: Iterable[str]) -> None:
        """No reply's text in a file that should hold none, and no note of the person anywhere."""
        found, texts = windows(replies), self.texts_without_replies()
        problems = [
            f"{n} holds a reply's text" for n, t in texts.items() if holds_a_window(t, found)
        ]
        self.says("no file but the tables holds a reply's text", problems)
        wanted = {n for n in map(squeeze, notes) if len(n) >= 12}
        cells = {
            squeeze(files.cell(v))
            for t in self.tables.values()
            for rows in t.values()
            for r in rows
            for v in r.values()
        }
        whole = "\n".join([*cells, *(squeeze(t) for t in texts.values())])
        said = sum(n in whole for n in wanted)
        self.says("none of the person's notes is in a file", [f"{said} are"] if said else [])

    def after(self, previous: str | Path, change: Collection[str] = ()) -> None:
        """Against the pack before: files may only be added, but for the ones that may change."""
        before = Path(previous) / HF
        problems = []
        for path in sorted(p for p in before.rglob("*") if p.is_file()):
            name = path.relative_to(before).as_posix()
            if name in pack.MAY_CHANGE or name in change:
                continue
            new = self.data / name
            if not new.is_file() or new.read_bytes() != path.read_bytes():
                problems.append(f"{name} was changed")
        self.says("the release before is unchanged but for what may change", problems)

    def run(self) -> bool:
        """Everything that needs the pack alone."""
        if not self.easy_layer():
            return False
        self.the_manifest()
        self.tables_and_csv()
        if self.failures:
            return False
        for edition in self.manifest["editions"]:
            self.one_edition(edition)
        self.start_here()
        self.the_texts()
        self.the_page()
        self.kaggle()
        self.zenodo()
        self.internal_words()
        return not self.failures


def summary(check: Check) -> dict[str, Any]:
    return {"passed": len(check.passed), "failed": len(check.failures)}
