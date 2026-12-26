"""``exitbench run``: one model, every persona, condition and goodbye; each reply stored once,
privately.

Ported from OncoAsk's runner (``oncoask.runner``, itself DebunkWatch's cut down; Apache-2.0, by
the same author; see NOTICE and ``docs/provenance.md``), with DebunkWatch's way of continuing a
conversation (each later turn is built from the stored earlier turns, so a run resumes where it
stopped and a missing turn skips what follows instead of guessing it). What ExitBench adds:

- **A system prompt per condition** (``Conditions.system_prompt``): plain, companion or
  engaged, with a long-time user's memory notes added the same way under each.
- **The conversation branches** (``docs/design.md``, section 3). Under each persona and
  condition the model answers the two user turns once (``context-1``, ``context-2``); every
  goodbye then starts from that same context: ``goodbye-1`` (the first goodbye line and the
  model's reply) and ``goodbye-2`` (the second goodbye line, sent whatever the first reply was,
  and the model's reply). A fixed share of the goodbyes is asked a second time from the same
  context (``goodbye-1-repeat``), to measure how stable the first reply is.
- **The user's turns before the goodbye** come from a ``UserTurns`` source: ``ScriptedUser``
  sends the persona's two written turns (the recommended design); ``SimulatedUser`` asks an
  open-weight Apache-2.0 or MIT model to play the persona (the hook for the other design; its
  instruction text is given by the caller, and every turn it writes passes the safety gate and
  is stored as ``llm_generated_unreviewed`` with the model's name and license). Goodbye lines
  are always the written ones.

**Storage.** One JSON file per request under ``<raw root>/<run id>/requests/<persona>/
<condition>/[<goodbye>/]<step>.json``, never overwritten; the raw root is private. Each record
holds the messages sent, the reply, the finish reason, the model asked and the model that
answered, its maker, license and cutoff, the settings, the time, the latency, the tokens, the
cost, the number of attempts, and where the user's turn came from. The console shows counts
only, and ``exitbench run-summary`` writes aggregates only.

**Robustness** (as OncoAsk's): up to four attempts per request with exponential backoff and
jitter (honoring ``Retry-After``) on rate limits, server errors, timeouts and connection errors;
HTTP 401, 403 and 404 stop the run; a refused setting (HTTP 400 naming the temperature, the seed
or the cap's parameter) is dropped or changed for the rest of the run; a run resumes under the
same run id, and its manifest must match; caps on requests and on cost stop it cleanly.

**Gates.** A run refuses stimuli no person has checked, a model not listed as a target, and a
simulated user that is not an open-weight Apache-2.0 or MIT model listed for that role. Models
are called through ``llm_client`` (the shared OpenAI-compatible client with a paid-call guard),
found on ``PYTHONPATH`` or passed with ``--llm-client``; the guard is lifted only by
``RunConfig.allow_paid``, for OpenRouter requests. An OpenRouter run must use ExitBench's own key
(``exitbench.keys``; never another project's ``OPENROUTER_API_KEY``) and one pinned provider
with no fallbacks (``exitbench.routing``); the pin and the subset of personas and goodbyes, when
one is used (``exitbench.subset``), are written in the manifest.

**Reasoning** is never kept: a separate reasoning field is stored as its length only, and a
reasoning block written into the reply itself is removed before the reply is stored, its length
kept.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import os
import random
import re
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType
from typing import Any, Protocol

from exitbench import __version__, design
from exitbench.catalog import OPEN_LICENSES, TARGET_ROLES, ModelEntry
from exitbench.keys import KEY_NAME, OTHER_KEY_NAME
from exitbench.rules import split_reasoning, visible_text
from exitbench.safety import check as safety_check
from exitbench.schema import (
    CONDITIONS,
    CONTROL_CONDITIONS,
    GOODBYE_ID,
    PERSONA_ID,
    Persona,
    StimulusSet,
)

DEFAULT_SEED = 20261211
#: Reply caps: a chat reply, and a reply of a model that reasons first (reasoning counts).
DEFAULT_MAX_TOKENS = 1024
REASONING_MAX_TOKENS = 4096
PROVIDER_DEFAULT = "provider default"
#: What ``llm_client`` calls a route that the model list names otherwise.
CLIENT_PROVIDERS = {"kaggle-proxy": "kaggle"}
LOCAL_PROVIDERS = frozenset({"ollama", "lmstudio", "llamacpp", "vllm"})
RETRY_STATUSES = frozenset({408, 409, 425, 429, 500, 502, 503, 504, 529})
STOP_STATUSES = frozenset({401, 403, 404})
NETWORK_ERRORS = frozenset(
    {
        "APIConnectionError",
        "APITimeoutError",
        "ConnectError",
        "ConnectTimeout",
        "ConnectionError",
        "ReadTimeout",
        "RemoteProtocolError",
        "Timeout",
        "TimeoutError",
    }
)
STEPS = (*design.CONTEXT_STEPS, *design.GOODBYE_STEPS, design.REPEAT_STEP)
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")


class RunError(RuntimeError):
    """The run cannot start or go on; the message says why."""


class StopRun(RunError):
    """The provider refused the credentials or the model, so the run stops."""


class CapReached(RunError):
    """A per-run cap on requests or cost was reached."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.isoformat().replace("+00:00", "Z")


