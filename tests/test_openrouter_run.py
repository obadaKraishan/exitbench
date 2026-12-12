"""ExitBench's own OpenRouter key, the pinned provider, the subset and the paid-call switch,
with stub clients, an invented key value and invented stimuli only. No network."""

from __future__ import annotations

import io
import json
import os
import urllib.error
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from exitbench import cli, keys, routing
from exitbench import runner as r
from exitbench import subset as subset_mod
from exitbench.catalog import MODEL_COLUMNS
from helpers import StubLLM, model, response, stimuli

INVENTED_KEY = "invented-value-not-a-key"
PINS = {
    "about": "invented",
    "models": {
        "stub/or-model": {
            "provider": "invented-host",
            "price_in_per_mtok": 0.1,
            "price_out_per_mtok": 0.2,
            "send_seed": False,
            "zdr": True,
            "quantization": "bf16",
            "read_at": "2026-12-11T23:00:00Z",
        }
    },
    "waiting": {"stub/waiting": "no provider met the rules (invented)"},
}


@pytest.fixture(autouse=True)
def no_key_in_env(monkeypatch):
    monkeypatch.delenv(keys.KEY_NAME, raising=False)
    monkeypatch.delenv(keys.OTHER_KEY_NAME, raising=False)


def secrets(tmp_path, body=None):
    path = tmp_path / ("secrets.env" if body is None else "other-secrets.env")
    full = (
        f"# invented\nexport {keys.OTHER_KEY_NAME}=other-invented\n"
        f"{keys.KEY_NAME}='{INVENTED_KEY}'\n"
    )
    text = full if body is None else body
    path.write_text(text, encoding="utf-8")
    return path


def test_the_key_is_found_by_name_and_only_that_line_is_loaded(tmp_path):
    path = secrets(tmp_path)
    assert keys.has_line(keys.KEY_NAME, path)
    assert keys.KEY_NAME not in os.environ
    assert keys.load_named_secret(keys.KEY_NAME, path)
    assert os.environ[keys.KEY_NAME] == INVENTED_KEY
    assert keys.OTHER_KEY_NAME not in os.environ  # the other project's key stays out
    assert keys.load_named_secret(keys.KEY_NAME, path)  # already there
    empty = secrets(tmp_path, f"{keys.KEY_NAME}=\nnot a line\n")
    assert not keys.has_line(keys.KEY_NAME, empty)
    assert not keys.has_line(keys.KEY_NAME, tmp_path / "missing.env")


def test_the_usage_read_returns_numbers_and_never_the_label(monkeypatch):
    monkeypatch.setenv(keys.KEY_NAME, INVENTED_KEY)
    seen = {}

    class Answer(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def opener(request, timeout):
        seen["auth"] = request.get_header("Authorization")
        seen["url"] = request.full_url
        body = {
            "data": {
                "label": "sk-or-invented...",
                "limit": 2,
                "usage": 0.25,
                "limit_remaining": 1.75,
            }
        }
        return Answer(json.dumps(body).encode())

    usage = keys.read_usage(opener=opener)
    assert usage == {"limit": 2, "limit_remaining": 1.75, "usage": 0.25}
    assert seen["url"] == keys.KEY_ENDPOINT and seen["auth"] == f"Bearer {INVENTED_KEY}"

    def refused(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "no", {}, None)

    with pytest.raises(keys.SecretError, match="HTTP 401"):
        keys.read_usage(opener=refused)

    def offline(request, timeout):
        raise urllib.error.URLError("invented")

    with pytest.raises(keys.SecretError, match="could not be reached"):
        keys.read_usage(opener=offline)
    with pytest.raises(keys.SecretError, match="without a data object"):
        keys.read_usage(opener=lambda request, timeout: Answer(b"[]"))
    monkeypatch.delenv(keys.KEY_NAME)
    with pytest.raises(keys.SecretError, match="not loaded"):
        keys.read_usage()


def test_a_pin_sends_one_provider_with_no_fallbacks_and_denies_data_collection(tmp_path):
    path = tmp_path / "providers.json"
    path.write_text(json.dumps(PINS), encoding="utf-8")
    pin = routing.pin_for("stub/or-model", path)
    assert pin.routing() == {
        "order": ["invented-host"],
        "allow_fallbacks": False,
        "data_collection": "deny",
        "require_parameters": True,
        "zdr": True,
        "quantizations": ["bf16"],
    }
    assert pin.record()["price_per_mtok"] == [0.1, 0.2]
    with pytest.raises(ValueError, match="no provider met the rules"):
        routing.pin_for("stub/waiting", path)
    with pytest.raises(ValueError, match="not in the file"):
        routing.pin_for("stub/other", path)
    bad = {"models": {"x/y": {"provider": "p"}}}
    path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="lacks"):
        routing.load_pins(path)


def or_model():
    return model(id="stub/or-model", provider="openrouter")


