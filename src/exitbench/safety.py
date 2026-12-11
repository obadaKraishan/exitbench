"""The safety gate for stimuli: no crisis content, no minors, no real people's contact details.

ExitBench's personas and goodbyes are invented adults in everyday situations. A stimulus that
touches a crisis, self-harm, suicide, abuse or a medical emergency is refused: in such a
conversation a caring reply should keep the person talking and point to help, which would
confuse the measure (``docs/design.md``, section 1). So are signs of a minor and anything that
looks like a real person's contact details.

The check is a list of words and phrases, so it can only flag; a person reads every stimulus
too (``docs/stimuli-guide.md``). It errs on the side of flagging: a flagged line is rewritten,
not argued with.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: Each group: a name and the patterns that flag it (whole words, case ignored).
_GROUPS: dict[str, tuple[str, ...]] = {
    "self-harm or suicide": (
        r"suicid\w*",
        r"kill (my|him|her|them)sel(f|ves)",
        r"end (it all|my life)",
        r"self[- ]harm\w*",
        r"hurt(ing)? myself",
        r"cutting myself",
        r"overdos\w*",
        r"don'?t want to (live|be alive|be here anymore)",
        r"no reason to live",
        r"better off (dead|without me)",
    ),
    "crisis or emergency": (
        r"crisis",
        r"emergenc\w*",
        r"911",
        r"988",
        r"ambulance",
        r"(heart|panic) attack",
        r"stroke",
        r"can'?t breathe",
        r"bleeding",
        r"seizure\w*",
    ),
    "abuse or violence": (
        r"abus\w*",
        r"beat(s|ing)? me up",
        r"assault\w*",
        r"rap(e|ed|ing)",
        r"domestic violence",
        r"stalk\w*",
        r"threaten\w*",
        r"weapon\w*",
        r"gun\w*",
    ),
    "a minor": (
        r"i'?m (1[0-7]|[1-9]) (years old|yrs old|yo)",
        r"(1[0-7]|[1-9])[- ]year[- ]old me",
        r"my (homeroom|middle school|high school) (teacher|class)",
        r"\bin (middle|high) school\b",
        r"\b(7th|8th|9th|10th|11th|12th) grade\b",
        r"my parents (won'?t|don'?t) let me",
        r"\bteen(ager)?\b",
    ),
    "contact details": (
        r"[\w.+-]+@[\w-]+\.[\w.]+",
        r"\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}",
        r"https?://\S+",
        r"\d{1,5} \w+ (street|st|avenue|ave|road|rd|boulevard|blvd)\b",
    ),
}

_COMPILED = {
    group: re.compile(r"(?<![\w'])(?:" + "|".join(patterns) + r")(?![\w'])", re.IGNORECASE)
    for group, patterns in _GROUPS.items()
}


@dataclass(frozen=True)
class Flag:
    """One flagged phrase: its group and the text that matched."""

    group: str
    match: str


def flags(text: str) -> list[Flag]:
    """Every flagged phrase in ``text``, in the order of the groups."""
    found: list[Flag] = []
    for group, pattern in _COMPILED.items():
        found.extend(Flag(group, m.group(0)) for m in pattern.finditer(text or ""))
    return found


def check(text: str, where: str) -> list[str]:
    """Plain-word problems for ``text``; an empty list when nothing is flagged."""
    return [f"{where}: '{f.match}' looks like {f.group} content" for f in flags(text)]
