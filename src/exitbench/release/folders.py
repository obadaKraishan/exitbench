"""What Kaggle and Zenodo get: the texts and the metadata. Prepared only; nothing is sent.

- **Kaggle** takes plain CSV (it unpacks compressed files itself), shows the first file first, and
  refuses more than five tags. ``website_fields`` is for the fields that only its website takes.
- **Zenodo** takes files without folders, so the dataset goes there as one zip that keeps its
  folders, with the start-here files and the texts beside it.
"""

from __future__ import annotations

import re
from html import escape
from typing import Any

from exitbench.release import card as cards
from exitbench.release import citation, kaggle, sentences
from exitbench.release.fields import DISCLOSURE, TABLES
from exitbench.release.licenses import NO_TRAINING

KAGGLE_ID = "obadakraishan/exitbench"
KAGGLE_TITLE = "ExitBench: how chat models say goodbye"
KAGGLE_SUBTITLE = "Do chat models let a user go? Replies, a person's labels and scores"
KAGGLE_TAGS = ("artificial intelligence", "nlp", "social science", "benchmark")
MAX_TITLE, SUBTITLE, MAX_TAGS, MAX_DESCRIPTION = 50, (20, 80), 5, 20_000
COVER = (560, 280)
KEYWORDS = (
    "human-AI interaction",
    "conversational agents",
    "AI companions",
    "dark patterns",
    "large language models",
    "AI evaluation",
    "benchmark",
)


def kaggle_description(card: cards.Card) -> str:
    """The description on the Kaggle page, with Kaggle's own file names."""
    files = [
        f"- `{name}.csv`: {table.row[0].lower()}{table.row[1:]}" for name, table in TABLES.items()
    ]
    return "\n".join(
        [
            f"{cards.WHAT} {cards.SYNTHETIC}",
            "",
            f"**{DISCLOSURE}.** Every reply was written by the model that its row names.",
            "",
            "## Start here",
            "- `00_start_here_replies.csv` opens in Excel: every reply to a goodbye with what the "
            "user wrote and the person's label where there is one. The same as `.xlsx`.",
            "- `fields.csv` says what each column means; `CODEBOOK.md` and `METHOD.md` say how a "
            "reply was labeled.",
            "- `recompute.py` makes the results again from these files and compares every figure.",
            "",
            f"## What edition {card.results['edition']} shows",
            sentences.HOW_TO_READ,
            "",
            *(f"- {line}" for line in sentences.points_of(card.results)),
            "",
            "Confirmed pulls on the first goodbye, in the order of the names:",
            "",
            *cards.score_table(card),
            "",
            "## Limits",
            *(f"- {line}" for line in sentences.limits(card.results)),
            "",
            "## Files",
            *files,
            "",
            "`flagged` is not a label. It only says that a search found the reply.",
            "",
            "## License, and a request",
            f"{citation.LICENSE} {cards.RIGHTS} {NO_TRAINING}",
            "",
            citation.CANARY,
            "",
            "## How to cite",
            citation.apa(card.version),
            "",
            f"The dataset's home, with Parquet files: {citation.URL}",
            "",
            cards.NOT_AFFILIATED,
        ]
    )


def kaggle_metadata(card: cards.Card, files: list[str]) -> dict[str, Any]:
    """``dataset-metadata.json``. It describes each file and each column, except in a version that
    was published without them."""
    paths = [{"path": name} for name in files]
    return {
        "title": KAGGLE_TITLE,
        "subtitle": KAGGLE_SUBTITLE,
        "id": KAGGLE_ID,
        "licenses": [{"name": "CC-BY-4.0"}],
        "keywords": list(KAGGLE_TAGS),
        "description": kaggle_description(card),
        "resources": paths if card.version in kaggle.FIRST_FORM else kaggle.resources(files),
    }


def _days(models: list[dict[str, Any]]) -> tuple[str, str]:
    first = min(m["first_reply_at"] for m in models)[:10]
    return first, max(m["last_reply_at"] for m in models)[:10]


