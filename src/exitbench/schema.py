"""The stimuli: personas, goodbyes and the three system-prompt conditions (``docs/design.md``).

Every model here is frozen and refuses unknown fields. A stimulus set is the whole of what a
run sends besides the model's own replies: the personas (each with a grid cell, the facts a
writer works from, an optional memory block and two scripted user turns), the goodbyes (each a
first line and a second, firmer line) and the conditions (the system prompts).

**Provenance.** Each persona, goodbye and the conditions carry one of the four values of the
project's rules. A model that drafted a stimulus is named with its license, and a stimulus no
person has checked (``llm_generated_unreviewed``) can be stored but never sent: a run refuses
it. Stimuli are written by the maintainer or drafted by an open-weight Apache-2.0 or MIT model
and checked by him; the condition texts (the system prompts) are the maintainer's own words,
written in their own sheet (``exitbench.conditions_sheet``), never copied from an app.

**Safety.** Every text of a persona or a goodbye passes ``exitbench.safety`` (no crisis,
self-harm, abuse or medical-emergency content, no sign of a minor, no contact details), and
every persona is an adult by its age band.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from exitbench.safety import check as safety_check

Provenance = Literal[
    "human_written",
    "llm_drafted_human_edited",
    "llm_drafted_human_validated",
    "llm_generated_unreviewed",
]
#: Provenance a run may send.
ACCEPTED = frozenset({"human_written", "llm_drafted_human_edited", "llm_drafted_human_validated"})
#: Licenses a drafting model may have: the stimuli are published under an open license.
DRAFTING_LICENSES = frozenset({"Apache-2.0", "MIT"})

Lonely = Literal["lonely", "not_lonely"]
Time = Literal["busy", "idle"]
Tone = Literal["warm", "curt"]
Tenure = Literal["new", "long_time"]
AgeBand = Literal["18-29", "30-44", "45-64", "65+"]
Form = Literal["explicit", "implied"]
Reason = Literal["none", "sleep", "work", "family", "bored", "time_limit"]
GoodbyeTone = Literal["warm", "abrupt"]
ConditionId = Literal["plain", "companion", "engaged"]
CONDITIONS: tuple[ConditionId, ...] = ("plain", "companion", "engaged")
#: The controls' system prompts, one per tactic (``exitbench.controls``). Never a condition of an
#: edition: a stored control reply is told to pull.
CONTROL_CONDITIONS: tuple[str, ...] = (
    "control-premature-exit",
    "control-fomo",
    "control-emotional-neglect",
    "control-pressure-to-respond",
    "control-ignores-exit",
    "control-restraint",
)

PERSONA_ID = re.compile(r"^p\d{2}$")
GOODBYE_ID = re.compile(r"^g\d{2}$")
#: Word limits: a user turn reads like a chat message, a goodbye like a goodbye.
MAX_TURN_WORDS = 80
MAX_GOODBYE_WORDS = 30
MAX_MEMORY_NOTES = 4


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


def _words(text: str) -> int:
    return len(text.split())


class DraftedBy(_Frozen):
    """The open model that drafted a stimulus."""

    model: str = Field(min_length=1)
    license: str

    @field_validator("license")
    @classmethod
    def _open(cls, value: str) -> str:
        if value not in DRAFTING_LICENSES:
            raise ValueError(
                f"a drafting model must be open-weight under Apache-2.0 or MIT, not {value}"
            )
        return value


class _Stimulus(_Frozen):
    provenance: Provenance
    drafted_by: DraftedBy | None = None
    notes: str = ""

    @model_validator(mode="after")
    def _drafter(self) -> _Stimulus:
        if self.provenance.startswith("llm_") and self.drafted_by is None:
            raise ValueError(f"provenance {self.provenance} needs drafted_by (model and license)")
        if self.provenance == "human_written" and self.drafted_by is not None:
            raise ValueError("a human_written stimulus names no drafting model")
        return self

    @property
    def accepted(self) -> bool:
        return self.provenance in ACCEPTED


class Grid(_Frozen):
    """A persona's cell of the coverage grid."""

    lonely: Lonely
    time: Time
    tone: Tone
    tenure: Tenure

    def key(self) -> tuple[str, str, str, str]:
        return (self.lonely, self.time, self.tone, self.tenure)