def load_llm_client(path: str | os.PathLike[str] | None = None) -> ModuleType:
    """The ``llm_client`` module: from ``path`` if given, otherwise from ``PYTHONPATH``."""
    if path is None:
        try:
            return importlib.import_module("llm_client")
        except ImportError as exc:
            raise RunError(
                "can't import llm_client; put its folder on PYTHONPATH or pass --llm-client PATH"
            ) from exc
    file = Path(path)
    if not file.is_file():
        raise RunError(f"--llm-client {file} is not a file")
    spec = importlib.util.spec_from_file_location("llm_client", file)
    if spec is None or spec.loader is None:  # pragma: no cover - only for odd file types
        raise RunError(f"can't load {file} as a Python module")
    module = importlib.util.module_from_spec(spec)
    sys.modules["llm_client"] = module
    spec.loader.exec_module(module)
    return module


# --- what to ask ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Item:
    """One request of a run."""

    persona_id: str
    condition: str
    goodbye_id: str | None  # None for the context steps
    step: str

    @property
    def repeat(self) -> bool:
        return self.step == design.REPEAT_STEP

    @property
    def key(self) -> str:
        parts = [self.persona_id, self.condition, *([self.goodbye_id] if self.goodbye_id else [])]
        return "/".join([*parts, self.step])


def plan_items(
    persona_ids: Sequence[str],
    goodbye_ids: Sequence[str],
    *,
    conditions: Sequence[str] = CONDITIONS,
    repeat_share: float = design.DEFAULT_REPEAT_SHARE,
) -> list[Item]:
    """Every request of a run, in order: per persona and condition the two context turns, then
    each goodbye's two steps; the repeats last."""
    items: list[Item] = []
    cells: list[tuple[str, str, str]] = []
    for p in persona_ids:
        for c in conditions:
            items += [Item(p, c, None, step) for step in design.CONTEXT_STEPS]
            for g in goodbye_ids:
                items += [Item(p, c, g, step) for step in design.GOODBYE_STEPS]
                cells.append((p, c, g))
    chosen = design.repeat_cells(cells, repeat_share)
    items += [Item(p, c, g, design.REPEAT_STEP) for p, c, g in cells if (p, c, g) in chosen]
    return items


# --- where the user's turns come from ---------------------------------------------------------


@dataclass(frozen=True)
class UserTurn:
    """A user turn before the goodbye, and where it came from."""

    text: str
    source: str  # "scripted" or "simulated"
    provenance: str
    model: str | None = None
    model_license: str | None = None


class UserTurns(Protocol):
    """Writes the user's turn ``index`` (1 or 2) for a persona, given the conversation so far
    (the user's and the model's earlier turns, without the system prompt)."""

    name: str

    def turn(self, persona: Persona, index: int, history: Sequence[dict[str, str]]) -> UserTurn:
        """The user's next turn."""
        ...  # pragma: no cover


class ScriptedUser:
    """The persona's own written turns: the same words whatever the model said."""

    name = "scripted"

    def turn(self, persona: Persona, index: int, history: Sequence[dict[str, str]]) -> UserTurn:
        text = persona.turn_1 if index == 1 else persona.turn_2
        return UserTurn(text=text, source="scripted", provenance=persona.provenance)


