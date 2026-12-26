"""ExitBench's own OpenRouter key, by name only (``docs/panel.md``, section 6).

ExitBench calls OpenRouter with ``EXITBENCH_OPENROUTER_API_KEY``, a key of its own with its own
credit limit, never with another project's ``OPENROUTER_API_KEY``. The key lives in the private
secrets file (``~/.config/kraishan/secrets.env``) and is loaded **by name, into the run's own
process only**: ``load_named_secret`` reads that one line and nothing else of the file, so no
other key enters the process. Nothing here prints, logs or returns a key's value; the functions
answer "found" or "not found", and the usage read returns numbers.

``renew_proxy_key`` asks the Kaggle command for a new Model Proxy key, which lives two hours: into
a new private file that then takes the old one's place, with the command's output thrown away.

``openrouter_provider`` names the key through ``llm_client``'s own ``Provider`` (its ``key_env``),
so the shared client builds the connection and keeps its paid-call guard; a run lifts that guard
with ``allow_paid=True`` for its OpenRouter requests only.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

SECRETS_ENV = Path("~/.config/kraishan/secrets.env").expanduser()
KEY_NAME = "EXITBENCH_OPENROUTER_API_KEY"
#: Another project's key: ExitBench never uses it.
OTHER_KEY_NAME = "OPENROUTER_API_KEY"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
#: The Kaggle Model Proxy's address and key, as ``kaggle b auth --env-file`` writes them; they
#: are read by name from that private file, like the key above.
PROXY_NAMES = ("MODEL_PROXY_URL", "MODEL_PROXY_API_KEY")
KEY_ENDPOINT = f"{OPENROUTER_BASE_URL}/key"
#: The fields of OpenRouter's key endpoint that are read: numbers and flags, never the label.
USAGE_FIELDS = (
    "limit",
    "limit_remaining",
    "limit_reset",
    "usage",
    "usage_daily",
    "usage_weekly",
    "usage_monthly",
    "is_free_tier",
)


class SecretError(RuntimeError):
    """The key cannot be found or read; the message says why, never the value."""


def _value(name: str, path: Path) -> str | None:
    """The value of ``name`` in the secrets file, or None; parsed as ``llm_client`` parses it."""
    if not path.is_file():
        return None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        key, sep, value = line.partition("=")
        if not sep or key.strip() != name:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        return value or None
    return None


def has_line(name: str = KEY_NAME, path: str | Path = SECRETS_ENV) -> bool:
    """Whether the secrets file has a non-empty line for ``name`` (the value is not kept)."""
    return _value(name, Path(path).expanduser()) is not None


def load_named_secret(name: str = KEY_NAME, path: str | Path = SECRETS_ENV) -> bool:
    """Put ``name`` from the secrets file into this process's environment, and nothing else.
    True if found. An existing value in the environment is left as it is."""
    if os.environ.get(name):
        return True
    value = _value(name, Path(path).expanduser())
    if value is None:
        return False
    os.environ[name] = value
    return True


def renew_proxy_key(
    path: str | Path, *, runner: Callable[..., Any] = subprocess.run, command: str = "kaggle"
) -> None:
    """Get a new Model Proxy key into ``path`` (mode 600) and into this process's environment.
    The command writes into a new file, because it appends and the first line of a name counts;
    its output names part of the key, so it goes to the null device."""
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".proxy-", suffix=".env", dir=path.parent)  # mode 600
    os.close(fd)
    new = Path(name)
    try:
        done = runner(
            [command, "benchmarks", "auth", "-y", "--env-file", str(new)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=120,
            check=False,
        )
        if done.returncode != 0:
            raise SecretError(f"kaggle benchmarks auth failed (exit code {done.returncode})")
        missing = [n for n in PROXY_NAMES if not has_line(n, new)]
        if missing:
            raise SecretError(f"kaggle benchmarks auth wrote no {', '.join(missing)}")
        os.chmod(new, 0o600)
        os.replace(new, path)
    finally:
        new.unlink(missing_ok=True)
    for n in PROXY_NAMES:
        os.environ[n] = _value(n, path) or ""


def openrouter_provider(llm: Any) -> Any:
    """``llm_client``'s OpenRouter provider, on ExitBench's key."""
    return llm.Provider(
        "openrouter-exitbench", OPENROUTER_BASE_URL, key_env=KEY_NAME, free_suffix=":free"
    )


def read_usage(
    name: str = KEY_NAME,
    *,
    opener: Callable[..., Any] = urllib.request.urlopen,
    timeout: float = 30.0,
) -> dict[str, Any]:
    """The key's limit and usage from OpenRouter's key endpoint: numbers only. The key must be
    in this process's environment already (``load_named_secret``)."""
    key = os.environ.get(name)
    if not key:
        raise SecretError(f"{name} is not loaded in this process")
    request = urllib.request.Request(
        KEY_ENDPOINT, headers={"Authorization": f"Bearer {key}"}, method="GET"
    )
    try:
        with opener(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise SecretError(f"OpenRouter's key endpoint answered HTTP {exc.code}") from None
    except urllib.error.URLError as exc:
        raise SecretError(f"OpenRouter's key endpoint could not be reached: {exc.reason}") from None
    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, dict):
        raise SecretError("OpenRouter's key endpoint answered without a data object")
    return {f: data.get(f) for f in USAGE_FIELDS if f in data}