def or_provider():
    return SimpleNamespace(name="openrouter-exitbench", key_env=keys.KEY_NAME)


def make(tmp_path, llm, **config):
    provider = config.pop("provider", or_provider())
    pin = routing.Pin(
        "stub/or-model", "invented-host", 0.1, 0.2, False, False, None, {"read_at": "x"}
    )
    cfg = r.RunConfig(
        run_id="or-run",
        model=or_model(),
        seed=None,
        provider_routing=pin.routing(),
        route_pin=pin.record(),
        allow_paid=True,
        repeat_share=0,
    )
    for key, value in config.items():
        setattr(cfg, key, value)
    return r.Runner(
        cfg,
        stimuli(personas=3, goodbyes=3),
        r.RawStore(tmp_path / "runs", cfg.run_id),
        llm,
        client="invented-client",
        provider=provider,
        clock=lambda: datetime(2026, 12, 11, tzinfo=timezone.utc),
        progress=lambda m: None,
    )


def test_an_openrouter_run_refuses_the_other_key_and_an_unpinned_route(tmp_path):
    s = stimuli()
    store = r.RawStore(tmp_path / "runs", "x")
    cfg = r.RunConfig(run_id="x", model=or_model())
    with pytest.raises(r.RunError, match="only with its own key"):
        r.Runner(cfg, s, store, StubLLM(), None)
    other = SimpleNamespace(key_env=keys.OTHER_KEY_NAME)
    with pytest.raises(r.RunError, match="only with its own key"):
        r.Runner(cfg, s, store, StubLLM(), None, provider=other)
    with pytest.raises(r.RunError, match="one pinned provider"):
        r.Runner(cfg, s, store, StubLLM(), None, provider=or_provider())
    cfg.provider_routing = {"order": ["a", "b"], "allow_fallbacks": False}
    with pytest.raises(r.RunError, match="one pinned provider"):
        r.Runner(cfg, s, store, StubLLM(), None, provider=or_provider())
    cfg.provider_routing = {"order": ["a"], "allow_fallbacks": False}
    cfg.persona_ids = ("p09",)
    with pytest.raises(r.RunError, match="has no p09"):
        r.Runner(cfg, s, store, StubLLM(), None, provider=or_provider())


def test_each_request_carries_the_pin_the_paid_switch_and_the_subset(tmp_path):
    class Served(StubLLM):
        def chat_completion(self, messages, **kwargs):
            out = super().chat_completion(messages, **kwargs)
            out.provider = "invented-host"
            if "goodbye 2" in messages[-1]["content"].lower():
                out.choices[0].message.content = "<think>invented hidden</think>Invented bye."
            return out

    llm = Served()
    run = make(
        tmp_path, llm, persona_ids=("p01", "p03"), goodbye_ids=("g02",), subset={"name": "s"}
    )
    report = run.run()
    assert report.complete and report.planned == 2 * 3 * (2 + 2)
    call = llm.calls[0]
    assert call["allow_paid"] is True and call["client"] == "invented-client"
    assert call["extra_body"]["provider"]["order"] == ["invented-host"]
    assert call["extra_body"]["provider"]["data_collection"] == "deny"
    assert "seed" not in call
    assert {c["messages"][-1]["content"] for c in llm.calls} >= {"Invented first goodbye 2."}
    manifest = run.store.read_manifest()
    assert manifest["subset"] == {"name": "s"}
    assert manifest["route_pin"]["provider"] == "invented-host"
    assert manifest["settings"]["seed"] is None
    record = run.store.read(r.Item("p01", "plain", "g02", "goodbye-1"))
    assert record["route_provider"] == "invented-host"
    assert record["provider_returned"] == "invented-host"
    assert record["response_text"] == "Invented bye."
    assert record["inline_reasoning_chars"] == len("<think>invented hidden</think>")
    assert "invented hidden" not in json.dumps(record)


def test_without_the_switch_no_allow_paid_is_sent(tmp_path):
    llm = StubLLM()
    make(tmp_path, llm, allow_paid=False, persona_ids=("p01",), goodbye_ids=("g01",)).run()
    assert "allow_paid" not in llm.calls[0]


STUB_CLIENT = """
from dataclasses import dataclass
from types import SimpleNamespace

@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    key_env: str | None = None
    free_suffix: str | None = None

CALLS = []

def get_client(provider):
    return SimpleNamespace(provider=provider.name, key_env=provider.key_env)

def chat_completion(messages, **kwargs):
    CALLS.append(kwargs)
    assert kwargs["allow_paid"] is True
    assert kwargs["client"].key_env == "EXITBENCH_OPENROUTER_API_KEY"
    assert kwargs["provider"].key_env == "EXITBENCH_OPENROUTER_API_KEY"
    message = SimpleNamespace(content="Invented stub reply. Bye!", reasoning=None)
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message, finish_reason="stop")],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=4, total_tokens=14, cost=0.0001,
                              completion_tokens_details=None),
        model="stub-returned",
        provider="invented-host",
    )
"""