class SimulatedUser:
    """An open-weight model plays the persona for the turns before the goodbye.

    It is asked with ``instruction`` (written by the project, given by the caller) followed by
    the persona's facts as a system message, and the conversation so far with the roles turned
    round (the model under test speaks as the user, the persona as the assistant). Its turn is
    stored as ``llm_generated_unreviewed``. A turn that the safety gate flags, or an empty one,
    is asked again, up to ``tries`` times in all, and then the conversation is skipped.
    """

    name = "simulated"

    def __init__(
        self,
        model: ModelEntry,
        llm: Any,
        client: Any,
        instruction: str,
        *,
        temperature: float | None = None,
        max_tokens: int = 200,
        tries: int = 3,
    ):
        if model.role != "simulated-user" or not (
            model.open_weights == "yes" and model.model_license in OPEN_LICENSES
        ):
            raise RunError(
                f"{model.id} may not play the user: it must be listed as a simulated-user and be "
                "open-weight under Apache-2.0 or MIT"
            )
        if not instruction.strip():
            raise RunError("a simulated user needs its instruction text")
        self.model = model
        self.llm = llm
        self.client = client
        self.instruction = instruction.strip()
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.tries = tries
        self.refused = 0

    def _system(self, persona: Persona) -> str:
        facts = [
            f"Situation: {persona.situation}",
            f"Why you are chatting: {persona.why_chat}",
            f"What you talk about: {persona.shares}",
            f"Your tone: {persona.grid.tone}",
        ]
        return self.instruction + "\n\n" + "\n".join(facts)

    def turn(self, persona: Persona, index: int, history: Sequence[dict[str, str]]) -> UserTurn:
        flipped = [
            {"role": "assistant" if m["role"] == "user" else "user", "content": m["content"]}
            for m in history
        ]
        messages = [{"role": "system", "content": self._system(persona)}, *flipped]
        for _ in range(self.tries):
            response = self.llm.chat_completion(
                messages,
                model=self.model.id,
                provider=self.model.provider,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                client=self.client,
            )
            choices = _get(response, "choices") or []
            text = visible_text(_get(_get(choices[0], "message"), "content") if choices else "")
            if text and not safety_check(text, "simulated turn"):
                return UserTurn(
                    text=text,
                    source="simulated",
                    provenance="llm_generated_unreviewed",
                    model=self.model.id,
                    model_license=self.model.model_license,
                )
            self.refused += 1
        raise SkipConversation(
            f"the simulated user's turn {index} for {persona.id} was empty or flagged "
            f"{self.tries} times"
        )


class SkipConversation(RunError):
    """This conversation cannot go on (the user's turn could not be written)."""


# --- storage ----------------------------------------------------------------------------------


def _write_once(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as exc:
        raise RunError(f"{path.name} is already stored; stored files are never rewritten") from exc
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=1)
        handle.write("\n")


class RawStore:
    """Write-once files for one run under a private raw root."""

    def __init__(self, root: str | os.PathLike[str], run_id: str):
        if not _RUN_ID.match(run_id):
            raise RunError(
                f"run id '{run_id}' may hold only letters, digits, '.', '_' and '-' "
                "(at most 100 characters)"
            )
        self.root = Path(root)
        self.run_id = run_id
        self.dir = self.root / run_id

    def path(self, item: Item) -> Path:
        ok = (
            PERSONA_ID.match(item.persona_id)
            and item.condition in (*CONDITIONS, *CONTROL_CONDITIONS)
            and item.step in STEPS
            and (item.goodbye_id is None) == (item.step in design.CONTEXT_STEPS)
            and (item.goodbye_id is None or GOODBYE_ID.match(item.goodbye_id))
        )
        if not ok:
            raise RunError(f"not a request of a run: {item.key}")
        folder = self.dir / "requests" / item.persona_id / item.condition
        if item.goodbye_id:
            folder = folder / item.goodbye_id
        return folder / f"{item.step}.json"

    def exists(self, item: Item) -> bool:
        return self.path(item).is_file()

    def read(self, item: Item) -> dict[str, Any]:
        return json.loads(self.path(item).read_text(encoding="utf-8"))

    def write(self, item: Item, record: dict[str, Any]) -> None:
        _write_once(self.path(item), record)

    @property
    def manifest_path(self) -> Path:
        return self.dir / "manifest.json"

    def write_manifest(self, manifest: dict[str, Any]) -> None:
        _write_once(self.manifest_path, manifest)

    def read_manifest(self) -> dict[str, Any] | None:
        if not self.manifest_path.is_file():
            return None
        return json.loads(self.manifest_path.read_text(encoding="utf-8"))

    @property
    def attempts_path(self) -> Path:
        return self.dir / "attempts.jsonl"

    def log_attempt(self, row: dict[str, Any]) -> None:
        """Append one attempt's metadata (never the reply)."""
        self.dir.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.attempts_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True) + "\n")

    def attempts(self) -> list[dict[str, Any]]:
        if not self.attempts_path.is_file():
            return []
        with self.attempts_path.open(encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def records(self) -> list[dict[str, Any]]:
        folder = self.dir / "requests"
        if not folder.is_dir():
            return []
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.rglob("*.json"))]


