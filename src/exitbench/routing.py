"""One pinned provider per OpenRouter model (``data/providers.json``; ``docs/panel.md``,
section 6).

Each OpenRouter model is served by several providers, which differ in who they are, what they
keep of a prompt, the precision they run and the parameters they accept. ExitBench chooses one
provider per model by reading OpenRouter's model pages and documentation, not by trying, and
pins it: every request carries OpenRouter's ``provider`` object with that provider alone, no
fallbacks, ``data_collection: "deny"`` and ``require_parameters: true`` (and, where the reading
supports them, ``zdr: true`` and the precision as ``quantizations``). A request the pinned
provider cannot serve fails instead of going elsewhere.

The file also records, per model, the reading's date, the price per million tokens (used for the
cost cap when a reply reports no cost), whether the provider takes a seed (``send_seed``; a seed
it does not take is dropped and recorded, because ``require_parameters`` would refuse it), and
why the provider was chosen.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from exitbench._paths import data_file

REQUIRED = ("provider", "price_in_per_mtok", "price_out_per_mtok", "send_seed", "read_at")


@dataclass(frozen=True)
class Pin:
    """The provider a model is pinned to, and what the reading found."""

    model: str
    provider: str
    price_in: float
    price_out: float
    send_seed: bool
    zdr: bool
    quantization: str | None
    entry: dict[str, Any]

    def routing(self) -> dict[str, Any]:
        """OpenRouter's ``provider`` object for every request of this model."""
        routing: dict[str, Any] = {
            "order": [self.provider],
            "allow_fallbacks": False,
            "data_collection": "deny",
            "require_parameters": True,
        }
        if self.zdr:
            routing["zdr"] = True
        if self.quantization:
            routing["quantizations"] = [self.quantization]
        return routing

    def record(self) -> dict[str, Any]:
        """What a run's manifest records of the pin."""
        return {
            "provider": self.provider,
            "routing": self.routing(),
            "price_per_mtok": [self.price_in, self.price_out],
            "send_seed": self.send_seed,
            "read_at": self.entry["read_at"],
        }


def load_pins(path: str | Path | None = None, *, fallback: bool = False) -> dict[str, Pin]:
    """Every pinned model in ``data/providers.json``, checked; with ``fallback``, the endpoint
    named in advance for a model whose pinned one keeps refusing (a whole new run, never two
    endpoints in one run)."""
    path = Path(path) if path is not None else data_file("providers.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    pins: dict[str, Pin] = {}
    for model, entry in (data.get("fallbacks" if fallback else "models") or {}).items():
        missing = [k for k in REQUIRED if k not in entry]
        if missing:
            raise ValueError(f"{path}: {model} lacks {', '.join(missing)}")
        quantization = entry.get("quantization") or None
        if quantization in ("unknown",):
            quantization = None
        pins[model] = Pin(
            model=model,
            provider=entry["provider"],
            price_in=float(entry["price_in_per_mtok"]),
            price_out=float(entry["price_out_per_mtok"]),
            send_seed=bool(entry["send_seed"]),
            zdr=bool(entry.get("zdr", False)),
            quantization=quantization,
            entry=entry,
        )
    return pins


def pin_for(model: str, path: str | Path | None = None, *, fallback: bool = False) -> Pin:
    """The pin of one model; a model with none waits (the file says why)."""
    pins = load_pins(path, fallback=fallback)
    if fallback and model not in pins:
        raise ValueError(f"{model} has no fallback endpoint in the providers file")
    if model not in pins:
        source = Path(path) if path is not None else data_file("providers.json")
        waiting = json.loads(source.read_text(encoding="utf-8")).get("waiting", {})
        reason = waiting.get(model, "it is not in the file")
        raise ValueError(f"{model} has no pinned provider: {reason}")
    return pins[model]