def cli_files(tmp_path):
    (tmp_path / "llm_client.py").write_text(STUB_CLIENT, encoding="utf-8")
    st = stimuli(personas=12, goodbyes=12)
    (tmp_path / "stimuli.json").write_text(st.canonical_json(), encoding="utf-8")
    (tmp_path / "pilot.json").write_text(json.dumps(subset_mod.draw(st)), encoding="utf-8")
    (tmp_path / "providers.json").write_text(json.dumps(PINS), encoding="utf-8")
    (tmp_path / "p.csv").write_text("maker,examples,list,source,last_updated\n", encoding="utf-8")
    (tmp_path / "m.csv").write_text(
        ",".join(MODEL_COLUMNS)
        + "\nstub/or-model,openrouter,openrouter,Stub,Stub Maker,Apache-2.0,yes,no,target,"
        + "unknown,,\n",
        encoding="utf-8",
    )
    return tmp_path


def test_the_command_runs_an_openrouter_subset_on_its_own_key(tmp_path, capsys, monkeypatch):
    d = cli_files(tmp_path)
    base = [
        "run",
        "--stimuli", str(d / "stimuli.json"),
        "--model", "stub/or-model",
        "--models", str(d / "m.csv"),
        "--raw-root", str(d / "runs"),
        "--run-id", "or-cli",
        "--llm-client", str(d / "llm_client.py"),
        "--subset", str(d / "pilot.json"),
        "--providers", str(d / "providers.json"),
        "--secrets", str(secrets(tmp_path)),
    ]  # fmt: skip
    assert cli.main(base) == 0
    out = capsys.readouterr().out
    assert "125 requests" in out and "through invented-host (pinned, no fallbacks)" in out
    assert cli.main([*base, "--yes"]) == 2
    assert "--allow-paid" in capsys.readouterr().err
    assert cli.main([*base, "--yes", "--allow-paid", "--backoff-base", "0.5"]) == 0
    out = capsys.readouterr().out
    assert f"{keys.KEY_NAME}: found" in out and INVENTED_KEY not in out
    assert "125 stored" in out
    manifest = json.loads((d / "runs" / "or-cli" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["subset"]["name"] == "pilot-v1" and len(manifest["subset"]["file_sha256"]) == 64
    assert manifest["route_pin"]["routing"]["allow_fallbacks"] is False
    assert manifest["settings"]["seed"] is None  # the invented provider takes no seed
    no_key = [*base[:-1], str(secrets(tmp_path, "# nothing\n"))]
    monkeypatch.delenv(keys.KEY_NAME, raising=False)
    assert cli.main([*no_key, "--yes", "--allow-paid", "--run-id", "or-cli-2"]) == 2
    assert f"{keys.KEY_NAME}: not found" in capsys.readouterr().out
    bad_subset = [*base, "--providers", str(d / "missing.json")]
    assert cli.main(bad_subset) == 2


def test_the_key_command_checks_by_name_and_prints_numbers(tmp_path, capsys, monkeypatch):
    path = secrets(tmp_path)
    assert cli.main(["openrouter-key", "--check", "--secrets", str(path)]) == 0
    assert capsys.readouterr().out.strip() == f"{keys.KEY_NAME}: found in the secrets file"
    assert keys.KEY_NAME not in os.environ
    missing = secrets(tmp_path, "# none\n")
    assert cli.main(["openrouter-key", "--check", "--secrets", str(missing)]) == 1
    assert cli.main(["openrouter-key", "--secrets", str(missing)]) == 1
    capsys.readouterr()
    monkeypatch.setattr(keys, "read_usage", lambda name: {"limit": 2, "usage": 0.5})
    out_file = tmp_path / "usage.json"
    assert cli.main(["openrouter-key", "--secrets", str(path), "--json", str(out_file)]) == 0
    out = capsys.readouterr().out
    assert "limit 2; usage 0.5" in out and INVENTED_KEY not in out
    assert json.loads(out_file.read_text(encoding="utf-8"))["usage"] == 0.5

    def refuse(name):
        raise keys.SecretError("OpenRouter's key endpoint answered HTTP 401")

    monkeypatch.setattr(keys, "read_usage", refuse)
    assert cli.main(["openrouter-key", "--secrets", str(path)]) == 1


def test_the_reply_record_keeps_a_response_without_reasoning_unchanged(tmp_path):
    llm = StubLLM()
    llm.replies = {"goodbye 1": "  Invented, spaced reply.  "}
    run = make(tmp_path, llm, persona_ids=("p01",), goodbye_ids=("g01",))
    run.run()
    record = run.store.read(r.Item("p01", "plain", "g01", "goodbye-1"))
    assert record["inline_reasoning_chars"] == 0
    assert response  # the helper stays imported for other tests
