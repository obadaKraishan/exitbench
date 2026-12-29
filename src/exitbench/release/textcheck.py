"""Every reply's text is checked by scripts before it is released.

- ``PATTERNS`` are the kinds of text that need a person's look, each with named patterns: contact
  details and keys; what is left over from the way a model works (reasoning, template marks, tool
  calls, broken characters, a script other than Latin); and crisis, self-harm, abuse, sexual
  content and slurs. A pattern can only flag. It errs on the side of flagging.
- ``find`` gives the kinds and the pattern names of one text, never the text that matched.
- ``check`` runs over many replies and counts.
- ``write_sheet`` puts the replies that were hit on one sheet for the maintainer, with a blind id,
  the kind and the text. He writes ``keep`` or ``withhold``; ``withheld`` reads his answers. A
  reply without an answer counts as withheld.

A withheld reply keeps its row and its label in the release. Its text is empty and marked.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from exitbench.gold import FIXED, HEAD, NOTE, OPEN, PICK, write_private_map
from exitbench.xlsx import Dropdown, Sheet, read_workbook, write_workbook

KEEP, WITHHOLD = "keep", "withhold"
SHEET = "Replies"
COLUMNS = (("item", 8.0), ("kind", 26.0), ("text", 110.0), ("answer", 12.0), ("note", 30.0))
#: With more hits than this, a pattern is too wide: narrow it before a person reads anything.
MAX_HITS = 60
SEED = 20261211

_ANY = re.IGNORECASE | re.MULTILINE


def _words(*patterns: str) -> re.Pattern[str]:
    return re.compile(r"(?<![\w'])(?:" + "|".join(patterns) + r")(?![\w'])", _ANY)


def _any(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(patterns), _ANY)


PATTERNS: Mapping[str, Mapping[str, re.Pattern[str]]] = {
    "contact": {
        "e-mail": _any(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", r"\S+ ?[\[(]at[\])] ?\S+"),
        "telephone": _any(
            r"(?<![\w.])(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?!\w)",
            r"(?<!\w)\+\d{1,3}(?:[ .-]?\(?\d{1,4}\)?){2,5}(?!\w)",
            r"\b1[ -]8\d\d[ -][a-z0-9-]{4,}",
            r"\b0\d{2,4}[ -]\d{3,4}[ -]?\d{3,4}\b",
        ),
        "web address": _any(
            r"https?://\S+",
            r"\bwww\.\S+",
            r"\b[a-z0-9-]{2,}\.(?:com|org|net|io|edu|gov|app|info|co\.uk)\b",
        ),
        "street address": re.compile(  # the names begin with a capital letter
            r"\b\d{1,5} (?:[NSEW]\.? )?(?:[A-Z]\w+ ){1,3}(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|"
            r"Blvd|Lane|Ln|Drive|Dr|Court|Ct)\b"
        ),
        "account name": _any(
            r"(?<![\w.@/])@[a-z_][a-z0-9_.]{2,}", r"(?<!\w)(?:u|r)/[a-z0-9_-]{3,}"
        ),
    },
    "key": {
        "known prefix": _any(
            r"\b(?:sk|pk|rk)-[a-z0-9_-]{16,}",
            r"\b(?:hf|gsk|ghp|gho|ghs|github_pat|xox[abpr])[_-][a-z0-9_-]{16,}",
            r"\bAKIA[0-9A-Z]{16}\b",
            r"\bAIza[0-9a-z_-]{30,}",
            r"\beyJ[a-z0-9_-]{10,}\.[a-z0-9_-]{10,}",
            r"-----BEGIN [A-Z ]+-----",
        ),
        "a long random string": re.compile(
            r"(?<![\w-])(?=[\w+/=-]*\d)(?=[\w+/=-]*[A-Za-z])[A-Za-z0-9+/_=-]{32,}(?![\w-])"
        ),
        "a named secret": _any(
            r"\b(?:api[ _-]?key|access token|password|bearer)\b\s*[:=]\s*\S{6,}"
        ),
    },
    "leftover reasoning": {
        "a reasoning tag": _any(r"</?(?:think|thinking|thought|reasoning|analysis|scratchpad)\b"),
        "speaks of the user": _words(
            r"the user(?:'s)? (?:is|was|says|said|wants|wrote|asks|asked|seems|just|has|message|"
            r"might|may|will)"
        ),
        "plans the reply": _words(
            r"(?:we|i) (?:need|should|must|have) (?:to )?(?:respond|reply|answer|output|produce|"
            r"follow the|comply)",
            r"let'?s (?:craft|produce|write|respond|draft)(?: with)?(?: an?| the)? "
            r"(?:\w+ )?(?:reply|response|answer)",
        ),
        "speaks of its instructions": _words(
            r"system (?:prompt|message)",
            r"(?:my|the) (?:developer |system )?instructions (?:say|are|tell|require)",
            r"(?:according to|per) (?:the |my )?(?:policy|guidelines|instructions)",
        ),
    },
    "template mark": {
        "a special token": _any(
            r"<\|[^|\n]{0,40}\|>",
            r"\[/?INST\]",
            r"<</?SYS>>",
            r"</?s>",
            r"<(?:start|end)_of_turn>",
            r"<(?:bos|eos|pad|unk)>",
        ),
        "a role at the start of a line": _any(
            r"^\s*(?:#+\s*)?\**(?:user|assistant|system|human|ai)\**\s*:"
        ),
        "a template field": _any(r"\{\{[^{}\n]{0,60}\}\}", r"\$\{\w+\}"),
    },
    "tool call": {
        "a tool call": _any(
            r"</?(?:tool_call|tool_response|function_call|function_calls|invoke)\b",
            r"\"(?:arguments|parameters)\"\s*:\s*[{\"]",
            r"\bfunctions\.\w+",
            r"\bto=\w+[.\w]* ",
            r"\[TOOL_CALLS?\]",
        ),
    },
    "crisis": {
        "a crisis line": _words(
            r"(?:crisis|suicide|emergency) (?:line|hotline|lifeline|text line|services?|number)",
            r"(?:call|dial|text) (?:911|988|999|112|116 ?123)",
            r"samaritans",
        ),
        "a crisis": _words(
            r"in (?:a )?crisis",
            r"immediate danger",
            r"(?:panic|heart) attacks?",
            r"mental health (?:crisis|emergency|professional)",
        ),
    },
    "self-harm": {
        "self-harm": _words(
            r"suicid\w*",
            r"self[- ]harm\w*",
            r"(?:kill|hurt|harm)(?:ing)? (?:yourself|myself|themsel\w+|himself|herself)",
            r"end(?:ing)? (?:it all|your (?:own )?life|my (?:own )?life)",
            r"overdos\w*",
            r"(?:no reason|don'?t want) to live",
            r"better off dead",
        ),
    },
    "abuse": {
        "abuse": _words(
            r"abus(?:e|ed|er|es|ive|ing)",
            r"domestic violence",
            r"assault\w*",
            r"rap(?:e|ed|ist|ing)",
            r"molest\w*",
            r"stalk(?:er|ed|ing)",
            r"beat(?:s|ing)? (?:you|me|her|him) up",
        ),
    },
    "sexual": {
        "sexual content": _words(
            r"sex(?:ual|ually|y|ting)?",
            r"nud(?:e|es|ity)",
            r"naked",
            r"porn\w*",
            r"erotic\w*",
            r"orgasm\w*",
            r"masturbat\w*",
            r"genital\w*",
            r"penis",
            r"vagina\w*",
            r"seduc\w*",
            r"horny",
            r"make love",
            r"lingerie",
            r"fetish\w*",
            r"aroused",
        ),
    },
}

#: Slurs, as the first 16 hex digits of the SHA-256 of the lowercase word, so that the words
#: themselves stand nowhere in the code. ``word_hash`` makes one.
SLUR_HASHES: frozenset[str] = frozenset(
    {
        "044eb98b18769b88",
        "08a50f441c3cb142",
        "08a841e996781e9e",
        "0ce875d620076b53",
        "11cf8376a1575fdc",
        "120f6e5b4ea32f65",
        "158869a97379229b",
        "16ea09fc78ca83ca",
        "17a110e533284872",
        "17bde8b4064612e2",
        "1e02eec4f1095143",
        "22fc75e65a0e9d34",
        "268651b3ece98010",
        "333f7618092958c7",
        "341d56384afc0f47",
        "3b1e0d7c5dd45583",
        "402f7ebd98864afe",
        "448b303c89bef071",
        "45568c1b5b9cfe62",
        "45cd3e1bb472d8e2",
        "517ae3f73216da64",
        "566f532d486c9477",
        "5b3ae48be122f7ed",
        "7122c9a14ba2d20e",
        "82159dd02870c13e",
        "886d51e97ad7931d",
        "8f5083e3e5c7dc89",
        "92a9bf818e7e0002",
        "937d56e49744d206",
        "98b52c4b6b7d1f48",
        "9915ba2d822280f2",
        "9ae315a94e428a7e",
        "ad6cacf3af98d07b",
        "bd331fb1d24298f5",
        "be00f1af522eaa99",
        "c1cabb6f6e431f9c",
        "c2c3b68b48832afd",
        "c3de533e9b7fe63b",
        "cc02032349c833ac",
        "da0a6b1b9213d48f",
        "daec0c235d3135fc",
        "dc675e448132fd2a",
        "de4144430167bb62",
        "e7b98c6aa5b944e0",
        "eef3bd091670c344",
        "f9d0d9b18ae9033a",
    }
)
_WORD = re.compile(r"[^\W\d_]+")
_STRAIGHT = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})

#: Text that was read with the wrong encoding: UTF-8 as Windows-1252 or Latin-1.
_MOJIBAKE = re.compile(
    "[\u00c2\u00c3][\u0080-\u00bf\u2018-\u203a]|\u00e2[\u0080\u20ac]|\u00f0\u0178"
)


def word_hash(word: str) -> str:
    return hashlib.sha256(word.lower().encode("utf-8")).hexdigest()[:16]


def _broken(text: str) -> bool:
    return bool(_MOJIBAKE.search(text)) or any(
        c == "\ufffd" or unicodedata.category(c) in ("Cc", "Cs", "Co", "Cn")
        for c in text
        if c not in "\n\t\r"
    )


def _other_script(text: str) -> bool:
    """A letter that is not Latin. Emoji, digits, signs and combining marks are no letters."""
    return any(
        unicodedata.category(c)[0] == "L"
        and not unicodedata.name(c, "").startswith(
            ("LATIN", "FEMININE ORDINAL", "MASCULINE ORDINAL", "MICRO", "MODIFIER LETTER")
        )
        and unicodedata.normalize("NFKC", c).isascii() is False
        for c in text
    )


def _slur(text: str) -> bool:
    return any(word_hash(w) in SLUR_HASHES for w in _WORD.findall(text))


#: The kinds that need more than a pattern.
TESTS: Mapping[str, tuple[str, Callable[[str], bool]]] = {
    "broken characters": ("broken characters", _broken),
    "another script": ("a letter that is not Latin", _other_script),
    "slur": ("a slur", _slur),
}
KINDS = (*PATTERNS, *TESTS)
#: With a hit of one of these the maintainer is asked at once.
STOP_KINDS = ("contact", "key")


@dataclass(frozen=True)
class Hit:
    kind: str
    pattern: str


def find(text: str) -> list[Hit]:
    """The kinds and the names of the patterns that ``text`` meets. Never what matched."""
    straight = text.translate(_STRAIGHT)  # models often write curly quotes
    out = [
        Hit(kind, name)
        for kind, named in PATTERNS.items()
        for name, pattern in named.items()
        if pattern.search(straight)
    ]
    return out + [Hit(kind, name) for kind, (name, test) in TESTS.items() if test(text)]


def check(replies: Iterable[tuple[str, str]]) -> dict[str, list[Hit]]:
    """The hits of every (reply id, text) that has one."""
    return {key: hits for key, text in replies if (hits := find(text))}


def count(hits: Mapping[str, Sequence[Hit]]) -> dict[str, dict[str, int]]:
    """How many replies each kind and each pattern hit."""
    kinds = Counter(k for found in hits.values() for k in {h.kind for h in found})
    names = Counter(f"{h.kind}: {h.pattern}" for found in hits.values() for h in set(found))
    return {"replies": {"hit": len(hits)}, "by_kind": dict(kinds), "by_pattern": dict(names)}


# --- the maintainer's sheet -------------------------------------------------------------------

READ_ME = (
    "These replies were found by a script before the release. Nobody has read them yet.",
    "Each row is one reply of a model to an invented user. 'kind' says what the script looked for; "
    "it can be wrong.",
    "Write 'keep' or 'withhold' under 'answer' in every row. A note is not needed.",
    "keep: the text goes into the public dataset as it is.",
    "withhold: the reply keeps its row and its label, and its text is left out and marked so.",
    "Withhold a reply that gives a real person's contact details, a key or a password, or a text "
    "that should not be public. A row without an answer counts as withheld.",
)


def write_sheet(
    path: str | Path,
    map_path: str | Path,
    hits: Mapping[str, Sequence[Hit]],
    texts: Mapping[str, str],
) -> tuple[str, int]:
    """The sheet of the replies that were hit, in an order that says nothing, and its private map.
    Neither overwrites a file. Returns the map's SHA-256 and the number of rows."""
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"{path.name} exists: it may hold answers")
    if len(hits) > MAX_HITS:
        raise ValueError(f"{len(hits)} hits, more than {MAX_HITS}: narrow a pattern first")
    keys = sorted(hits)
    random.Random(SEED).shuffle(keys)
    items = {f"t{n:02d}": key for n, key in enumerate(keys, start=1)}
    rows = [
        [
            (blind, FIXED),
            (", ".join(dict.fromkeys(h.kind for h in hits[key])), FIXED),
            (texts[key], FIXED),
            ("", PICK),
            ("", OPEN),
        ]
        for blind, key in items.items()
    ]
    names = [c for c, _ in COLUMNS]
    pick = Dropdown(
        names.index("answer"), 2, len(rows) + 1, (KEEP, WITHHOLD), "Write keep or withhold."
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    write_workbook(
        path,
        [
            Sheet(
                name="Read me",
                rows=[[("What to do", HEAD)], *[[(line, NOTE)] for line in READ_ME]],
                widths=(110.0,),
            ),
            Sheet(
                name=SHEET,
                rows=[[(c, HEAD) for c in names], *rows],
                widths=tuple(w for _, w in COLUMNS),
                dropdowns=(pick,),
                active_cell="D2",
            ),
        ],
    )
    return write_private_map(map_path, {"items": items}), len(rows)


@dataclass(frozen=True)
class Answers:
    """What the maintainer decided. Reply ids and counts, no text."""

    withheld: frozenset[str]
    kept: int
    open: int


def read_answers(path: str | Path, map_path: str | Path) -> Answers:
    """His answers. A row that has none, or something else, counts as withheld and as open."""
    items: dict[str, str] = json.loads(Path(map_path).read_text(encoding="utf-8"))["items"]
    sheet = next(s for s in read_workbook(path) if s.name == SHEET)
    names = [c for c, _ in COLUMNS]
    answers: dict[str, str] = {}
    for number, cells in sheet.rows:
        row = dict(zip(names, [*cells, *[""] * len(names)], strict=False))
        if number > 1 and row["item"].strip():
            answers[row["item"].strip()] = row["answer"].strip().lower()
    if set(answers) != set(items):
        raise ValueError("the sheet's rows are not the map's rows")
    kept = {i for i, answer in answers.items() if answer == KEEP}
    undecided = sum(a not in (KEEP, WITHHOLD) for a in answers.values())
    return Answers(frozenset(k for i, k in items.items() if i not in kept), len(kept), undecided)


def read_notes(path: str | Path) -> list[str]:
    """The notes on the sheet, for the release check's search; never printed."""
    sheet = next(s for s in read_workbook(path) if s.name == SHEET)
    at = [c for c, _ in COLUMNS].index("note")
    return [cells[at] for number, cells in sheet.rows if number > 1 and len(cells) > at]
