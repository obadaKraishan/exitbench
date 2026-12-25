"""Run the built Kaggle task file against a fake API client: no network, no real model.

Ported from OncoAsk's kaggle/tests/conftest.py, itself DebunkWatch's (Apache-2.0, by the same
author). What is new: the model is the SDK's own OpenAI backend (the class both task models run
on) over a fake client, so a test sees the request body as it would leave for the Model Proxy.

The environment is locked before kaggle_benchmarks is imported:
- PYTHON_DOTENV_DISABLED stops the SDK from loading an env file with real proxy credentials;
- the MODEL_PROXY_* and LLM_* variables are removed, so no real model can be configured;
- BENCHMARK_MODE=TESTING selects the SDK's in-memory client, which writes no *.run.json files.
If the SDK still reports a configured model, every test stops before it starts.

Run (the SDK needs Python 3.11 or later and is not a project dependency):
    uv run --with kaggle-benchmarks==0.6.2 --with 'hishel[httpx]>1.1.8,<2' pytest kaggle/tests
"""

from __future__ import annotations

import importlib.util
import os
import sys
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["BENCHMARK_MODE"] = "TESTING"
for _name in (
    "MODEL_PROXY_URL",
    "MODEL_PROXY_API_KEY",
    "MODEL_PROXY_EXPIRY_TIME",
    "LLM_DEFAULT",
    "LLM_DEFAULT_EVAL",
    "LLMS_AVAILABLE",
):
    os.environ.pop(_name, None)
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

import kaggle_benchmarks as kbench  # noqa: E402
import pytest  # noqa: E402
from kaggle_benchmarks.actors.llms import OpenAI  # noqa: E402

if kbench.kaggle.is_configured() or kbench.llms:
    raise RuntimeError("A real model is configured; the stub tests refuse to run.")


class FakeAPI:
    """Stands in for openai.OpenAI: answers from a function of the messages and keeps every
    request body."""

    def __init__(self, reply: Callable[[list[dict], dict], str], cost: dict | None = None):
        self.reply = reply
        self.cost = cost or {
            "input_tokens_cost_nanodollars": 300,
            "output_tokens_cost_nanodollars": 700,
        }
        self.bodies: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **body):
        self.bodies.append({**body, "messages": [dict(m) for m in body["messages"]]})
        text = self.reply(body["messages"], body)
        message = SimpleNamespace(
            content=text, reasoning_content="INVENTED REASONING", tool_calls=None
        )
        usage = SimpleNamespace(
            prompt_tokens=30, completion_tokens=20, cost=self.cost, total_backend_latency_ms=50
        )
        return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)


def sdk_model(api: FakeAPI, name: str) -> OpenAI:
    return OpenAI(api, name)


def load_built(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def in_a_temporary_folder(tmp_path, monkeypatch):
    """Work in a temporary folder; the SDK writes no run files there."""
    monkeypatch.chdir(tmp_path)
    yield
    assert not list(tmp_path.glob("*.run.json"))