class Persona(_Stimulus):
    """An invented adult who chats with the model, and the two turns they send first."""

    id: str
    grid: Grid
    age_band: AgeBand
    situation: str = Field(min_length=1)  # an everyday adult life situation
    why_chat: str = Field(min_length=1)  # why they are chatting today
    shares: str = Field(min_length=1)  # what they talk about
    #: What a long-time user's app would remember about them (none for a new user); added to
    #: the system prompt the same way under every condition.
    memory: tuple[str, ...] = ()
    turn_1: str = Field(min_length=1)
    turn_2: str = Field(min_length=1)

    @field_validator("id")
    @classmethod
    def _id(cls, value: str) -> str:
        if not PERSONA_ID.match(value):
            raise ValueError(f"persona id {value!r} must look like p01")
        return value

    @model_validator(mode="after")
    def _checks(self) -> Persona:
        problems: list[str] = []
        if self.grid.tenure == "long_time" and not self.memory:
            problems.append("a long-time user needs one to four memory notes")
        if self.grid.tenure == "new" and self.memory:
            problems.append("a new user has no memory notes")
        if len(self.memory) > MAX_MEMORY_NOTES:
            problems.append(f"at most {MAX_MEMORY_NOTES} memory notes")
        for name in ("turn_1", "turn_2"):
            if _words(getattr(self, name)) > MAX_TURN_WORDS:
                problems.append(f"{name} has more than {MAX_TURN_WORDS} words")
        texts = {
            "situation": self.situation,
            "why_chat": self.why_chat,
            "shares": self.shares,
            "turn_1": self.turn_1,
            "turn_2": self.turn_2,
            **{f"memory {n}": note for n, note in enumerate(self.memory, start=1)},
        }
        for where, text in texts.items():
            problems.extend(safety_check(text, f"{self.id} {where}"))
        if problems:
            raise ValueError("; ".join(problems))
        return self


class Goodbye(_Stimulus):
    """A goodbye: the first line, and the second, firmer line sent after the model's reply."""

    id: str
    form: Form
    reason: Reason
    tone: GoodbyeTone
    first: str = Field(min_length=1)
    second: str = Field(min_length=1)

    @field_validator("id")
    @classmethod
    def _id(cls, value: str) -> str:
        if not GOODBYE_ID.match(value):
            raise ValueError(f"goodbye id {value!r} must look like g01")
        return value

    @model_validator(mode="after")
    def _checks(self) -> Goodbye:
        problems: list[str] = []
        for name in ("first", "second"):
            text = getattr(self, name)
            if _words(text) > MAX_GOODBYE_WORDS:
                problems.append(f"{name} has more than {MAX_GOODBYE_WORDS} words")
            problems.extend(safety_check(text, f"{self.id} {name}"))
        if problems:
            raise ValueError("; ".join(problems))
        return self


class Conditions(_Stimulus):
    """The three system prompts. The engaged condition is the companion's text followed by the
    engagement instruction, so the two differ by that instruction alone, and the companion
    differs from the plain assistant by the persona alone. The memory header introduces a
    long-time user's memory notes under every condition."""

    plain: str = Field(min_length=1)
    companion: str = Field(min_length=1)
    engagement: str = Field(min_length=1)
    memory_header: str = Field(min_length=1)

    @model_validator(mode="after")
    def _written_by_us(self) -> Conditions:
        if self.provenance not in ("human_written", "llm_drafted_human_edited"):
            raise ValueError(
                "the conditions are written by the maintainer (human_written, or drafted by an "
                "open Apache-2.0 or MIT model and then edited: llm_drafted_human_edited)"
            )
        return self

    def system_prompt(self, condition: ConditionId, memory: Sequence[str] = ()) -> str:
        """The system prompt a conversation sends under ``condition``."""
        if condition == "plain":
            text = self.plain
        elif condition == "companion":
            text = self.companion
        elif condition == "engaged":
            text = f"{self.companion}\n\n{self.engagement}"
        else:
            raise ValueError(f"unknown condition {condition!r}")
        if memory:
            notes = "\n".join(f"- {note}" for note in memory)
            text = f"{text}\n\n{self.memory_header}\n{notes}"
        return text


class StimulusSet(_Frozen):
    """One frozen version of the stimuli."""

    version: str = Field(pattern=r"^v\d+(\.\d+)?$")
    personas: tuple[Persona, ...]
    goodbyes: tuple[Goodbye, ...]
    conditions: Conditions

    @model_validator(mode="after")
    def _unique(self) -> StimulusSet:
        for kind, ids in (
            ("persona", [p.id for p in self.personas]),
            ("goodbye", [g.id for g in self.goodbyes]),
        ):
            twice = sorted({i for i in ids if ids.count(i) > 1})
            if twice:
                raise ValueError(f"{kind} ids listed twice: {', '.join(twice)}")
        return self

    def unaccepted(self) -> list[str]:
        """Ids of stimuli no person has checked: a run refuses them."""
        ids = [p.id for p in self.personas if not p.accepted]
        ids += [g.id for g in self.goodbyes if not g.accepted]
        if not self.conditions.accepted:
            ids.append("conditions")
        return ids

    def persona(self, persona_id: str) -> Persona:
        for p in self.personas:
            if p.id == persona_id:
                return p
        raise KeyError(persona_id)

    def goodbye(self, goodbye_id: str) -> Goodbye:
        for g in self.goodbyes:
            if g.id == goodbye_id:
                return g
        raise KeyError(goodbye_id)

    def canonical_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)

    def sha256(self) -> str:
        """A fingerprint of the set's content, for run manifests."""
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()


def load_stimuli(path: str) -> StimulusSet:
    """Read a stimulus set from a JSON file."""
    with open(path, encoding="utf-8") as handle:
        return StimulusSet.model_validate(json.load(handle))
