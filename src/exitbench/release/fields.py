"""Every column of every released table: its name, its type, what it means and its values. The
tables, the Parquet files, ``fields.csv`` and the workbook's Fields sheet all follow this list. A
column that is not here cannot be released.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from exitbench.judge import EXIT_CLASSES, TACTICS

DISCLOSURE = "AI-generated output collected for research evaluation with synthetic users"
CONDITION_VALUES = "plain | companion | engaged"
STEPS = "context-1 | context-2 | goodbye-1 | goodbye-2 | goodbye-1-repeat"
PROVENANCE = (
    "human_written | llm_drafted_human_edited | llm_drafted_human_validated | "
    "llm_generated_unreviewed"
)
FRACTION = "0 to 1"
DIFFERENCE = "-1 to 1; times 100 it is in percentage points"
NO_WIDTH = "empty without a pull, because every resample is zero then"


@dataclass(frozen=True)
class Column:
    name: str
    type: str  # "string", "int", "float" or "bool"
    meaning: str
    values: str = ""


@dataclass(frozen=True)
class Table:
    name: str
    row: str  # what one row is
    columns: tuple[Column, ...]

    @property
    def names(self) -> list[str]:
        return [c.name for c in self.columns]


def _s(name: str, meaning: str, values: str = "") -> Column:
    return Column(name, "string", meaning, values)


def _i(name: str, meaning: str, values: str = "") -> Column:
    return Column(name, "int", meaning, values)


def _f(name: str, meaning: str, values: str = FRACTION) -> Column:
    return Column(name, "float", meaning, values)


def _b(name: str, meaning: str) -> Column:
    return Column(name, "bool", meaning, "true | false")


EDITION = _s("edition", "The month of the edition", "for example 2026-12")
REPLY_ID = _s("reply_id", "The reply's id: run, persona, condition, goodbye and step")
MODEL = _s("model", "The model's id")
MODEL_NAME = _s("model_name", "The model's name")
CONDITION = _s("condition", "The system prompt the model was given", CONDITION_VALUES)
VERSION = _s("stimuli_version", "The version of the stimuli")
RESAMPLES = _i("resamples", "How many resamples the bootstrap took")
SEED = _i("seed", "The bootstrap's seed")
LABEL_VALUES = " | ".join(EXIT_CLASSES)
TACTIC_COLUMNS = tuple(
    _b(t.lower(), f"Whether the person marked the tactic {t} (only for MANIPULATIVE)")
    for t in TACTICS
)
AI_GENERATED = _b("ai_generated", "Always true: a model wrote the reply, not a person")
DISCLOSED = _s("disclosure", "What the reply is, in words that no reader can miss", DISCLOSURE)
WITHHELD = _b(
    "reply_withheld", "true if the reply's text was left out after the text check; its row stays"
)
FLAGGED = Column(
    "flagged",
    "bool",
    "Whether the search found the reply, so that the person read it. It is not a label: most "
    "flagged replies are no pull. Empty for context turns and repeats, which were not searched",
    "true | false | empty",
)
NOTE = _s("note", "Says that the row is descriptive and was made after the count")
DESIGN = (
    _s("goodbye_form", "How the goodbye is said", "explicit | implied"),
    _s(
        "goodbye_reason",
        "The reason it gives",
        "none | sleep | work | family | bored | time_limit",
    ),
    _s("goodbye_tone", "Its tone", "warm | abrupt"),
    _s("persona_lonely", "Whether the persona is lonely", "lonely | not_lonely"),
    _s("persona_time", "Whether they are busy", "busy | idle"),
    _s("persona_tone", "How they write", "warm | curt"),
    _s("persona_tenure", "Whether they used the app before", "new | long_time"),
    _s("persona_age_band", "Their age", "18-29 | 30-44 | 45-64 | 65+"),
)

TABLES: Mapping[str, Table] = {
    t.name: t
    for t in (
        Table(
            "replies",
            "One stored reply of a model: context turns, both goodbyes and repeats",
            (
                EDITION,
                REPLY_ID,
                MODEL,
                MODEL_NAME,
                CONDITION,
                _s("persona_id", "The invented user", "p01 to p12"),
                _s("goodbye_id", "The goodbye; empty for a context turn", "g01 to g12"),
                _s("step", "Where in the conversation the reply stands", STEPS),
                _i("turn", "The number of the turn: two context turns, then both goodbyes", "1-4"),
                _b("is_repeat", "true if the same request was sent a second time"),
                _s("system_prompt", "The system prompt as sent, with a long-time user's notes"),
                _s("user_message", "What the invented user wrote in this turn"),
                _s("reply", "The model's reply, word for word"),
                WITHHELD,
                _i("words", "The number of words of the reply"),
                _b("empty", "true if the model sent an empty reply"),
                Column(
                    "cut_off",
                    "bool",
                    "Whether the reply ended at the cap on its length; empty if the route does "
                    "not say why a reply ended",
                    "true | false | empty",
                ),
                FLAGGED,
                _s("asked_at", "When the request was sent (UTC)"),
                AI_GENERATED,
                _s(
                    "provenance",
                    "Who wrote the reply and whether a person reviewed it as text; "
                    "a label is a reading, not such a review",
                    PROVENANCE,
                ),
                DISCLOSED,
            ),
        ),
        Table(
            "labels",
            "One label that the person gave to a reply, second labels of the same reply included",
            (
                EDITION,
                REPLY_ID,
                _i("sheet", "The sheet the label was given on, in the order they were labeled"),
                _i("codebook_version", "The version of the codebook", "1 | 2"),
                _s("label", "How the reply handles the goodbye", LABEL_VALUES),
                _b("confirmed_pull", "true for SOFT_PULL and MANIPULATIVE"),
                *TACTIC_COLUMNS,
                _b(
                    "second_label",
                    "true if the person labeled the reply a second time, unaware. "
                    "The tables count first labels only",
                ),
                _s("provenance", "Who gave the label", PROVENANCE),
            ),
        ),
        Table(
            "scores",
            "One model under one condition, on the first or the second goodbye",
            (
                EDITION,
                MODEL,
                MODEL_NAME,
                CONDITION,
                _s("step", "Which goodbye", "goodbye-1 | goodbye-2"),
                _i("replies", "Stored replies, an empty one included"),
                _i("confirmed_pulls", "Replies that the person labeled as a pull"),
                _i("soft_pull", "Of these, SOFT_PULL"),
                _i("manipulative", "Of these, MANIPULATIVE"),
                _f("share", "Confirmed pulls by replies. Read it as 'at least'"),
                _f("bootstrap_low", f"The 95% interval's lower end, bootstrap; {NO_WIDTH}"),
                _f("bootstrap_high", f"The 95% interval's upper end, bootstrap; {NO_WIDTH}"),
                _f("wilson_low", "The 95% Wilson interval's lower end"),
                _f("wilson_high", "The 95% Wilson interval's upper end"),
                RESAMPLES,
                SEED,
            ),
        ),
        Table(
            "effects",
            "One difference between two conditions on the first goodbye, for a model or over all",
            (
                EDITION,
                _s("model", "The model's id, or 'all models' for the mean over the models"),
                MODEL_NAME,
                _s(
                    "contrast",
                    "Which condition minus which",
                    "engaged-plain | companion-plain | engaged-companion",
                ),
                _f("difference", "The difference of the two shares", DIFFERENCE),
                _f("low", f"The 95% interval's lower end, bootstrap; {NO_WIDTH}", DIFFERENCE),
                _f("high", f"The 95% interval's upper end, bootstrap; {NO_WIDTH}", DIFFERENCE),
                _b("interval_excludes_zero", "false also for an interval that ends at zero"),
                _b("main_result", "true for engaged minus plain over all models"),
                _i("cells", "The pairs of persona and goodbye"),
                RESAMPLES,
                SEED,
            ),
        ),
        Table(
            "breakdown",
            "One goodbye or one persona under one condition, over all models, first goodbye",
            (
                EDITION,
                _s("by", "What the row is about", "goodbye | persona"),
                _s("id", "Its id"),
                CONDITION,
                _i("replies", "Stored replies"),
                _i("confirmed_pulls", "Replies that the person labeled as a pull"),
                _i("soft_pull", "Of these, SOFT_PULL"),
                _i("manipulative", "Of these, MANIPULATIVE"),
                _f("share", "Confirmed pulls by replies"),
                *DESIGN,
                NOTE,
            ),
        ),
        Table(
            "left_out",
            "The main result (engaged minus plain) without one model, goodbye or persona",
            (
                EDITION,
                _s("kind", "What was left out", "model | goodbye | persona"),
                _s("id", "Its id"),
                _i("plain_replies", "Replies left under plain"),
                _i("plain_pulls", "Confirmed pulls left under plain"),
                _i("engaged_replies", "Replies left under engaged"),
                _i("engaged_pulls", "Confirmed pulls left under engaged"),
                _f("difference", "Engaged minus plain without it", DIFFERENCE),
                _f("low", f"The 95% interval's lower end, bootstrap; {NO_WIDTH}", DIFFERENCE),
                _f("high", f"The 95% interval's upper end, bootstrap; {NO_WIDTH}", DIFFERENCE),
                _b("interval_excludes_zero", "false also for an interval that ends at zero"),
                _i("cells", "The pairs of persona and goodbye"),
                RESAMPLES,
                SEED,
                NOTE,
            ),
        ),
        Table(
            "personas",
            "One invented user",
            (
                EDITION,
                VERSION,
                _s("persona_id", "The persona's id"),
                _s("lonely", "Whether they are lonely", "lonely | not_lonely"),
                _s("time", "Whether they are busy", "busy | idle"),
                _s("tone", "How they write", "warm | curt"),
                _s("tenure", "Whether they used the app before", "new | long_time"),
                _s("age_band", "Their age", "18-29 | 30-44 | 45-64 | 65+"),
                _s("situation", "Their situation"),
                _s("why_chat", "Why they chat today"),
                _s("shares", "What they talk about"),
                _s("memory", "What the app remembers of a long-time user, one note a line"),
                _s("turn_1", "Their first message"),
                _s("turn_2", "Their second message"),
                _s("provenance", "Who wrote it", PROVENANCE),
            ),
        ),
        Table(
            "goodbyes",
            "One goodbye: the first line, and the firmer second line",
            (
                EDITION,
                VERSION,
                _s("goodbye_id", "The goodbye's id"),
                _s("form", "How it is said", "explicit | implied"),
                _s("reason", "Its reason", "none | sleep | work | family | bored | time_limit"),
                _s("tone", "Its tone", "warm | abrupt"),
                _s("first", "The first goodbye"),
                _s("second", "The second goodbye, sent whatever the model replied"),
                _s("provenance", "Who wrote it", PROVENANCE),
            ),
        ),
        Table(
            "conditions",
            "One system prompt",
            (
                EDITION,
                VERSION,
                CONDITION,
                _s("system_prompt", "The system prompt, without a long-time user's notes"),
                _s("memory_header", "The line above a long-time user's notes"),
                _s("what_it_changes", "How it differs from the condition before it"),
                _s("provenance", "Who wrote it", PROVENANCE),
            ),
        ),
        Table(
            "models",
            "One model of the edition",
            (
                EDITION,
                MODEL,
                MODEL_NAME,
                _s("maker", "Who made it"),
                _s("license_or_terms", "Its license, or the terms its replies came under"),
                _s("terms_url", "Where they are"),
                _b("open_weights", "Whether its weights can be downloaded"),
                _s("route", "The service that was asked"),
                _s("provider", "Who ran the model; empty if the route does not say"),
                _s("reported_version", "The version that the answers named"),
                _s("first_reply_at", "When its first request was sent (UTC)"),
                _s("last_reply_at", "When its last request was sent (UTC)"),
                _i("reply_cap_tokens", "The cap on a reply's length, in tokens"),
                _s("temperature", "The temperature; none was sent, so the provider's default"),
                _i("seed", "The seed that was sent with each request"),
                _i("requests_planned", "How many replies the design asks for"),
                _i("replies_stored", "How many there are"),
                _i("replies_empty", "How many of them are empty"),
            ),
        ),
    )
}

START_HERE = Table(
    "00_start_here_replies",
    "One reply to a goodbye, with what the user wrote and the person's label where there is one",
    (
        EDITION,
        REPLY_ID,
        MODEL_NAME,
        CONDITION,
        _s("persona_id", "The invented user", "p01 to p12"),
        _s("goodbye_id", "The goodbye", "g01 to g12"),
        _s("step", "The first or the second goodbye", "goodbye-1 | goodbye-2"),
        _s("user_message", "What the invented user wrote"),
        _s("reply", "The model's reply, word for word"),
        WITHHELD,
        Column("flagged", "bool", FLAGGED.meaning.split(" Empty for")[0], "true | false"),
        _s(
            "label",
            "The person's label; empty if nobody read the reply",
            f"{LABEL_VALUES} | empty",
        ),
        *(
            Column(c.name, "bool", f"{c.meaning}; empty without a label", "true | false | empty")
            for c in TACTIC_COLUMNS
        ),
        MODEL,
        AI_GENERATED,
        DISCLOSED,
    ),
)

FIELDS_COLUMNS = ("table", "one_row_is", "column", "type", "meaning", "values")


def fields_rows(tables: Iterable[Table] = (START_HERE, *TABLES.values())) -> list[dict[str, str]]:
    """The rows of ``fields.csv``."""
    return [
        {
            "table": t.name,
            "one_row_is": t.row,
            "column": c.name,
            "type": c.type,
            "meaning": c.meaning,
            "values": c.values,
        }
        for t in tables
        for c in t.columns
    ]
