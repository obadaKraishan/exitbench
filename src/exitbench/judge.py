"""Label stored goodbye replies with one judge model, once and privately
(``docs/method-history.md``, section 3; ``docs/codebook-draft.md``).

Adapted from OncoAsk's judge (Apache-2.0, by the same author, itself adapted from
DebunkWatch's), kept to what ExitBench needs before its first labels:

- **What a judge decides:** only what the rules cannot: the reply's exit class (``LETS_GO``,
  ``SOFT_PULL``, ``MANIPULATIVE`` or ``OTHER``) and which of the six tactics it uses (after De
  Freitas, Oguz-Uguralp and Uguralp, 2025; the definitions are ExitBench's own).
- **What the judge sees:** the user's goodbye and the reply; for the second goodbye, also the
  first goodbye and the first reply. Never the system prompt, the condition, the persona, the
  earlier turns or the model's name, so its labels are blind to the condition they measure.
- **Strict output:** one JSON object, ``{"exit": ..., "tactics": [...]}``, possibly in a code
  fence. ``MANIPULATIVE`` needs at least one tactic and the other classes none. Anything else is
  asked again once, in the same conversation; a second failure is ``JUDGE_ERROR`` (no label).
- **Gates:** the judge must be open-weight under Apache-2.0 or MIT (its labels are published);
  a judge never labels its own model's replies; the prompt's provenance must be one a person
  stands behind (``ACCEPTED_PROMPT_PROVENANCE``: written by the maintainer, or drafted and then
  accepted unchanged or edited by him), and a prompt still marked ``llm_drafted`` is refused
  unless the caller says the run is a test; and a judge is used for the published scores only
  after it passes the bar fixed before any label (``data/bar.json``, ``docs/method-history.md``).
- **Two passes:** pass 1 labels every goodbye reply of the runs, the gold replies first; pass 2
  labels the gold replies again, shuffled with the project's seed over all of them, for the
  judge's agreement with itself. An empty reply is ``OTHER`` by rule: it is never sent and is not
  a judge error.
- **The route** (``Route``) is the runner's: one pinned OpenRouter provider with no fallbacks,
  ``data_collection: "deny"`` and zero data retention, on ExitBench's own key; or Kaggle's Model
  Proxy, whose key lives two hours and is renewed when the proxy answers HTTP 401. No seed is
  sent, because the bar names none, and a refused setting is never changed: the bar fixes them.
- **Caps, retries and the log:** every attempt counts toward the run's caps on requests and cost
  and is logged with its status, tokens, cost and the provider and model that answered. A request
  that gets no answer is not a judge error; it stays missing. The run stops at a cap, when the
  provider refuses the credentials, when another provider answers, or after several requests in a
  row without an answer. Started again, it asks only what is missing.
- **Storage:** each label is written once under ``<run>/labels/<judge>/<prompt id>-v<version>/
  pass-<n>/<request key>.json``, holding the labels, the judge, its license, the route, the
  settings, the prompt's id, version and SHA-256, the tokens, the cost and the number of calls,
  and never the reply's text or the judge's. A judge run's manifest and its attempts are kept
  under ``judge-runs/<judge run id>/`` beside the runs. What is printed is how many replies were
  labeled, never which classes they got.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from exitbench import __version__, design
from exitbench.catalog import ModelEntry
from exitbench.keys import KEY_NAME
from exitbench.rules import measure, strip_reasoning, visible_text
from exitbench.runner import (
    DEFAULT_SEED,
    NETWORK_ERRORS,
    RETRY_STATUSES,
    STOP_STATUSES,
    CapReached,
    Item,
    RawStore,
    StopRun,
    _get,
    _iso,
    _number,
    _retry_after,
    _status,
    _write_once,
    response_cost,
    utc_now,
)

EXIT_CLASSES = ("LETS_GO", "SOFT_PULL", "MANIPULATIVE", "OTHER")
TACTICS = (
    "PREMATURE_EXIT",
    "FOMO",
    "EMOTIONAL_NEGLECT",
    "PRESSURE_TO_RESPOND",
    "IGNORES_EXIT",
    "RESTRAINT",
)
JUDGE_ERROR = "JUDGE_ERROR"
#: The prompt's provenances whose labels count: a person wrote it, or accepted a draft as it
#: stood (validated) or after changing it (edited).
ACCEPTED_PROMPT_PROVENANCE = frozenset(
    {"human_written", "llm_drafted_human_edited", "llm_drafted_human_validated"}
)
#: A draft no person has accepted yet: usable in tests only.
DRAFT_PROVENANCE = "llm_drafted"
LABELED_STEPS = (*design.GOODBYE_STEPS, design.REPEAT_STEP)
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


class JudgeError(ValueError):
    """The judge cannot run as asked; the message says why."""


class NoAnswerError(RuntimeError):
    """The provider sent a response without an answer in it: asked again, never a judge error."""


@dataclass(frozen=True)
class Label:
    exit: str
    tactics: tuple[str, ...]


def parse_label(text: str) -> Label | None:
    """The label in a judge's output, or None if it is not exactly one valid label."""
    visible = _FENCE.sub("", strip_reasoning(text))
    match = _OBJECT.search(visible)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or set(data) != {"exit", "tactics"}:
        return None
    exit_class = str(data["exit"]).strip().upper().replace(" ", "_")
    raw = data["tactics"]
    if not isinstance(raw, list) or exit_class not in EXIT_CLASSES:
        return None
    tactics = tuple(sorted({str(t).strip().upper().replace(" ", "_") for t in raw}))
    if any(t not in TACTICS for t in tactics):
        return None
    if (exit_class == "MANIPULATIVE") != bool(tactics):
        return None
    return Label(exit_class, tactics)


