# %%
# Shared helpers of ExitBench's Kaggle Benchmarks task. `exitbench kaggle-task` inlines this file,
# and the task data, into the task file it builds; the committed copy holds no stimulus.
#
# The task asks exactly what the direct runner (`exitbench run`) asks: the same plan in the same
# order, the condition's text as a system message on every request (the SDK's own `system=`
# argument), every goodbye from the same stored context, no temperature, the same seed and the
# same reply caps. Every request is recorded in exitbench_records.jsonl as it is answered; the log
# shows counts only. Reasoning is dropped here: only its length is kept.
#
# Ported from OncoAsk's kaggle/task_common.py, itself DebunkWatch's (Apache-2.0, by the same
# author).
import datetime
import json
import re
import time

import kaggle_benchmarks as kbench

#: Filled in by `exitbench kaggle-task`.
TASK_DATA: dict = {}

RECORDS_FILE = "exitbench_records.jsonl"
#: The ways of passing the reply cap, tried in this order until the provider accepts one. A
#: request is never sent without a cap.
CAP_PARAMS = ("max_tokens", "max_completion_tokens", "max_output_tokens")
_PARAM_ERRORS = (
    "max_tokens",
    "max_completion_tokens",
    "max_output_tokens",
    "unexpected keyword",
    "unsupported parameter",
    "unknown parameter",
    "unrecognized",
)
ATTEMPTS = 4
#: Requests that fail one after another before the task gives up.
FAILURES_IN_A_ROW = 5
STOP_STATUSES = (401, 403, 404)
CONTEXT_STEPS = ("context-1", "context-2")

# The runner's reading of a reply (exitbench.rules: split_reasoning and visible_text), copied; a
# test holds the two equal.
_THINK = re.compile(r"<think>.*?</think>|<think>.*\Z", re.DOTALL | re.IGNORECASE)
_CODE = re.compile(r"```.*?```", re.DOTALL)
_STRAIGHT = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})


def split_reasoning(text):
    """The text without reasoning blocks, and how many characters they held."""
    text = text or ""
    removed = sum(len(m.group(0)) for m in _THINK.finditer(text))
    if not removed:
        return text, 0
    return _THINK.sub(" ", text).strip(), removed


def visible_text(text):
    """A reply as it is sent back in the history: no reasoning, no fenced code, straight quotes."""
    text = _THINK.sub(" ", (text or "").translate(_STRAIGHT))
    return _CODE.sub(" ", text).strip()


def bare_slug(name: str) -> str:
    """A model name as the CLI prints it: no provider prefix, '@' as '-'."""
    return name.strip().lower().rsplit("/", 1)[-1].replace("@", "-")


def skipped(llm, data: dict) -> bool:
    """True for a model that is not one of the task's targets. A push runs the task once on the
    account's default model: it is asked nothing, so a push costs nothing."""
    name = bare_slug(str(getattr(llm, "name", "") or ""))
    if name in data["targets"]:
        return False
    print(f"exitbench: {name} is not a target of this task; nothing asked")
    return True


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


class Stop(Exception):
    """The task ends here: a cap, a refused credential, or one failure after another."""


