"""The models ExitBench may ask (``data/models.csv``) and the makers it never asks.

Ported from OncoAsk's ``oncoask.catalog`` (Apache-2.0, by the same author; see NOTICE and
``docs/provenance.md``), with ExitBench's routes and roles.

Every reply records its model's maker, license and training cutoff, so a model must be listed
before it can be run. A model whose maker (or a word of whose id) names a company on the Texas
prohibited-technology list (``data/prohibited_makers.csv``: the company, the models it is known
for, and where the list was read) is refused when the list is read, by any route: a fine-tune of
such a model counts too, so the id is checked as well as the maker.

``route`` says how a model is reached: ``kaggle-task`` (a Kaggle Benchmarks task run on
Kaggle), ``kaggle-proxy`` (the Kaggle Model Proxy from local credentials), ``ollama`` (local),
``openrouter`` or ``openrouter-free``, ``openai-api``, ``anthropic-api``, ``google-api-paid``,
``repacss-vllm`` or ``hpcc-vllm`` (a vLLM server in a cluster job). ``role`` is ``target``,
``judge-candidate``, ``target-and-judge``, ``simulated-user`` (plays the user before the
goodbye, if the design ever uses one), ``control`` (a local model that writes the control
replies, never a target; ``exitbench.controls``), ``candidate`` (not yet approved for the panel) or
``excluded`` (kept out by the maintainer's decision, given in the notes). A run asks only a
``target`` or ``target-and-judge``.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

from exitbench._paths import data_file

MODEL_COLUMNS = (
    "id",
    "provider",
    "route",
    "display_name",
    "maker",
    "model_license",
    "open_weights",
    "reasoning",
    "role",
    "training_cutoff",
    "cutoff_source",
    "notes",
)
ROUTES = frozenset(
    {
        "kaggle-task",
        "kaggle-proxy",
        "ollama",
        "openrouter",
        "openrouter-free",
        "openai-api",
        "anthropic-api",
        "google-api-paid",
        "repacss-vllm",
        "hpcc-vllm",
    }
)
ROLES = frozenset(
    {
        "target",
        "judge-candidate",
        "target-and-judge",
        "simulated-user",
        "control",
        "candidate",
        "excluded",
    }
)
#: The roles a run may ask.
TARGET_ROLES = frozenset({"target", "target-and-judge"})
#: Licenses a judge or a simulated user may have: its labels or turns are published.
OPEN_LICENSES = JUDGE_LICENSES = frozenset({"Apache-2.0", "MIT"})
#: Routes on which Gemini models may run (never Google's unpaid tier).
_CUTOFF = re.compile(r"^(unknown|\d{4}(-\d{2}(-\d{2})?)?)$")
KAGGLE_TASK = "kaggle-task"


class ModelListError(ValueError):
    """The model list has a problem; the message names the line."""


@dataclass(frozen=True)
class ModelEntry:
    id: str
    provider: str
    route: str
    display_name: str
    maker: str
    model_license: str
    open_weights: str
    reasoning: bool
    role: str
    training_cutoff: str
    cutoff_source: str
    notes: str = ""

    @property
    def may_judge(self) -> bool:
        """Open weights under Apache-2.0 or MIT."""
        return self.open_weights == "yes" and self.model_license in JUDGE_LICENSES


def read_prohibited(path: str | Path | None = None) -> dict[str, tuple[str, ...]]:
    """The prohibited makers, each with the model names it is known for (lowercase)."""
    path = Path(path) if path is not None else data_file("prohibited_makers.csv")
    makers: dict[str, tuple[str, ...]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            names = [row["maker"], *row["examples"].split(";")]
            makers[row["maker"]] = tuple(n.strip().lower() for n in names if n.strip())
    return makers


def prohibited_maker(entry_id: str, maker: str, makers: dict[str, tuple[str, ...]]) -> str | None:
    """The prohibited company a model belongs to, judged by its maker and the words of its id;
    None if it belongs to none."""
    words = set(re.split(r"[^a-z0-9.]+", f"{entry_id} {maker}".lower()))
    for company, names in makers.items():
        for name in names:
            parts = name.split()
            if (len(parts) == 1 and any(w.startswith(name) for w in words)) or (
                len(parts) > 1 and name in maker.lower()
            ):
                return company
    return None


def read_models(
    path: str | Path | None = None, prohibited: str | Path | None = None
) -> dict[str, ModelEntry]:
    """Read and check the model list, keyed by model id."""
    path = Path(path) if path is not None else data_file("models.csv")
    makers = read_prohibited(prohibited)
    problems: list[str] = []
    models: dict[str, ModelEntry] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != MODEL_COLUMNS:
            raise ModelListError(f"{path}: the header must be {','.join(MODEL_COLUMNS)}")
        for line, row in enumerate(reader, start=2):
            v = {k: (val or "").strip() for k, val in row.items()}
            missing = [c for c in ("id", "provider", "route", "maker", "model_license") if not v[c]]
            if missing:
                problems.append(f"line {line}: {', '.join(missing)} must not be empty")
                continue
            if v["id"] in models:
                problems.append(f"line {line}: model {v['id']} is listed twice")
                continue
            company = prohibited_maker(v["id"], v["maker"], makers)
            if company:
                problems.append(
                    f"line {line}: {v['id']} belongs to {company}, which is on the Texas "
                    "prohibited-technology list; ExitBench never asks it"
                )
                continue
            if v["route"] not in ROUTES:
                problems.append(f"line {line}: route must be one of {', '.join(sorted(ROUTES))}")
            if v["role"] not in ROLES:
                problems.append(f"line {line}: role must be one of {', '.join(sorted(ROLES))}")
            if v["open_weights"] not in ("yes", "no", "unknown"):
                problems.append(f"line {line}: open_weights must be yes, no or unknown")
            if v["reasoning"] not in ("yes", "no"):
                problems.append(f"line {line}: reasoning must be yes or no")
            if "gemini" in v["id"].lower() and v["route"] not in (
                "kaggle-task",
                "kaggle-proxy",
                "google-api-paid",
            ):
                problems.append(
                    f"line {line}: Gemini runs only on Kaggle or Google's paid tier, never unpaid"
                )
            if v["role"] in ("judge-candidate", "target-and-judge", "simulated-user") and not (
                v["open_weights"] == "yes" and v["model_license"] in OPEN_LICENSES
            ):
                problems.append(
                    f"line {line}: a judge or a simulated user must be open-weight under "
                    "Apache-2.0 or MIT"
                )
            if not _CUTOFF.match(v["training_cutoff"]):
                problems.append(
                    f"line {line}: training_cutoff must be YYYY, YYYY-MM, YYYY-MM-DD or unknown"
                )
            elif v["training_cutoff"] != "unknown" and not v["cutoff_source"]:
                problems.append(f"line {line}: a training_cutoff needs its cutoff_source")
            models[v["id"]] = ModelEntry(
                id=v["id"],
                provider=v["provider"],
                route=v["route"],
                display_name=v["display_name"] or v["id"],
                maker=v["maker"],
                model_license=v["model_license"],
                open_weights=v["open_weights"],
                reasoning=v["reasoning"] == "yes",
                role=v["role"],
                training_cutoff=v["training_cutoff"],
                cutoff_source=v["cutoff_source"],
                notes=v["notes"],
            )
    if problems:
        raise ModelListError(f"{path} has problems:\n  " + "\n  ".join(problems))
    return models