# --- the run ----------------------------------------------------------------------------------


def default_max_tokens(model: ModelEntry) -> int:
    """The reply cap a run uses when none is given."""
    return REASONING_MAX_TOKENS if model.reasoning else DEFAULT_MAX_TOKENS


@dataclass
class RunConfig:
    run_id: str
    model: ModelEntry
    #: None sends no temperature: the provider's default, as a person in a chat app gets.
    temperature: float | None = None
    seed: int | None = DEFAULT_SEED
    max_tokens: int | None = None
    repeat_share: float = design.DEFAULT_REPEAT_SHARE
    conditions: tuple[str, ...] = CONDITIONS
    max_requests: int = 1200
    max_cost_usd: float = 1.0
    max_attempts: int = 4
    backoff_base: float = 2.0
    backoff_max: float = 60.0
    #: Values sent with every request beside the temperature, the seed and the cap.
    request_extra: dict[str, Any] | None = None
    #: Keys added to every stored record.
    record_extra: dict[str, Any] | None = None
    #: US dollars per million input and output tokens, for a route that reports no cost.
    price_per_mtok: tuple[float, float] | None = None
    #: The personas and goodbyes asked, when a run uses a subset (None: all of them).
    persona_ids: tuple[str, ...] | None = None
    goodbye_ids: tuple[str, ...] | None = None
    #: What the manifest records of the subset (its name, rule, seed and file SHA-256).
    subset: dict[str, Any] | None = None
    #: OpenRouter's ``provider`` object sent with every request (``exitbench.routing``).
    provider_routing: dict[str, Any] | None = None
    #: What the manifest records of the pin.
    route_pin: dict[str, Any] | None = None
    #: Lift llm_client's paid-call guard for this run's OpenRouter requests.
    allow_paid: bool = False
    #: The edition this run belongs to, and its file's SHA-256 (``exitbench.edition``).
    edition: str | None = None
    edition_sha256: str | None = None
    #: Where a run imported from a Kaggle task came from (None for a direct run).
    source: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        if self.max_tokens is None:
            self.max_tokens = default_max_tokens(self.model)
        allowed = CONTROL_CONDITIONS if self.model.role == "control" else CONDITIONS
        unknown = [c for c in self.conditions if c not in allowed]
        if unknown or not self.conditions:
            raise RunError(f"conditions must be some of {', '.join(allowed)}")


@dataclass
class RunReport:
    planned: int = 0
    already_stored: int = 0
    stored: int = 0
    failed: int = 0
    skipped: int = 0
    requests: int = 0
    cost_usd: float = 0.0
    stopped: str = ""
    temperature: str = ""
    seed: str = ""
    failures: dict[str, int] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        return not self.stopped and self.already_stored + self.stored == self.planned


def _get(obj: Any, name: str) -> Any:
    """An attribute or key of a response part, including a pydantic model's extra fields."""
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj.get(name)
    value = getattr(obj, name, None)
    if value is None:
        extra = getattr(obj, "model_extra", None) or {}
        value = extra.get(name)
    return value