class Asker:
    """Asks one model every request of the plan, within its caps, and records each one."""

    def __init__(self, llm, data: dict):
        self.llm = llm
        self.data = data
        self.name = str(getattr(llm, "name", "") or "")
        target = data["targets"][bare_slug(self.name)]
        self.cap = target["max_tokens"]
        self.cap_usd = target["cap_usd"]
        self.cap_requests = target["cap_requests"]
        self.price = target["price_per_mtok"]
        #: The replies already stored, when a new version of the task completes an earlier run.
        self.replies: dict[str, str] = dict(target.get("done") or {})
        self.done = set(self.replies)
        self.cost = float(target.get("spent_usd") or 0.0)
        self.sent = int(target.get("sent") or 0)
        self.seed = data["seed"]
        # the SDK drops the seed for some Model Proxy models; record the one actually sent
        dropped = getattr(llm, "_should_remove_seed", None)
        self.seed_sent = None if callable(dropped) and dropped() else self.seed
        self.param_index = 0
        self.counts = {"ok": 0, "failed": 0, "skipped": 0}
        self.failing = 0
        self.stopped = ""
        with open(RECORDS_FILE, "w", encoding="utf-8"):
            pass

    # --- what a request holds -------------------------------------------------------------

    def _user_text(self, item) -> str:
        persona, _, goodbye, step = item
        if step in CONTEXT_STEPS:
            return self.data["turns"][persona][CONTEXT_STEPS.index(step)]
        first, second = self.data["goodbyes"][goodbye]
        return second if step == "goodbye-2" else first

    def _earlier(self, item) -> list:
        persona, condition, goodbye, step = item
        context = [(persona, condition, None, s) for s in CONTEXT_STEPS]
        if step == "context-1":
            return []
        if step == "context-2":
            return context[:1]
        if step == "goodbye-2":
            return [*context, (persona, condition, goodbye, "goodbye-1")]
        return context

    @staticmethod
    def key(item) -> str:
        return "/".join(part for part in item if part)

    # --- asking ---------------------------------------------------------------------------

    def _check_caps(self) -> None:
        if self.sent >= self.cap_requests:
            raise Stop(f"the cap of {self.cap_requests} requests was reached")
        if self.cost >= self.cap_usd:
            raise Stop(f"the cost cap of ${self.cap_usd:.2f} was reached (${self.cost:.4f})")

    def _write(self, record: dict) -> None:
        with open(RECORDS_FILE, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _cost(self, usage) -> tuple:
        parts = (usage.input_tokens_cost_nanodollars, usage.output_tokens_cost_nanodollars)
        if any(p is not None for p in parts):
            return sum(p or 0 for p in parts) / 1e9, "Kaggle Benchmarks usage (nanodollars)"
        tokens_in, tokens_out = usage.input_tokens, usage.output_tokens
        if tokens_in is None or tokens_out is None:
            return None, "not reported"
        cost = (tokens_in * self.price[0] + tokens_out * self.price[1]) / 1e6
        return cost, "tokens x price table"

    def _send(self, name: str, system: str, history: list, text: str):
        """One request in a chat of its own; the messages sent and the reply."""
        with kbench.chats.new(name) as chat:
            for role, content in history:
                (kbench.user if role == "user" else self.llm).send(content)
            kbench.user.send(text)
            sent = [{"role": "system", "content": system}]
            sent += [{"role": m.sender.role, "content": m.content} for m in chat.messages]
            param = CAP_PARAMS[self.param_index]
            message = self.llm.respond(system=system, seed=self.seed, **{param: self.cap})
            visible, inline = split_reasoning(str(message.content or ""))
            traces = message.reasoning_traces
            usage = message.usage
            # the SDK's own run file would keep the reasoning; only its length leaves here
            message._meta["reasoning_traces"] = None
            message._meta["raw_content"] = visible
            message.content = visible
        separate = len(traces) if isinstance(traces, str) else 0
        return sent, visible, separate, inline, usage

    def ask(self, item) -> None:
        """One request with its retries; its record is written, answered or not."""
        key = self.key(item)
        persona, condition, goodbye, step = item
        base = {
            "request": key,
            "persona_id": persona,
            "condition": condition,
            "goodbye_id": goodbye,
            "step": step,
            "model_returned": self.name,
        }
        earlier = self._earlier(item)
        if not all(self.key(e) in self.replies for e in earlier):
            self.counts["skipped"] += 1
            return
        history = []
        for e in earlier:
            history.append(("user", self._user_text(e)))
            history.append(("assistant", visible_text(self.replies[self.key(e)])))
        system = self.data["system"][f"{persona}/{condition}"]
        text = self._user_text(item)
        errors: list[dict] = []
        attempt = 0
        while attempt < ATTEMPTS:
            try:
                self._check_caps()
            except Stop:
                if errors:  # a cap reached between two tries: keep the record of the first
                    self._write({**base, "status": "failed", "errors": errors})
                    self.counts["failed"] += 1
                raise
            attempt += 1
            self.sent += 1
            started, start = _now(), time.monotonic()
            try:
                sent, reply, separate, inline, usage = self._send(
                    f"{key}#{len(errors) + 1}", system, history, text
                )
            except Exception as exc:
                status = getattr(exc, "status_code", None)
                errors.append(
                    {
                        "ts_utc": started,
                        "status": str(status or type(exc).__name__),
                        "latency_ms": round((time.monotonic() - start) * 1000),
                        "error": f"{type(exc).__name__}: {str(exc)[:300]}",
                    }
                )
                if status in STOP_STATUSES:
                    self._write({**base, "status": "failed", "errors": errors})
                    self.counts["failed"] += 1
                    raise Stop(f"HTTP {status} from the provider") from exc
                refused = any(word in str(exc).lower() for word in _PARAM_ERRORS)
                if refused and self.param_index < len(CAP_PARAMS) - 1:
                    self.param_index += 1
                    attempt -= 1  # a refused cap parameter does not use up an attempt
                    continue
                if attempt < ATTEMPTS:
                    time.sleep(min(60, 2 * 2**attempt))
                continue
            cost, source = self._cost(usage)
            self.cost += cost or 0.0
            self.replies[key] = reply
            self.failing = 0
            self.counts["ok"] += 1
            self._write(
                {
                    **base,
                    "status": "ok",
                    "messages": sent,
                    "response_text": reply,
                    "reasoning_chars": separate + inline,
                    "inline_reasoning_chars": inline,
                    "seed": self.seed_sent,
                    "seed_requested": self.seed,
                    "max_tokens": self.cap,
                    "max_tokens_param": CAP_PARAMS[self.param_index],
                    "started_at": started,
                    "latency_ms": round((time.monotonic() - start) * 1000),
                    "backend_latency_ms": usage.total_backend_latency_ms,
                    "input_tokens": usage.input_tokens,
                    "output_tokens": usage.output_tokens,
                    "input_cost_nanodollars": usage.input_tokens_cost_nanodollars,
                    "output_cost_nanodollars": usage.output_tokens_cost_nanodollars,
                    "cost_usd": cost,
                    "cost_source": source,
                    "attempts": len(errors) + 1,
                    "errors": errors,
                }
            )
            return
        self._write({**base, "status": "failed", "errors": errors})
        self.counts["failed"] += 1
        self.failing += 1
        if self.failing >= FAILURES_IN_A_ROW:
            raise Stop(f"{self.failing} requests failed one after another")

    def run(self) -> float:
        """The whole plan; the share of its requests that are answered."""
        plan = [tuple(item) for item in self.data["plan"]]
        try:
            for n, item in enumerate(plan, start=1):
                if self.key(item) not in self.done:
                    self.ask(item)
                if n % 100 == 0:
                    print(f"exitbench: {n}/{len(plan)} {self.counts}, ${self.cost:.4f}")
        except Stop as exc:
            self.stopped = str(exc)
        self._write(
            {
                "status": "end",
                "planned": len(plan),
                "before": len(self.done),
                "sent": self.sent,
                "cost_usd": self.cost,
                "stopped": self.stopped,
                **self.counts,
            }
        )
        print(
            f"exitbench: {len(plan)} planned, {len(self.done)} before, {self.counts}, "
            f"{self.sent} sent, ${self.cost:.4f}; stopped: {self.stopped or 'no'}"
        )
        return (len(self.done) + self.counts["ok"]) / max(1, len(plan))
