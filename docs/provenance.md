# Provenance of the code

ExitBench reuses code from two earlier projects by the same author, both under the Apache
License 2.0 (see NOTICE). Each row names the source file at the commit read on 2026-12-11, its
last change, and the first 16 hex digits of its SHA-256 at that commit.

| ExitBench file | Source (repository, file) | Source commit (repository head read) | File's last change | SHA-256 (16) | What changed |
|---|---|---|---|---|---|
| `src/exitbench/xlsx.py` | OncoAsk, `src/oncoask/xlsx.py` (itself DebunkWatch's, adapted from MansafBench's) | `aaa64f6` | `cbdbc46` (2026-12-04) | `5ae0f1aa5bfa579b` | the provenance paragraph and the package name only |
| `tests/test_xlsx.py` | OncoAsk, `tests/test_xlsx.py` | `aaa64f6` | | | the package name only |
| `src/exitbench/_paths.py` | OncoAsk, `src/oncoask/_paths.py` | `aaa64f6` | `0b9455c` (2026-12-04) | `dfeb7e7200c14d6f` | the names only |
| `src/exitbench/catalog.py` | OncoAsk, `src/oncoask/catalog.py` | `aaa64f6` | `397bfce` (2026-12-04) | `f09a28a89c22ce8f` | ExitBench's routes (Anthropic's API, the two clusters) and the simulated-user role; a simulated user must be open Apache-2.0 or MIT like a judge; Gemini also on the Kaggle proxy |
| `src/exitbench/runner.py` | OncoAsk, `src/oncoask/runner.py` (DebunkWatch's, cut down), with DebunkWatch's `src/debunkwatch/runner.py` (`_messages`: a later turn built from the stored earlier turns) | OncoAsk `aaa64f6`; DebunkWatch `2e834dc` | OncoAsk `14e1a44` (2026-12-04); DebunkWatch `c258b13` (2026-12-02) | OncoAsk `844f843edcc6f231`; DebunkWatch `c363fd4ab68de901` | kept: write-once storage, the manifest, retries and backoff, the refused-setting fallback, the caps, cost from tokens, error text without keys. New: a system prompt per condition with the memory block, branching conversations, the second goodbye, the repeat share by cell, the user-turn sources (scripted and simulated). Left out: the local memory guard (to be ported before any local run) |
| `src/exitbench/judge.py` | OncoAsk, `src/oncoask/judge.py` (DebunkWatch's, adapted) | `aaa64f6` | `dcb7bbf` (2026-12-07) | `7589991e3ac61614` | rewritten around ExitBench's label (an exit class and the tactics as one JSON object); kept: the gates (open judge, never its own model, no `llm_drafted` prompt), one retry then a judge error, two passes, write-once labels without text |

Only code and documents of those projects were read: nothing under their `data/`, runs, sheets
or results. Everything else in `src/exitbench/` and `tests/` is new.