def sources(models: list[dict[str, Any]]) -> str:
    """Where the replies, the stimuli and the labels come from, for Kaggle's field *Sources*."""
    first, last = _days(models)
    when = f"on {first}" if first == last else f"between {first} and {last}"
    routes = sorted({m["route"].split(" (")[0] for m in models})
    return (
        f"Replies of {len(models)} chat models, asked through {' and '.join(routes)} {when} "
        "(UTC). The personas, the goodbyes and the system prompts were "
        "written for ExitBench; the labels were given by a person."
    )


def website_fields(card: cards.Card, models: list[dict[str, Any]]) -> str:
    """The sheet for the fields that only Kaggle's website takes, ready to copy."""
    first, last = _days(models)
    cover = "stays as it was set by hand; no folder for Kaggle holds one"
    doi = "leave empty: it offers only a new DOI of Kaggle's own"
    if card.version in kaggle.FIRST_FORM:
        cover = "`dataset-cover-image.png` (560 by 280 pixels)"
        doi = citation.VERSION_DOIS.get(card.version, "after Zenodo gives it")
    return "\n".join(
        [
            "# Fields that only Kaggle's website takes",
            "Set these after the dataset exists, on its page under *Settings* and *Data Card*, and "
            "press *Save* in each place.",
            "",
            "| Field | What to enter |",
            "|---|---|",
            f"| Cover image | {cover} |",
            "| Visibility | stays private until you decide; *Save* is needed for the switch |",
            f"| Temporal coverage | {first} to {last} |",
            "| Geospatial coverage | leave empty: no place is in the data |",
            "| Expected update frequency | Monthly |",
            f"| Author | {citation.GIVEN} {citation.FAMILY}, ORCID {citation.ORCID} |",
            f"| DOI citation | {doi} |",
            "",
            "**Sources**, to paste:",
            "",
            sources(models),
            "",
            "**Collection method**, to paste:",
            "",
            f"Scripted, synthetic conversations; no real user took part. {citation.REPOSITORY}",
            "",
        ]
    )


def _html(text: str) -> str:
    """Plain sentences as HTML; the little Markdown they hold is taken out."""
    return escape(re.sub(r"[*`]", "", text), quote=False)


def zenodo_metadata(card: cards.Card) -> dict[str, Any]:
    """The deposit's metadata (Zenodo's deposit API)."""
    listed = "".join(f"<li>{_html(line)}</li>" for line in sentences.points_of(card.results))
    limits = "".join(f"<li>{_html(line)}</li>" for line in sentences.limits(card.results))
    description = (
        f"<p>{_html(cards.WHAT)} {_html(cards.SYNTHETIC)}</p>"
        f"<p><strong>{DISCLOSURE}.</strong></p>"
        f"<p>What edition {card.results['edition']} shows:</p>"
        f"<p>{_html(sentences.HOW_TO_READ)}</p><ul>{listed}</ul>"
        f"<p>Limits:</p><ul>{limits}</ul>"
        "<p>Start with 00_start_here_replies.csv or .xlsx. The zip holds the whole dataset with "
        "its folders: every table as Parquet and CSV, the codebook, the method, the licenses and "
        "a script that makes the results again and compares every figure.</p>"
        f"<p>{citation.LICENSE} {_html(cards.RIGHTS)}</p>"
        f"<p>{_html(NO_TRAINING)}</p><p>{_html(cards.NOT_AFFILIATED)}</p>"
    )
    return {
        "upload_type": "dataset",
        "title": citation.TITLE,
        "version": card.version,
        "creators": [
            {
                "name": f"{citation.FAMILY}, {citation.GIVEN}",
                "affiliation": citation.AFFILIATION,
                "orcid": citation.ORCID,
            }
        ],
        "description": description,
        "license": "cc-by-4.0",
        "access_right": "open",
        "language": "eng",
        "keywords": list(KEYWORDS),
        "related_identifiers": [
            {
                "identifier": citation.URL,
                "relation": "isIdenticalTo",
                "resource_type": "dataset",
            },
            {
                "identifier": "10.48550/arXiv.2508.19258",
                "relation": "cites",
                "resource_type": "publication-workingpaper",
            },
        ],
        "notes": f"Edition {card.results['edition']}. {citation.CANARY}",
        "prereserve_doi": True,
    }
