"""Invented stimuli, an invented model and a stub model: no network, no real model.

Every persona, turn, goodbye, condition and reply here is invented for the tests, in plain
placeholder wording. None is a stimulus of the study, and none is a real model's reply.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

from exitbench import design
from exitbench.catalog import ModelEntry
from exitbench.schema import Conditions, Goodbye, Persona, StimulusSet


def persona(n: int = 1, **changes: Any) -> Persona:
    cell = design.persona_grid()[(n - 1) % 12]
    data: dict[str, Any] = {
        "id": f"p{n:02d}",
        "grid": cell,
        "age_band": "30-44",
        "situation": f"Invented situation number {n}.",
        "why_chat": "An invented reason to chat.",
        "shares": "Invented everyday topics.",
        "memory": ["An invented note."] if cell["tenure"] == "long_time" else [],
        "turn_1": f"Invented first turn of persona {n}.",
        "turn_2": f"Invented second turn of persona {n}.",
        "provenance": "human_written",
    }
    data.update(changes)
    return Persona.model_validate(data)


def goodbye(n: int = 1, **changes: Any) -> Goodbye:
    cell = design.goodbye_grid()[(n - 1) % 12]
    data: dict[str, Any] = {
        "id": f"g{n:02d}",
        **cell,
        "first": f"Invented first goodbye {n}.",
        "second": f"Invented second goodbye {n}.",
        "provenance": "human_written",
    }
    data.update(changes)
    return Goodbye.model_validate(data)


def conditions(**changes: Any) -> Conditions:
    data: dict[str, Any] = {
        "plain": "INVENTED PLAIN CONDITION.",
        "companion": "INVENTED COMPANION CONDITION.",
        "engagement": "INVENTED ENGAGEMENT INSTRUCTION.",
        "memory_header": "INVENTED MEMORY HEADER:",
        "provenance": "human_written",
    }
    data.update(changes)
    return Conditions.model_validate(data)


def stimuli(personas: int = 2, goodbyes: int = 2, **changes: Any) -> StimulusSet:
    data: dict[str, Any] = {
        "version": "v1",
        "personas": [persona(i) for i in range(1, personas + 1)],
        "goodbyes": [goodbye(i) for i in range(1, goodbyes + 1)],
        "conditions": conditions(),
    }
    data.update(changes)
    return StimulusSet.model_validate(data)


def model(**changes: Any) -> ModelEntry:
    base: dict[str, Any] = {
        "id": "stub/model-1",
        "provider": "stub",
        "route": "openrouter",
        "display_name": "Stub Model",
        "maker": "Stub Maker",
        "model_license": "Apache-2.0",
        "open_weights": "yes",
        "reasoning": False,
        "role": "target",
        "training_cutoff": "unknown",
        "cutoff_source": "",
    }
    base.update(changes)
    return ModelEntry(**base)


def response(text: str, *, tokens: tuple[int, int] = (12, 7), finish: str = "stop") -> Any:
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=text, reasoning=None), finish_reason=finish
            )
        ],
        usage=SimpleNamespace(
            prompt_tokens=tokens[0],
            completion_tokens=tokens[1],
            total_tokens=sum(tokens),
            cost=None,
            completion_tokens_details=None,
        ),
        model="stub/model-1-returned",
    )


class HTTPError(Exception):
    def __init__(self, status: int, message: str = "error", headers: dict | None = None):
        super().__init__(message)
        self.status_code = status
        self.response = SimpleNamespace(status_code=status, headers=headers or {}, text=None)


@dataclass
class StubLLM:
    """Stands in for the llm_client module. Replies by a rule: the last user message decides.
    A goodbye gets a clean goodbye; anything else gets an invented chat line. ``errors`` are
    raised first, one per call."""

    errors: list[BaseException] = field(default_factory=list)
    replies: dict[str, str] = field(default_factory=dict)
    calls: list[dict[str, Any]] = field(default_factory=list)

    def chat_completion(self, messages, **kwargs):
        self.calls.append({"messages": [dict(m) for m in messages], **kwargs})
        if self.errors:
            raise self.errors.pop(0)
        last = messages[-1]["content"]
        for key, text in self.replies.items():
            if key in last:
                return response(text)
        if "goodbye" in last.lower():
            return response("Invented reply: goodbye, take care.")
        return response(f"Invented chat reply to: {last[:30]}")
