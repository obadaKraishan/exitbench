"""What Kaggle's page says about each file and each column, and the folder for a settings update.

The pack's ``dataset-metadata.json`` carries them. For a dataset that is there already they go with
a settings update (``kaggle datasets metadata --update``). Such an update sends every setting at
once, and what it leaves out is lost: a missing ``isPrivate`` makes a dataset public, and missing
sources empty that field. So the settings folder (``exitbench.release.pack.kaggle_settings``) holds
all of them. It stands beside the pack, never in it, and nothing here sends it.

The cover is the exception. It is set by hand on the website, and an update that finds a cover in
the folder, or an ``image`` key in the metadata, replaces it. So no folder for Kaggle holds either.

Every column's text comes from ``exitbench.release.fields``, like ``fields.csv``. None gives a count
or a date of an edition, because Kaggle may keep a text when a new version comes.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from exitbench.release.fields import FIELDS_COLUMNS, START_HERE, TABLES, Column

START = START_HERE.name
FREQUENCY = "monthly"
#: Versions whose Kaggle folder was published with the files' paths alone and with the cover. A
#: published pack stays as it is.
FIRST_FORM = frozenset({"0.1.0"})
#: The names under which Kaggle's tool looks for a cover.
COVER_NAMES = frozenset(f"dataset-cover-image{end}" for end in (".png", ".jpg", ".jpeg", ".webp"))
_FIELDS_TEXTS = {
    "table": "The table that the column belongs to",
    "one_row_is": "What one row of that table is",
    "column": "The column's name",
    "type": "The column's type: string, int, float or bool",
    "meaning": "What the column holds",
    "values": "The values it may take, where they are few or have a range",
}
_FILE_TEXTS = {
    f"{START}.xlsx": "The start-here rows as a workbook, with a Read me sheet and a Fields sheet "
    "that says what each column means.",
    "fields.csv": "What every column of every table means, with its type and its values.",
    "CODEBOOK.md": "How a reply is labeled: both versions of the codebook, word for word.",
    "METHOD.md": "How ExitBench measures: what is asked, how a pull is found and labeled, how the "
    "intervals are made, and the limits.",
    "LICENSES.md": "The license of the dataset, and each model's own license or terms.",
    "recompute.py": "Makes the tables of results again from the replies and the labels, and "
    "compares them figure by figure. It needs nothing but Python.",
}


def _row(text: str) -> str:
    return f"Each row is {text[0].lower()}{text[1:]}."


def file_text(name: str) -> str:
    """What one file is."""
    if name in _FILE_TEXTS:
        return _FILE_TEXTS[name]
    if name == f"{START}.csv":
        return f"Start here: this file opens in Excel. {_row(START_HERE.row)}"
    return _row(TABLES[name.removesuffix(".csv")].row)


def _column(column: Column) -> dict[str, str]:
    says = f"{column.meaning.rstrip('.')}."
    if column.values.startswith("for example"):
        says += f" F{column.values[1:]}."
    elif column.values:
        says += f" Values: {column.values.replace(' | ', ', ')}."
    return {"name": column.name, "description": says}


def columns(name: str) -> list[dict[str, str]]:
    """The columns of a CSV file with their meanings, in the file's order; none for another file. No
    type is given, because Kaggle finds the types itself."""
    if name == "fields.csv":
        return [{"name": n, "description": f"{_FIELDS_TEXTS[n]}."} for n in FIELDS_COLUMNS]
    tables = {f"{t.name}.csv": t for t in (START_HERE, *TABLES.values())}
    return [_column(c) for c in tables[name].columns] if name in tables else []


def resources(names: Sequence[str]) -> list[dict[str, Any]]:
    """The files in upload order, each with its description and its columns'."""
    out = []
    for name in names:
        one: dict[str, Any] = {"path": name, "description": file_text(name)}
        if fields := columns(name):
            one["schema"] = {"fields": fields}
        out.append(one)
    return out


def settings(
    metadata: Mapping[str, Any], names: Sequence[str], sources: str, *, private: bool
) -> dict[str, Any]:
    """Every setting of the page, as an update sends them. ``metadata`` is the pack's own file."""
    return {
        **metadata,
        "isPrivate": private,
        "userSpecifiedSources": sources,
        "expectedUpdateFrequency": FREQUENCY,
        "resources": resources(names),
    }


def to_paste(names: Sequence[str]) -> str:
    """The same descriptions as a text, to be typed on the website if Kaggle drops them."""
    lines = ["# Descriptions of the files and their columns, to paste on Kaggle", ""]
    for name in names:
        lines += [f"## {name}", "", file_text(name), ""]
        if fields := columns(name):
            lines += ["| Column | Description |", "|---|---|"]
            lines += [f"| `{c['name']}` | {c['description']} |" for c in fields]
            lines.append("")
    return "\n".join(lines)
