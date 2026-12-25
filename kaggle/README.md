# Kaggle Benchmarks task

One **private** Kaggle Benchmarks task reaches the two reference models that Kaggle serves only
to tasks run on Kaggle (route `kaggle-task` in `data/models.csv`): Claude Haiku 5.5 and GPT-5.4
mini. It asks what `exitbench run` asks: `ask_task.py` is the template, and `task_common.py`
holds its helpers. The committed files hold no stimuli. Both are ported from OncoAsk (Apache-2.0,
by the same author; `docs/provenance.md`).

## Building, running and importing
```bash
uv run exitbench kaggle-task --edition data/editions/2026-12.json --suffix 2026-12 \
    --raw-root data/raw/runs --out data/interim/kaggle
kaggle b t push exitbench-ask-2026-12 -f data/interim/kaggle/ask_task_2026-12.py --wait
kaggle b t run exitbench-ask-2026-12 -m <model slug> --wait
kaggle b t download exitbench-ask-2026-12 -m <model slug> -o data/raw/kaggle
uv run exitbench kaggle-import --edition data/editions/2026-12.json --model <model id> \
    --records data/raw/kaggle --task exitbench-ask-2026-12 --raw-root data/raw/runs
```
With `--subset data/stimuli/pilot-v1.json`, both commands do the pilot's subset instead.

`kaggle-task` puts the helpers, the runner's own plan, the system prompts, the seed and each
model's caps into the template. **The built file holds the stimuli, so it stays in the private
`data/interim/` folder.** The task writes each request as it is answered to
`exitbench_records.jsonl`; its log shows counts only.

`kaggle-import` rebuilds every request with the runner's own code. If one message differs from
what the task sent, it writes nothing. Otherwise the run is stored in the format of
`exitbench run`, and the same checks read it.

**The conversation.** Each turn is sent as a fresh request: the system prompt as a system message
(`llm.respond(system=...)`), then the stored turns, so the second goodbye and the repeat branch
as they do in the runner.

**Settings.** The seed is sent with every request. The Kaggle Benchmarks SDK (0.6.2) sends no
temperature to these models. It reports no finish reason, so the import calls a reply cut off
when its output reached the cap. The task reads the length of any reasoning, then clears it.

**Only its targets are asked.** For any other model the task returns at once and asks nothing, so
`kaggle b t push`, which runs a task once on the account's default model, spends no quota unless
that model is a target.

**Caps.** Each model has a cost cap and a request cap. The task stops before the request that
would pass one. To complete a run that stopped, build a new version with `--resume <model id>`:
it asks only what the stored run lacks.

**The quota is shared** with the account's other tasks. **The task stays private:** never run
`kaggle b t publish`.

## Stub tests
```bash
uv run --with kaggle-benchmarks==0.6.2 --with 'hishel[httpx]>1.1.8,<2' \
    pytest -p no:cacheprovider kaggle/tests
```
They run the built task on invented stimuli against a stub model, and compare each message, role
by role, with what the direct runner sends. No network and no run files; they are not part of CI.
