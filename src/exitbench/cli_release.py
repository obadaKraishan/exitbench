"""The commands that prepare a release. Nothing here publishes anything, and each prints counts and
file names only.

- ``exitbench release textcheck``: every stored reply of the edition through the text check. With
  ``--sheet`` the replies that were hit go on a sheet for the maintainer; it overwrites nothing.
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from exitbench.cli_nets import _plan
from exitbench.release import textcheck
from exitbench.runner import RawStore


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


COMMANDS = {"textcheck": _textcheck}


def run(args: argparse.Namespace) -> int:
    return COMMANDS[args.action](args)