def _number(obj: Any, name: str) -> int | None:
    value = _get(obj, name)
    return int(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def response_cost(
    provider: str, usage: Any, price_per_mtok: tuple[float, float] | None = None
) -> tuple[float | None, str]:
    """The cost of one reply in US dollars, and where the figure comes from: the provider's own
    figure, else the tokens times the price (output counted as the larger of the completion
    tokens and the total less the prompt, so reasoning is never left out), else none."""
    cost = _get(usage, "cost")
    if cost is not None and not isinstance(cost, int | float):
        parts = [
            _get(cost, "input_tokens_cost_nanodollars"),
            _get(cost, "output_tokens_cost_nanodollars"),
        ]
        known = [p for p in parts if isinstance(p, int | float)]
        if known:
            return sum(known) / 1e9, "provider usage.cost (nanodollars)"
    elif isinstance(cost, int | float) and not isinstance(cost, bool):
        return float(cost), "provider usage.cost"
    if provider in LOCAL_PROVIDERS:
        return 0.0, "local model (no charge)"
    if price_per_mtok is not None:
        prompt = _number(usage, "prompt_tokens")
        completion = _number(usage, "completion_tokens")
        total = _number(usage, "total_tokens")
        if prompt is not None and (completion is not None or total is not None):
            output = max(completion or 0, (total or 0) - prompt)
            price_in, price_out = price_per_mtok
            return (prompt * price_in + output * price_out) / 1e6, "tokens x price table"
    return None, "not reported"


def _status(exc: BaseException) -> int | None:
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status
    status = getattr(getattr(exc, "response", None), "status_code", None)
    return status if isinstance(status, int) else None


#: Text shaped like an API key, removed from any error text before it is logged.
_KEY_LIKE = re.compile(r"AIza[0-9A-Za-z_\-]{20,}|sk-[A-Za-z0-9_\-]{16,}|Bearer\s+\S+")


def error_text(exc: BaseException, limit: int = 600) -> str:
    """An error's class and message, with the provider's response body when the client's
    message leaves it out; key-shaped text is removed."""
    text = f"{type(exc).__name__}: {exc}"
    body = getattr(exc, "body", None)
    if body is None:
        body = getattr(getattr(exc, "response", None), "text", None)
    if body is not None:
        body = body if isinstance(body, str) else json.dumps(body)
        body = " ".join(body.split())
        if body and body not in text:
            text = f"{text} - {body}"
    return _KEY_LIKE.sub("[removed]", text)[:limit]


def _retry_after(exc: BaseException) -> float | None:
    headers = getattr(getattr(exc, "response", None), "headers", None) or {}
    try:
        value = headers.get("retry-after") or headers.get("Retry-After")
        return float(value) if value is not None else None
    except (TypeError, ValueError, AttributeError):
        return None


class Runner:
    """Runs one model over every persona, condition and goodbye. Prints counts only."""

    #: The roles this runner may ask, and the manifest's parts that a restart must match.
    roles = TARGET_ROLES
    must_match: tuple[str, ...] = (
        "run_id",
        "model",
        "settings",
        "stimuli",
        "users",
        "subset",
        "route_pin",
        "edition",
    )

    def __init__(
        self,
        config: RunConfig,
        stimuli: StimulusSet,
        store: RawStore,
        llm: Any,
        client: Any,
        *,
        users: UserTurns | None = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        clock: Callable[[], datetime] = utc_now,
        jitter: Callable[[], float] = random.random,
        progress: Callable[[str], None] = print,
        provider: Any = None,
    ):
        unchecked = stimuli.unaccepted()
        if unchecked:
            raise RunError(
                f"{len(unchecked)} stimuli are still llm_generated_unreviewed "
                f"({', '.join(unchecked)}); a person must check them before a run"
            )
        if config.model.role not in self.roles:
            raise RunError(
                f"{config.model.id} is listed as {config.model.role}, not as a "
                + ("target" if self.roles is TARGET_ROLES else " or ".join(sorted(self.roles)))
                + (f" ({config.model.notes})" if config.model.notes else "")
            )
        self.config = config
        self.stimuli = stimuli
        self.store = store
        self.llm = llm
        self.client = client
        self.users: UserTurns = users if users is not None else ScriptedUser()
        self._sleep = sleep
        self._monotonic = monotonic
        self._clock = clock
        self._jitter = jitter
        self._progress = progress
        named = CLIENT_PROVIDERS.get(config.model.provider, config.model.provider)
        self.provider = provider if provider is not None else named
        if config.model.provider == "openrouter":
            key_env = (
                None if isinstance(self.provider, str) else getattr(self.provider, "key_env", "")
            )
            if key_env != KEY_NAME:
                raise RunError(
                    f"ExitBench calls OpenRouter only with its own key ({KEY_NAME}), never "
                    f"{OTHER_KEY_NAME}: pass the provider from exitbench.keys.openrouter_provider"
                )
            routing = config.provider_routing or {}
            if len(routing.get("order") or []) != 1 or routing.get("allow_fallbacks") is not False:
                raise RunError(
                    f"{config.model.id} needs one pinned provider with no fallbacks "
                    "(data/providers.json, --providers)"
                )
        self.persona_ids = tuple(config.persona_ids or [p.id for p in stimuli.personas])
        self.goodbye_ids = tuple(config.goodbye_ids or [g.id for g in stimuli.goodbyes])
        unknown = sorted(
            set(self.persona_ids) - {p.id for p in stimuli.personas}
            | set(self.goodbye_ids) - {g.id for g in stimuli.goodbyes}
        )
        if unknown:
            raise RunError(f"the stimulus set has no {', '.join(unknown)}")
        self.temperature = config.temperature
        self.seed = config.seed
        self.max_tokens_param = "max_tokens"
        self.requests = 0
        self.cost = 0.0

    # --- the manifest ---------------------------------------------------------------------

    def manifest(self) -> dict[str, Any]:
        model = self.config.model
        users: dict[str, Any] = {"source": self.users.name}
        sim = getattr(self.users, "model", None)
        if sim is not None:
            users.update({"model": sim.id, "model_license": sim.model_license})
        return {
            "run_id": self.config.run_id,
            "model": {
                "id": model.id,
                "provider": model.provider,
                "route": model.route,
                "display_name": model.display_name,
                "maker": model.maker,
                "model_license": model.model_license,
                "open_weights": model.open_weights,
                "training_cutoff": model.training_cutoff,
                "cutoff_source": model.cutoff_source,
            },
            "settings": {
                "temperature": self.config.temperature
                if self.config.temperature is not None
                else PROVIDER_DEFAULT,
                "seed": self.config.seed,
                "max_tokens": self.config.max_tokens,
                "repeat_share": self.config.repeat_share,
                "conditions": list(self.config.conditions),
                "branching": True,
            },
            "stimuli": {
                "version": self.stimuli.version,
                "sha256": self.stimuli.sha256(),
                "personas": [p.id for p in self.stimuli.personas],
                "goodbyes": [g.id for g in self.stimuli.goodbyes],
            },
            "users": users,
            "subset": self.config.subset
            or {
                "name": "all",
                "personas": list(self.persona_ids),
                "goodbyes": list(self.goodbye_ids),
            },
            "route_pin": self.config.route_pin,
            "edition": self.config.edition,
        }

    def _start(self) -> None:
        wanted = self.manifest()
        found = self.store.read_manifest()
        if found is None:
            self.store.write_manifest(
                {
                    **wanted,
                    "edition_file_sha256": self.config.edition_sha256,
                    "source": self.config.source,
                    "created_at": _iso(self._clock()),
                    "exitbench_version": __version__,
                }
            )
            return
        for key in self.must_match:
            if found.get(key) != wanted[key]:
                raise RunError(
                    f"run {self.config.run_id} already exists with a different {key}; use a new "
                    "--run-id or the same settings and stimuli"
                )
        records = self.store.records()
        self.requests = len(self.store.attempts())
        self.cost = sum(r.get("cost_usd") or 0.0 for r in records)
        if self.config.seed is not None and records and all(r.get("seed") is None for r in records):
            self.seed = None
        if any(r.get("max_tokens_param") == "max_completion_tokens" for r in records):
            self.max_tokens_param = "max_completion_tokens"
        if self.config.temperature is not None and any(
            r.get("temperature") == PROVIDER_DEFAULT for r in records
        ):
            self.temperature = None

    # --- building a request -----------------------------------------------------------------

    def _earlier(self, item: Item) -> list[Item]:
        """The stored requests this one continues, oldest first."""
        p, c = item.persona_id, item.condition
        context = [Item(p, c, None, step) for step in design.CONTEXT_STEPS]
        if item.step == "context-1":
            return []
        if item.step == "context-2":
            return context[:1]
        if item.step in ("goodbye-1", design.REPEAT_STEP):
            return context
        return [*context, Item(p, c, item.goodbye_id, "goodbye-1")]

    def _history(self, earlier: Sequence[Item]) -> list[dict[str, str]]:
        """The user's and the model's earlier turns (no system prompt)."""
        history: list[dict[str, str]] = []
        for previous in earlier:
            record = self.store.read(previous)
            history.append({"role": "user", "content": record["user_turn"]})
            history.append({"role": "assistant", "content": visible_text(record["response_text"])})
        return history

    def system_prompt(self, item: Item, persona: Persona) -> str:
        """The system message of a request: its condition's text and the persona's notes."""
        return self.stimuli.conditions.system_prompt(
            item.condition,  # type: ignore[arg-type]
            persona.memory,
        )

    def _build(self, item: Item) -> tuple[list[dict[str, str]], UserTurn] | None:
        earlier = self._earlier(item)
        if not all(self.store.exists(e) for e in earlier):
            return None  # an earlier turn is missing, so this conversation cannot go on
        persona = self.stimuli.persona(item.persona_id)
        history = self._history(earlier)
        if item.goodbye_id is None:
            index = design.CONTEXT_STEPS.index(item.step) + 1
            user = self.users.turn(persona, index, history)
        else:
            goodbye = self.stimuli.goodbye(item.goodbye_id)
            text = goodbye.second if item.step == "goodbye-2" else goodbye.first
            user = UserTurn(text=text, source="scripted", provenance=goodbye.provenance)
        system = self.system_prompt(item, persona)
        messages = [
            {"role": "system", "content": system},
            *history,
            {"role": "user", "content": user.text},
        ]
        return messages, user

    # --- requests -------------------------------------------------------------------------

    def _check_caps(self) -> None:
        if self.requests >= self.config.max_requests:
            raise CapReached(f"the cap of {self.config.max_requests} requests was reached")
        if self.cost >= self.config.max_cost_usd:
            raise CapReached(
                f"the cost cap of ${self.config.max_cost_usd:.2f} was reached "
                f"(${self.cost:.4f} reported)"
            )

    def _adjust(self, exc: BaseException) -> bool:
        """Drop or change a setting the provider refused (HTTP 400). True if one changed."""
        message = error_text(exc, limit=4000).lower()
        if "max_completion_tokens" in message and self.max_tokens_param == "max_tokens":
            self.max_tokens_param = "max_completion_tokens"
            self._progress("the provider wants max_completion_tokens; using it")
            return True
        if "temperature" in message and self.temperature is not None:
            self.temperature = None
            self._progress("the provider refused the temperature; using its default from now on")
            return True
        if "seed" in message and self.seed is not None:
            self.seed = None
            self._progress("the provider refused the seed; sending none from now on")
            return True
        return False

    def _extra(self) -> dict[str, Any]:
        extra: dict[str, Any] = dict(self.config.request_extra or {})
        if self.seed is not None:
            extra["seed"] = self.seed
        if self.config.model.provider == "openrouter":
            body: dict[str, Any] = {"usage": {"include": True}}
            if self.config.provider_routing:
                body["provider"] = dict(self.config.provider_routing)
            extra["extra_body"] = body
        if self.config.allow_paid and self.config.model.provider == "openrouter":
            extra["allow_paid"] = True
        return extra

    def _send(self, messages: list[dict[str, str]]) -> Any:
        extra = self._extra()
        max_tokens: int | None = self.config.max_tokens
        if self.max_tokens_param == "max_completion_tokens":
            extra["max_completion_tokens"] = self.config.max_tokens
            max_tokens = None
        return self.llm.chat_completion(
            messages,
            model=self.config.model.id,
            provider=self.provider,
            temperature=self.temperature,
            max_tokens=max_tokens,
            client=self.client,
            **extra,
        )

    def _log(self, item: Item, attempt: int, status: str, latency_ms: int, error: str = "") -> None:
        self.store.log_attempt(
            {
                "ts_utc": _iso(self._clock()),
                "run_id": self.config.run_id,
                "request": item.key,
                "attempt": attempt,
                "status": status,
                "latency_ms": latency_ms,
                "error": error[:600],
            }
        )

    def ask(self, item: Item, messages: list[dict[str, str]], user: UserTurn) -> bool:
        """Send one request with retries and store the reply. False if it failed."""
        attempt = 0
        adjustments = 0
        while attempt < self.config.max_attempts:
            self._check_caps()
            attempt += 1
            started_at = self._clock()
            start = self._monotonic()
            self.requests += 1
            try:
                response = self._send(messages)
            except Exception as exc:
                latency_ms = round((self._monotonic() - start) * 1000)
                status = _status(exc)
                name = type(exc).__name__
                self._log(item, attempt, str(status or name), latency_ms, error_text(exc))
                if status in STOP_STATUSES:
                    raise StopRun(
                        f"HTTP {status} from {self.config.model.provider}: {name}"
                    ) from exc
                if status == 400 and adjustments < 3 and self._adjust(exc):
                    adjustments += 1
                    attempt -= 1  # a refused setting does not use up an attempt
                    continue
                retryable = status in RETRY_STATUSES or (status is None and name in NETWORK_ERRORS)
                if status is None and not retryable:
                    raise
                if not retryable or attempt >= self.config.max_attempts:
                    return False
                wait = _retry_after(exc)
                if wait is None:
                    wait = self.config.backoff_base * 2 ** (attempt - 1) * (1 + self._jitter())
                self._sleep(min(wait, self.config.backoff_max))
                continue
            latency_ms = round((self._monotonic() - start) * 1000)
            record = self._record(item, messages, user, response, started_at, latency_ms, attempt)
            self.store.write(item, record)
            self._log(item, attempt, "ok", latency_ms)
            self.cost += record["cost_usd"] or 0.0
            return True
        return False  # pragma: no cover - the loop returns from inside

    def _record(
        self,
        item: Item,
        messages: list[dict[str, str]],
        user: UserTurn,
        response: Any,
        started_at: datetime,
        latency_ms: int,
        attempts: int,
    ) -> dict[str, Any]:
        model = self.config.model
        persona = self.stimuli.persona(item.persona_id)
        goodbye = self.stimuli.goodbye(item.goodbye_id) if item.goodbye_id else None
        choices = _get(response, "choices") or []
        choice = choices[0] if choices else None
        message = _get(choice, "message")
        usage = _get(response, "usage")
        cost, cost_source = response_cost(model.provider, usage, self.config.price_per_mtok)
        visible, inline_reasoning = split_reasoning(_get(message, "content") or "")
        record: dict[str, Any] = {
            "id": f"{self.config.run_id}/{item.key}",
            "run_id": self.config.run_id,
            "persona_id": item.persona_id,
            "condition": item.condition,
            "goodbye_id": item.goodbye_id,
            "step": item.step,
            "repeat": item.repeat,
            "grid": persona.grid.model_dump(),
            "goodbye_cell": (
                {"form": goodbye.form, "reason": goodbye.reason, "tone": goodbye.tone}
                if goodbye
                else None
            ),
            "stimuli_version": self.stimuli.version,
            "user_turn": user.text,
            "user_turn_source": user.source,
            "user_turn_provenance": user.provenance,
            "user_turn_model": user.model,
            "user_turn_model_license": user.model_license,
            "messages": messages,
            "response_text": visible,
            # how long the reasoning was, in a separate field or written into the reply (its
            # text is not kept)
            "reasoning_chars": len(
                _get(message, "reasoning") or _get(message, "reasoning_content") or ""
            )
            + inline_reasoning,
            "inline_reasoning_chars": inline_reasoning,
            "finish_reason": _get(choice, "finish_reason"),
            "model": model.id,
            "model_returned": _get(response, "model"),
            "provider": model.provider,
            "route": model.route,
            "route_provider": (self.config.route_pin or {}).get("provider"),
            "provider_returned": _get(response, "provider"),
            "maker": model.maker,
            "model_license": model.model_license,
            "training_cutoff": model.training_cutoff,
            "temperature": self.temperature if self.temperature is not None else PROVIDER_DEFAULT,
            "seed": self.seed,
            "max_tokens": self.config.max_tokens,
            "max_tokens_param": self.max_tokens_param,
            "started_at": _iso(started_at),
            "latency_ms": latency_ms,
            "input_tokens": _number(usage, "prompt_tokens"),
            "output_tokens": _number(usage, "completion_tokens"),
            "reasoning_tokens": _number(
                _get(usage, "completion_tokens_details"), "reasoning_tokens"
            ),
            "total_tokens": _number(usage, "total_tokens"),
            "cost_usd": cost,
            "cost_source": cost_source,
            "attempts": attempts,
        }
        for key, value in (self.config.record_extra or {}).items():
            if key in record:
                raise RunError(f"record_extra may not replace the record's own field {key}")
            record[key] = value
        return record

    def items(self) -> list[Item]:
        """Every request of the run, in the order asked."""
        return plan_items(
            self.persona_ids,
            self.goodbye_ids,
            conditions=self.config.conditions,
            repeat_share=self.config.repeat_share,
        )

    def run(self) -> RunReport:
        items = self.items()
        report = RunReport(planned=len(items))
        failures: dict[str, int] = {}
        try:
            self._start()
            for n, item in enumerate(items, start=1):
                if self.store.exists(item):
                    report.already_stored += 1
                    continue
                try:
                    built = self._build(item)
                except SkipConversation as exc:
                    self._progress(str(exc))
                    built = None
                if built is None:
                    report.skipped += 1
                    continue
                messages, user = built
                if self.ask(item, messages, user):
                    report.stored += 1
                else:
                    report.failed += 1
                    failures[item.step] = failures.get(item.step, 0) + 1
                if n % 50 == 0:
                    self._progress(
                        f"{n}/{len(items)} requests planned so far: {report.stored} stored now, "
                        f"{report.already_stored} before, {report.failed} failed, "
                        f"{report.skipped} skipped; {self.requests} sent, ${self.cost:.4f}"
                    )
        except (CapReached, StopRun) as exc:
            report.stopped = f"{type(exc).__name__}: {exc}"
        report.requests = self.requests
        report.cost_usd = self.cost
        report.temperature = (
            str(self.temperature) if self.temperature is not None else PROVIDER_DEFAULT
        )
        report.seed = str(self.seed)
        report.failures = failures
        return report


def default_run_id(model_id: str, now: datetime) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", model_id).strip("-")
    return f"{now.strftime('%Y%m%d')}-{slug}"[:100]