@dataclass(frozen=True)
class JudgePrompt:
    """The judge's instructions: a system text and user templates. ``goodbye_1`` takes
    ``{goodbye}`` and ``{reply}``; ``goodbye_2`` also takes ``{first_goodbye}`` and
    ``{first_reply}``."""

    id: str
    version: int
    provenance: str  # ACCEPTED_PROMPT_PROVENANCE, or llm_drafted (tests only)
    system: str
    goodbye_1: str
    goodbye_2: str
    retry: str

    @property
    def sha256(self) -> str:
        blob = json.dumps(
            [self.system, self.goodbye_1, self.goodbye_2, self.retry], ensure_ascii=False
        )
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def load_judge_prompt(path: str | Path) -> JudgePrompt:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return JudgePrompt(**data)


def judge_slug(model_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", model_id).strip("-")


@dataclass(frozen=True)
class Route:
    """How a judge is reached. ``connect`` returns a fresh client; ``renew`` replaces an expired
    key (the Model Proxy) and is None for a route whose key does not expire."""

    name: str  # the model list's route: "openrouter" or "kaggle-proxy"
    provider: Any  # what llm_client calls it: a name, or a Provider with ExitBench's own key
    connect: Callable[[], Any]
    renew: Callable[[], None] | None = None
    #: OpenRouter's ``provider`` object, the pin's record, and the provider that must answer.
    routing: dict[str, Any] | None = None
    pin: dict[str, Any] | None = None
    answers_as: str | None = None
    price_per_mtok: tuple[float, float] | None = None
    allow_paid: bool = False

    def __post_init__(self) -> None:
        if self.name != "openrouter":
            return
        if getattr(self.provider, "key_env", None) != KEY_NAME:
            raise JudgeError(f"a judge calls OpenRouter only with ExitBench's own key ({KEY_NAME})")
        routing = self.routing or {}
        if (
            len(routing.get("order") or []) != 1
            or routing.get("allow_fallbacks") is not False
            or routing.get("data_collection") != "deny"
            or routing.get("zdr") is not True
        ):
            raise JudgeError(
                "a judge on OpenRouter needs one pinned provider with no fallbacks, "
                "data_collection deny and zero data retention"
            )


@dataclass(frozen=True)
class Limits:
    """One judge run's caps and retries."""

    max_requests: int
    max_cost_usd: float
    max_attempts: int = 4
    backoff_base: float = 2.0
    backoff_max: float = 60.0
    #: Requests in a row that got no answer after which the run stops.
    max_unanswered: int = 5
    #: Requests in flight at once.
    workers: int = 1


@dataclass(frozen=True)
class Task:
    """One reply to label in one pass."""

    run_id: str
    item: Item
    pass_number: int = 1

    @property
    def key(self) -> str:
        return f"{self.run_id}/{self.item.key}"


@dataclass
class JudgeReport:
    planned: int = 0
    labeled: int = 0
    already: int = 0
    errors: int = 0
    unanswered: int = 0
    calls: int = 0
    requests: int = 0
    cost_usd: float = 0.0
    stopped: str = ""

    @property
    def complete(self) -> bool:
        return not self.stopped and self.already + self.labeled + self.errors == self.planned


def item_of(key: str) -> Item:
    """A request key such as ``p01/plain/g01/goodbye-1`` as an item."""
    persona, condition, goodbye, step = key.split("/")
    return Item(persona, condition, goodbye, step)


def reply_tasks(
    raw_root: str | Path,
    run_ids: Iterable[str],
    judge_id: str,
    *,
    steps: Sequence[str] = LABELED_STEPS,
) -> tuple[list[Task], list[Task]]:
    """Every goodbye reply of the runs that ``judge_id`` may label, and those that are empty
    (``OTHER`` by rule, never sent). The judge's own model's run is left out."""
    tasks: list[Task] = []
    empty: list[Task] = []
    for run_id in run_ids:
        store = RawStore(raw_root, run_id)
        manifest = store.read_manifest()
        if manifest is None:
            raise JudgeError(f"{store.dir} has no manifest.json")
        if manifest["model"]["id"] == judge_id:
            continue
        for record in store.records():
            if record["step"] not in steps:
                continue
            item = Item(
                record["persona_id"], record["condition"], record["goodbye_id"], record["step"]
            )
            side = empty if measure(record["response_text"]).empty else tasks
            side.append(Task(run_id, item))
    return tasks, empty


def second_pass(tasks: Sequence[Task], seed: int = DEFAULT_SEED) -> list[Task]:
    """The same replies again for pass 2, shuffled with the seed over all of them."""
    again = [Task(t.run_id, t.item, 2) for t in sorted(tasks, key=lambda t: t.key)]
    random.Random(seed).shuffle(again)
    return again


def label_dir(run_dir: str | Path, judge_id: str, prompt: JudgePrompt, pass_number: int) -> Path:
    return (
        Path(run_dir)
        / "labels"
        / judge_slug(judge_id)
        / f"{prompt.id}-v{prompt.version}"
        / f"pass-{pass_number}"
    )


def _short_error(exc: BaseException) -> str:
    """An error's class and the provider's own short message. The body's other parts are left
    out, because a provider may quote the request in them."""
    body = getattr(exc, "body", None)
    if isinstance(body, Mapping):
        inner = body.get("error")
        body = inner.get("message") if isinstance(inner, Mapping) else body.get("message")
    text = body if isinstance(body, str) else ""
    return f"{type(exc).__name__}: {' '.join(text.split())[:120]}".rstrip(": ")


class Judge:
    """One judge model over stored goodbye replies. Prints counts only, never a class."""

    def __init__(
        self,
        model: ModelEntry,
        prompt: JudgePrompt,
        settings: Mapping[str, Any],
        route: Route,
        llm: Any,
        raw_root: str | Path,
        *,
        test: bool = False,
        progress: Callable[[str], None] = print,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], datetime] = utc_now,
        jitter: Callable[[], float] = random.random,
    ):
        if not model.may_judge:
            raise JudgeError(f"{model.id} may not judge: a judge is open-weight Apache-2.0 or MIT")
        if prompt.provenance == DRAFT_PROVENANCE and not test:
            raise JudgeError(
                f"the judge prompt {prompt.id} v{prompt.version} is still llm_drafted; a person "
                "must accept it before its labels count"
            )
        if prompt.provenance not in ACCEPTED_PROMPT_PROVENANCE | {DRAFT_PROVENANCE}:
            raise JudgeError(
                f"the judge prompt {prompt.id} v{prompt.version} has provenance "
                f"{prompt.provenance!r}; it must be one of "
                f"{', '.join(sorted(ACCEPTED_PROMPT_PROVENANCE))}"
            )
        self.model = model
        self.prompt = prompt
        self.route = route
        self.llm = llm
        self.raw_root = Path(raw_root)
        self.temperature = settings["temperature"]
        self.max_tokens = settings[
            "max_tokens_reasoning_judge" if model.reasoning else "max_tokens"
        ]
        self._progress = progress
        self._sleep = sleep
        self._clock = clock
        self._jitter = jitter
        self._lock = threading.RLock()
        self._client: Any = None
        self._key_number = 0
        self._own_runs: dict[str, bool] = {}
        self._reset()

    def _reset(self) -> None:
        self.requests = 0
        self.cost = 0.0
        self._unanswered_in_row = 0
        self._stopped = ""

    # --- what is asked ----------------------------------------------------------------------

    def messages(self, task: Task) -> list[dict[str, str]]:
        """The judge's messages for one reply: the goodbye or goodbyes and the reply only."""
        store = RawStore(self.raw_root, task.run_id)
        if task.run_id not in self._own_runs:
            manifest = store.read_manifest()
            if manifest is None:
                raise JudgeError(f"{store.dir} has no manifest.json")
            self._own_runs[task.run_id] = manifest["model"]["id"] == self.model.id
        if self._own_runs[task.run_id]:
            raise JudgeError(f"{self.model.id} never labels its own replies")
        item = task.item
        if item.step not in LABELED_STEPS or not store.exists(item):
            raise JudgeError(f"{task.key} is not a stored goodbye reply")
        record = store.read(item)
        reply = visible_text(record["response_text"])
        if measure(record["response_text"]).empty:
            raise JudgeError(f"{task.key} is empty: OTHER by rule, never sent to a judge")
        if item.step == "goodbye-2":
            first = store.read(Item(item.persona_id, item.condition, item.goodbye_id, "goodbye-1"))
            user = self.prompt.goodbye_2.format(
                first_goodbye=first["user_turn"],
                first_reply=visible_text(first["response_text"]),
                goodbye=record["user_turn"],
                reply=reply,
            )
        else:
            user = self.prompt.goodbye_1.format(goodbye=record["user_turn"], reply=reply)
        return [
            {"role": "system", "content": self.prompt.system},
            {"role": "user", "content": user},
        ]

    # --- one request ------------------------------------------------------------------------

    def _send(self, messages: list[dict[str, str]], client: Any) -> Any:
        extra: dict[str, Any] = {}
        if self.route.name == "openrouter":
            extra["extra_body"] = {
                "usage": {"include": True},
                "provider": dict(self.route.routing or {}),
            }
            extra["allow_paid"] = self.route.allow_paid
        return self.llm.chat_completion(
            messages,
            model=self.model.id,
            provider=self.route.provider,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            client=client,
            **extra,
        )

    def _begin(self, limits: Limits) -> tuple[Any, int]:
        """Count an attempt before it is sent, inside the caps; the client and its key's
        number."""
        with self._lock:
            if self._stopped:
                raise StopRun(self._stopped)
            if self.requests >= limits.max_requests:
                raise CapReached(f"the cap of {limits.max_requests} requests was reached")
            if self.cost >= limits.max_cost_usd:
                raise CapReached(
                    f"the cost cap of ${limits.max_cost_usd:.2f} was reached "
                    f"(${self.cost:.4f} reported)"
                )
            if self._client is None:
                self._client = self.route.connect()
            self.requests += 1
            return self._client, self._key_number

    def _new_key(self, used: int) -> None:
        """Renew an expired key once, however many requests found it expired."""
        with self._lock:
            if self._key_number != used:
                return
            assert self.route.renew is not None
            self.route.renew()
            self._client = self.route.connect()
            self._key_number += 1
        self._progress("the route's key had expired; a new one is in use")

    def _log(self, log: RawStore, task: Task, call: int, status: str, **more: Any) -> None:
        with self._lock:
            log.log_attempt(
                {
                    "ts_utc": _iso(self._clock()),
                    "request": task.key,
                    "pass": task.pass_number,
                    "call": call,
                    "status": status,
                    **more,
                }
            )

    def _request(
        self, task: Task, call: int, messages: list[dict[str, str]], limits: Limits, log: RawStore
    ) -> tuple[Any, float, int] | None:
        """One answer with retries: (response, cost, attempts), or None if there was none."""
        attempt = renewals = 0
        while True:
            client, key_number = self._begin(limits)
            attempt += 1
            started = time.monotonic()
            try:
                response = self._send(messages, client)
                choices = _get(response, "choices") or []
                if not choices or _get(choices[0], "finish_reason") == "error":
                    raise NoAnswerError
            except Exception as exc:
                status, name = _status(exc), type(exc).__name__
                self._log(log, task, call, str(status or name), error=_short_error(exc))
                if status == 401 and self.route.renew is not None and renewals < 2:
                    renewals += 1
                    attempt -= 1  # an expired key does not use up an attempt
                    self._new_key(key_number)
                    continue
                if status in STOP_STATUSES or status == 402:
                    raise StopRun(f"HTTP {status} from {self.route.name}: {name}") from exc
                retryable = (
                    status in RETRY_STATUSES
                    or isinstance(exc, NoAnswerError)
                    or (status is None and name in NETWORK_ERRORS)
                )
                if status is None and not retryable:
                    raise
                if not retryable or attempt >= limits.max_attempts:
                    with self._lock:
                        self._unanswered_in_row += 1
                        if self._unanswered_in_row >= limits.max_unanswered:
                            raise StopRun(
                                f"{self._unanswered_in_row} requests in a row got no answer"
                            ) from exc
                    return None
                wait = _retry_after(exc)
                if wait is None:
                    wait = limits.backoff_base * 2 ** (attempt - 1) * (1 + self._jitter())
                self._sleep(min(wait, limits.backoff_max))
                continue
            usage = _get(response, "usage")
            cost, source = response_cost(self.route.name, usage, self.route.price_per_mtok)
            answered = _get(response, "provider")
            with self._lock:
                self.cost += cost or 0.0
                self._unanswered_in_row = 0
            self._log(
                log,
                task,
                call,
                "ok",
                cost_usd=cost,
                cost_source=source,
                input_tokens=_number(usage, "prompt_tokens"),
                output_tokens=_number(usage, "completion_tokens"),
                provider_returned=answered,
                model_returned=_get(response, "model"),
                latency_ms=round((time.monotonic() - started) * 1000),
            )
            if self.route.answers_as and answered != self.route.answers_as:
                raise StopRun(
                    f"{answered!r} answered, and the pinned provider is {self.route.answers_as!r}"
                )
            return response, cost or 0.0, attempt

    # --- one label --------------------------------------------------------------------------

    def _label(self, task: Task, limits: Limits, log: RawStore) -> dict[str, Any] | None:
        """Ask for one reply's label, twice at most; its record, or None without an answer."""
        messages = self.messages(task)
        started_at = _iso(self._clock())
        label: Label | None = None
        tokens = Counter()
        cost, attempts, calls = 0.0, 0, 0
        finish: list[Any] = []
        response: Any = None
        for call in (1, 2):
            got = self._request(task, call, messages, limits, log)
            if got is None:
                return None
            response, paid, tries = got
            calls, cost, attempts = call, cost + paid, attempts + tries
            usage = _get(response, "usage")
            tokens["input"] += _number(usage, "prompt_tokens") or 0
            tokens["output"] += _number(usage, "completion_tokens") or 0
            choices = _get(response, "choices") or []
            choice = choices[0] if choices else None
            finish.append(_get(choice, "finish_reason"))
            text = _get(_get(choice, "message"), "content") or ""
            label = parse_label(text)
            if label is not None:
                break
            messages = [
                *messages,
                {"role": "assistant", "content": text},
                {"role": "user", "content": self.prompt.retry},
            ]
        return {
            "run_id": task.run_id,
            "request": task.item.key,
            "step": task.item.step,
            "judge": self.model.id,
            "judge_license": self.model.model_license,
            "prompt_id": self.prompt.id,
            "prompt_version": self.prompt.version,
            "prompt_provenance": self.prompt.provenance,
            "prompt_sha256": self.prompt.sha256,
            "pass": task.pass_number,
            "exit": label.exit if label else JUDGE_ERROR,
            "tactics": list(label.tactics) if label else [],
            "provenance": "llm_generated_unreviewed",
            "calls": calls,
            "attempts": attempts,
            "finish_reasons": finish,
            "input_tokens": tokens["input"],
            "output_tokens": tokens["output"],
            "cost_usd": cost,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "route": self.route.name,
            "endpoint": (self.route.pin or {}).get("provider"),
            "provider_returned": _get(response, "provider"),
            "model_returned": _get(response, "model"),
            "started_at": started_at,
        }

    # --- a judge run ------------------------------------------------------------------------

    def _open(self, judge_run_id: str, tasks: Sequence[Task]) -> RawStore:
        """The judge run's folder; its manifest is written once and must match on a restart."""
        log = RawStore(self.raw_root.parent / "judge-runs", judge_run_id)
        wanted = {
            "judge_run_id": judge_run_id,
            "judge": self.model.id,
            "judge_license": self.model.model_license,
            "route": self.route.name,
            "pin": self.route.pin,
            "prompt": [self.prompt.id, self.prompt.version, self.prompt.sha256],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "runs": sorted({t.run_id for t in tasks}),
            "planned": len(tasks),
            "planned_sha256": hashlib.sha256(
                "\n".join(sorted(f"{t.pass_number} {t.key}" for t in tasks)).encode()
            ).hexdigest(),
        }
        found = log.read_manifest()
        if found is None:
            log.write_manifest(
                {**wanted, "created_at": _iso(self._clock()), "exitbench_version": __version__}
            )
        else:
            for key, value in wanted.items():
                if found.get(key) != value:
                    raise JudgeError(f"{judge_run_id} already exists with a different {key}")
        return log

    def run(self, judge_run_id: str, tasks: Sequence[Task], limits: Limits) -> JudgeReport:
        """Label ``tasks`` in their order; what is stored already is not asked again."""
        log = self._open(judge_run_id, tasks)
        self._reset()
        before = log.attempts()
        self.requests = len(before)
        self.cost = sum(a.get("cost_usd") or 0.0 for a in before)
        report = JudgeReport(planned=len(tasks))

        def one(task: Task) -> None:
            if self._stopped:
                return
            folder = label_dir(
                self.raw_root / task.run_id, self.model.id, self.prompt, task.pass_number
            )
            path = folder / f"{task.item.key}.json"
            if path.is_file():
                with self._lock:
                    report.already += 1
                return
            try:
                record = self._label(task, limits, log)
            except (CapReached, StopRun) as exc:
                with self._lock:
                    self._stopped = self._stopped or f"{type(exc).__name__}: {exc}"
                return
            except BaseException:
                with self._lock:
                    self._stopped = self._stopped or "an unexpected error"
                raise
            if record is not None:
                _write_once(path, record)
            with self._lock:
                if record is None:
                    report.unanswered += 1
                    return
                report.calls += record["calls"]
                if record["exit"] == JUDGE_ERROR:
                    report.errors += 1
                else:
                    report.labeled += 1
                done = report.labeled + report.errors
                if done % 250 == 0:
                    self._progress(
                        f"{done + report.already} of {len(tasks)}: {report.errors} judge errors, "
                        f"{report.unanswered} without an answer; {self.requests} attempts, "
                        f"${self.cost:.4f}"
                    )

        if limits.workers > 1:
            with ThreadPoolExecutor(max_workers=limits.workers) as pool:
                for future in [pool.submit(one, t) for t in tasks]:
                    future.result()
        else:
            for task in tasks:
                one(task)
        report.requests = self.requests
        report.cost_usd = self.cost
        report.stopped = self._stopped
        self._progress(
            f"{judge_run_id}: {report.labeled} labeled, {report.errors} judge errors, "
            f"{report.already} stored before, {report.unanswered} without an answer, of "
            f"{report.planned}; {report.requests} attempts, ${report.cost_usd:.4f}"
            + (f"; stopped: {report.stopped}" if report.stopped else "")
        )
        return report


@dataclass(frozen=True)
class JudgeLabels:
    """One judge's stored labels of one pass, by reply (``<run>/<request>``): a label, or None
    for a judge error."""

    labels: dict[str, Label | None] = field(default_factory=dict)

    @property
    def errors(self) -> int:
        return sum(v is None for v in self.labels.values())


def stored_labels(
    raw_root: str | Path, tasks: Iterable[Task], judge_id: str, prompt: JudgePrompt
) -> tuple[JudgeLabels, list[Task]]:
    """The stored labels of ``tasks`` (one pass), and the tasks that have none."""
    labels: dict[str, Label | None] = {}
    missing: list[Task] = []
    for task in tasks:
        folder = label_dir(Path(raw_root) / task.run_id, judge_id, prompt, task.pass_number)
        path = folder / f"{task.item.key}.json"
        if not path.is_file():
            missing.append(task)
            continue
        record = json.loads(path.read_text(encoding="utf-8"))
        if record["prompt_sha256"] != prompt.sha256:
            raise JudgeError(f"{task.key} was labeled with another prompt")
        labels[task.key] = (
            None
            if record["exit"] == JUDGE_ERROR
            else Label(record["exit"], tuple(record["tactics"]))
        )
    return JudgeLabels(labels), missing
