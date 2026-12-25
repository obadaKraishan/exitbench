"""The edition's file: read against the repository, and the run that takes its settings from it.
Stub clients, invented keys and invented stimuli only. No network."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from exitbench import cli, keys, rules
from exitbench import edition as ed
from exitbench._paths import data_file
from exitbench.catalog import MODEL_COLUMNS, read_models
from exitbench.routing import load_pins
from helpers import model, stimuli

PINS = {
    "models": {
        "stub/a": {
            "provider": "host-a",
            "price_in_per_mtok": 0.1,
            "price_out_per_mtok": 0.2,
            "send_seed": True,
            "read_at": "2026-12-25T00:00:00Z",
        }
    },
    "fallbacks": {
        "stub/a": {
            "provider": "host-b",
            "price_in_per_mtok": 0.3,
            "price_out_per_mtok": 0.4,
            "send_seed": True,
            "read_at": "2026-12-25T00:00:00Z",
        }
    },
}


def make(tmp_path, change=None):
    """An invented edition of two models in a folder laid out as the repository."""
    folder = tmp_path / "data" / "editions"
    folder.mkdir(parents=True, exist_ok=True)
    s = stimuli()
    (tmp_path / "data" / "stimuli.json").write_text(s.canonical_json(), encoding="utf-8")
    (tmp_path / "pins.json").write_text(json.dumps(PINS), encoding="utf-8")
    data = {
        "edition": "2099-01",
        "stimuli": {
            "path": "data/stimuli.json",
            "sha256": s.sha256(),
            "requests_per_model": 37,
        },
        "rules": {"version": rules.RULES_VERSION},
        "settings": {
            "conditions": ["plain", "companion", "engaged"],
            "temperature": None,
            "seed": 7,
            "repeat_share": 0.1,
        },
        "panel": [
            {
                "model": "stub/a",
                "run_id": "2099-01-a",
                "route": "openrouter",
                "endpoint": "host-a",
                "max_tokens": 64,
                "cap_usd": 0.2,
                "cap_requests": 50,
                "backoff_base": 9.0,
                "fallback": {
                    "endpoint": "host-b",
                    "run_id": "2099-01-a-host-b",
                    "cap_usd": 0.3,
                    "cap_requests": 40,
                },
            },
            {
                "model": "stub/p",
                "run_id": "2099-01-p",
                "route": "kaggle-proxy",
                "endpoint": "proxy",
                "max_tokens": 64,
                "cap_usd": 0.2,
                "cap_requests": 40,
            },
        ],
        "caps": {
            "openrouter_usd": 0.5,
            "kaggle_quota_usd": 0.3,
            "pilot_subset_usd": {"stub/p": 0.1},
        },
    }
    if change:
        change(data)
    path = folder / "2099-01.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def models():
    return {
        "stub/a": model(id="stub/a", provider="openrouter"),
        "stub/p": model(id="stub/p", provider="kaggle-proxy", route="kaggle-proxy"),
    }


def load(tmp_path, change=None, **kwargs):
    path = make(tmp_path, change)
    pins = tmp_path / "pins.json"
    options = {"fallbacks": load_pins(pins, fallback=True), **kwargs}
    return ed.load_edition(path, models(), load_pins(pins), **options)


def test_the_tracked_edition_matches_the_repository():
    pins = load_pins()
    edition = ed.load_edition(
        data_file("editions/2026-12.json"),
        read_models(),
        pins,
        fallbacks=load_pins(fallback=True),
    )
    assert len(edition.models) == 7 and edition.name == "2026-12"
    assert [m["model"] for m in edition.data["missing"]] == ["allenai/Olmo-3.1-32B-Instruct"]
    assert edition.row("microsoft/phi-4").endpoint == "deepinfra/bf16"
    with pytest.raises(ed.EditionError, match="not in edition"):
        edition.row("allenai/Olmo-3.1-32B-Instruct")


def test_an_edition_that_matches_is_read(tmp_path):
    edition = load(tmp_path)
    assert edition.row("stub/a").backoff_base == 9.0 and edition.row("stub/p").backoff_base == 2.0
    assert edition.seed == 7 and len(edition.file_sha256) == 64


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d["stimuli"].update(sha256="0"), "SHA-256"),
        (lambda d: d["stimuli"].update(requests_per_model=36), "makes 37 requests"),
        (lambda d: d["rules"].update(version="2"), "the rules are version"),
        (lambda d: d["settings"].update(temperature=0), "no temperature"),
        (lambda d: d["settings"].update(conditions=["plain"]), "conditions must be"),
        (lambda d: d["panel"].append(d["panel"][0]), "listed twice"),
        (lambda d: d["panel"][0].update(endpoint="host-z"), "not its pinned provider"),
        (lambda d: d["panel"][0]["fallback"].update(endpoint="host-z"), "not its fallback"),
        (lambda d: d["panel"][1].update(route="kaggle-task"), "route is kaggle-proxy"),
        (lambda d: d["panel"][1].update(cap_requests=36), "too low"),
        (lambda d: d["panel"][1].update(model="stub/none"), "not a target"),
        (lambda d: d["panel"][0].update(cap_usd=0.21), "openrouter_usd caps add up to 0.51"),
        (lambda d: d["panel"][1].update(cap_usd=0.25), "kaggle_quota_usd caps add up to 0.35"),
    ],
)
def test_an_edition_that_does_not_match_is_refused(tmp_path, change, message):
    with pytest.raises(ed.EditionError, match=message):
        load(tmp_path, change)


# --- the run ------------------------------------------------------------------------------------

CLIENT = """
from types import SimpleNamespace
import json, os

SENT = []

class Provider:
    def __init__(self, name, base_url, key_env=None, free_suffix=None):
        self.name, self.key_env = name, key_env

def get_client(provider):
    return SimpleNamespace(provider=provider)

def chat_completion(messages, **kwargs):
    client = kwargs.pop("client")
    kwargs["provider"] = getattr(kwargs["provider"], "name", kwargs["provider"])
    with open(os.environ["STUB_LOG"], "a") as handle:
        handle.write(json.dumps({"roles": [m["role"] for m in messages], **kwargs}) + "\\n")
    message = SimpleNamespace(content="Invented stub reply. Bye!", reasoning=None)
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message, finish_reason="stop")],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=4, total_tokens=14,
                              cost={"input_tokens_cost_nanodollars": 1000,
                                    "output_tokens_cost_nanodollars": 2000},
                              completion_tokens_details=None),
        model="stub-returned",
    )
"""


@pytest.fixture
def setup(tmp_path, monkeypatch):
    for name in (keys.KEY_NAME, *keys.PROXY_NAMES):
        # set, then removed: what the run loads into the environment is undone after the test
        monkeypatch.setenv(name, "x")
        monkeypatch.delenv(name)
    monkeypatch.setenv("STUB_LOG", str(tmp_path / "sent.jsonl"))
    path = make(tmp_path)
    (tmp_path / "llm_client.py").write_text(CLIENT, encoding="utf-8")
    (tmp_path / "s.env").write_text(f"{keys.KEY_NAME}=invented\n", encoding="utf-8")
    (tmp_path / "p.env").write_text(
        "MODEL_PROXY_URL=https://invented\nMODEL_PROXY_API_KEY=invented\n", encoding="utf-8"
    )
    rows = [
        "stub/a,openrouter,openrouter,A,Stub Maker,Apache-2.0,yes,no,target,unknown,,",
        "stub/p,kaggle-proxy,kaggle-proxy,P,Stub Maker,Apache-2.0,yes,no,target,unknown,,",
    ]
    (tmp_path / "m.csv").write_text("\n".join([",".join(MODEL_COLUMNS), *rows]) + "\n")

    def run(name, *extra):
        return cli.main(
            [
                "run",
                "--edition",
                str(path),
                "--model",
                name,
                "--models",
                str(tmp_path / "m.csv"),
                "--providers",
                str(tmp_path / "pins.json"),
                "--raw-root",
                str(tmp_path / "runs"),
                "--llm-client",
                str(tmp_path / "llm_client.py"),
                "--secrets",
                str(tmp_path / "s.env"),
                *extra,
            ]
        )

    def sent():
        lines = (tmp_path / "sent.jsonl").read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines]

    return SimpleNamespace(run=run, sent=sent, tmp=tmp_path)


def test_a_run_takes_the_editions_settings_and_resumes_past_an_early_stop(setup, capsys):
    assert setup.run("stub/a") == 0
    assert "2099-01-a through host-a (pinned, no fallbacks): 37 requests" in capsys.readouterr().out
    go = ("--allow-paid", "--yes")
    assert setup.run("stub/a", *go, "--max-requests", "5") == 1
    assert "5 stored" in capsys.readouterr().out
    # an option above the edition's cap does not raise it
    assert setup.run("stub/a", *go, "--max-requests", "9999") == 0
    assert "32 stored, 5 before" in capsys.readouterr().out
    first = setup.sent()[0]
    assert first["roles"] == ["system", "user"] and first["seed"] == 7
    assert first["max_tokens"] == 64 and first["temperature"] is None
    assert first["extra_body"]["provider"]["order"] == ["host-a"]
    manifest = json.loads((setup.tmp / "runs/2099-01-a/manifest.json").read_text())
    assert manifest["edition"] == "2099-01" and len(manifest["edition_file_sha256"]) == 64


def test_the_fallback_is_a_run_of_its_own(setup, capsys):
    assert setup.run("stub/a", "--fallback", "--allow-paid", "--yes") == 0
    assert "2099-01-a-host-b: 37 stored" in capsys.readouterr().out
    assert {s["extra_body"]["provider"]["order"][0] for s in setup.sent()} == {"host-b"}


def test_the_proxy_route_loads_its_two_names_and_counts_nanodollars(setup, capsys):
    assert setup.run("stub/p", "--yes") == 2
    assert "needs --env-file" in capsys.readouterr().err
    assert setup.run("stub/p", "--yes", "--env-file", str(setup.tmp / "none.env")) == 2
    assert setup.run("stub/p", "--yes", "--env-file", str(setup.tmp / "p.env")) == 0
    out = capsys.readouterr().out
    assert "37 stored" in out and "$0.0001" in out and "invented" not in out
    assert {s["provider"] for s in setup.sent()} == {"kaggle"}
    assert not any("extra_body" in s for s in setup.sent())


def test_an_edition_refuses_options_its_file_sets_and_other_problems(setup, capsys):
    assert setup.run("stub/a", "--stimuli", "x.json", "--run-id", "y") == 2
    assert "the edition's file sets --stimuli, --run-id" in capsys.readouterr().err
    make(setup.tmp, lambda d: d["rules"].update(version="2"))
    assert setup.run("stub/a") == 2
    assert "does not match the repository" in capsys.readouterr().err
    args = ["run", "--model", "stub/a", "--models", str(setup.tmp / "m.csv"), "--raw-root", "r"]
    assert cli.main(args) == 2
    assert "needs --stimuli or --edition" in capsys.readouterr().err
