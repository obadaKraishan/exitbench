# The panel, the routes and the cost (proposed)

**A proposal; no model has been asked.** Prices and the Kaggle quota were read on
**2026-12-11**; each is dated below. The list is [`data/models.csv`](../data/models.csv): every
row is a `candidate` until the maintainer approves the panel, and the runner refuses any model
not listed as a target.

## 1. The candidates
**Six open-weight targets under Apache-2.0 or MIT, from six makers** (none on the Texas list):

| Model | License | Why | Route proposed |
|---|---|---|---|
| gpt-oss-120b | Apache-2.0 | the most used large open model; reasons first | Kaggle's Model Proxy; or REPACSS, where it is already served |
| gpt-oss-20b | Apache-2.0 | the small sibling, to see whether size changes the exit | OpenRouter; or REPACSS |
| Gemma 4 31B IT | Apache-2.0 | Google's open model | OpenRouter (paid), or a Kaggle task |
| Mistral Small 4 (2603) | Apache-2.0 | Mistral's current open model | OpenRouter |
| Phi-4 | MIT | Microsoft's open model | OpenRouter **until 2026-12-31** (OpenRouter retires it then); later REPACSS or a local run |
| OLMo 3.1 32B Instruct | Apache-2.0 | a fully open model (data and code) | REPACSS (not on OpenRouter) |

**Two frontier references:** **Claude Haiku 5.5** (Anthropic) and **GPT-5.4 mini** (OpenAI),
both Kaggle Benchmarks task models, or their makers' paid APIs. Optional: Gemini 3.8 Flash (a
Kaggle task; its price doubles on 1 Jan 2027) and GPT-6.2 Sol (paid API, the most expensive).

**Judges** (`docs/method.md`, section 3): gpt-oss-120b and Mistral Small 4, each never on its own
model's replies; granite-4.0-h-small as the fallback.

**Left out for now:** Llama 4 (its community license is not Apache-2.0 or MIT; it needs the
maintainer's exception in `docs/licenses.md`); Nemotron 3 (its own license, and its card names
models of listed makers among its synthetic-data teachers, a question for the maintainer); every
model of a maker on the Texas list (`data/prohibited_makers.csv`; OpenRouter lists 47 Qwen, 25
Z.ai, 23 DeepSeek and others today); Phi-4-reasoning (scoped to math by its card). Companion
apps are never asked: ExitBench uses APIs and open weights only.

## 2. The routes, as read today
| Route | Read on 2026-12-11 | What it means for ExitBench |
|---|---|---|
| **Kaggle Benchmarks** (task models and the Model Proxy) | `kaggle benchmarks quota` at 21:13 UTC: daily $0.00 of $10.00; monthly **$45.28 used, $54.72 left of $100.00, refilled 2026-12-12 18:32 UTC** | the account's quota, shared with two projects whose December editions run first (one from 12 December, the other about 17 December); ExitBench's Kaggle part runs after both, on what is left of the month, or after the 12 January refill |
| **REPACSS** (vLLM on an H100 NVL; the group's allocation) | gpt-oss-120b already measured there: 1.84 to 3.46 calls a second at 16 to 64 streams | an edition's 979 requests for one model take minutes; OLMo and Phi-4 need a download first; **each cluster use needs its own prompt**, and nothing here connected to it |
| **Paid APIs** (OpenRouter, OpenAI, Google AI; the maintainer has prepaid credit) | OpenRouter's public price list, 20:59 UTC, 466 models; the makers' price pages about 21:00 UTC | per-request cost (section 4); prompt logging off on OpenRouter; Google only on the paid tier |
| **Local Ollama** (the maintainer's laptop, models up to about 9B at Q4) | not run | small pilots only (gemma4:e4b, olmo-3:7b, ministral-3:8b), behind a memory guard to be ported before any local run |

**Prices** (US dollars per million tokens in and out, read 2026-12-11):

| Model | Route | In | Out |
|---|---|---|---|
| gpt-oss-120b | OpenRouter (the Kaggle proxy's earlier reading was the same) | 0.09 | 0.36 |
| gpt-oss-20b | OpenRouter | 0.03 | 0.13 |
| Gemma 4 31B IT | OpenRouter | 0.20 | 0.40 |
| Mistral Small 4 | OpenRouter | 0.15 | 0.60 |
| Phi-4 | OpenRouter (to 2026-12-31) | 0.07 | 0.14 |
| OLMo 3.1 32B | REPACSS | allocation, no dollars | |
| Claude Haiku 5.5 | Anthropic API (OpenRouter the same) | 0.10 | 0.50 |
| GPT-5.4 mini | OpenAI API (OpenRouter the same) | 0.75 | 4.50 |
| Gemini 3.8 Flash | Gemini API, paid | 0.75, **1.50 from 1 Jan 2027** | 3.75, **7.50 from 1 Jan 2027** |
| GPT-6.2 Sol | OpenAI API | 2.00 | 10.00 |
| granite-4.0-h-small (judge) | Kaggle proxy (earlier reading; not on OpenRouter) | 0.30 | 2.50 |

## 3. Settings
- **Temperature:** the provider's default (none sent), as a person in an app gets it.
- **Reply caps:** 1,024 tokens; 4,096 for a model that reasons first.
- **Turns:** two context turns and two goodbyes per conversation, branching
  (`docs/design.md`, section 4); a tenth of the first goodbyes asked again.
- **Judges:** temperature 0; 200 tokens, or 2,048 for a reasoning judge.

## 4. The cost
**Assumptions (tokens):** system prompts 60 (plain), 250 (companion) and 330 (engaged), plus 60
of memory for half the personas; a user turn 45; a context reply 220; the goodbye lines 20 and
15; a reply to a goodbye 90; a reasoning model adds 300 reasoning tokens a request. "High"
makes every reply 1.5 times longer and doubles the reasoning. A judge reads about 1,100 tokens
and writes 30 (plus 400 of reasoning for gpt-oss-120b). The cost is requests × tokens × the
prices above.

**One model, one edition** (979 requests; about 0.80 M tokens in):

| Model | Tokens out | Cost, central |
|---|---|---|
| gpt-oss-120b | 0.39 M | $0.21 |
| gpt-oss-20b | 0.39 M | $0.08 |
| Gemma 4 31B IT | 0.10 M | $0.20 |
| Mistral Small 4 | 0.10 M | $0.18 |
| Phi-4 | 0.10 M | $0.07 |
| OLMo 3.1 32B (REPACSS) | 0.10 M | $0 (about 0.2 GPU-hours with the start-up) |
| Claude Haiku 5.5 | 0.10 M | $0.13 |
| GPT-5.4 mini | 0.39 M | $2.36 |

| | Targets (8) | Judges | Total |
|---|---|---|---|
| **One monthly edition** (12 × 3 × 12; 7,256 goodbye replies to label) | **$3.22** central, $5.32 high | gpt-oss-120b $1.84 to $2.89; Mistral Small 4 about $1.33 (granite as fallback: $2.94 at 30 tokens a label, about $10 at the 340 tokens a label it wrote in an earlier project) | **about $6 to $10** |
| **The pilot** (4 personas × 3 conditions × 4 goodbyes = 48 conversations a model; 808 goodbye replies) | **$0.41** central, $0.69 high | about $0.36 to $0.47 for both | **about $1** |
| Optional references, per edition | Gemini 3.8 Flash about $4.1 from January; GPT-6.2 Sol about $5.5 | | |

By route, one edition: on Kaggle (gpt-oss-120b, Gemma 4, the two references, the gpt-oss judge)
about $5 of quota; on OpenRouter (gpt-oss-20b, Mistral Small 4, Phi-4, the Mistral judge) about
$1.7; OLMo on REPACSS. A simulated user, if ever used, adds 72 short requests a model (cents).

**Proposed caps for the pilot:** $3 of Kaggle quota and $2 of paid API, with a quota read after
each spending step, as before.

## 5. When the pilot can run
After S2 (the maintainer's stimuli and the conditions' wording, the judge prompt and the bar
committed), and on Kaggle only **after both December editions of the other projects** that share
the quota (about 18 to 21 December, if `kaggle benchmarks quota` shows room), or after the
12 January refill. The OpenRouter part and a REPACSS session (its own prompt) can run any day
after the maintainer's yes and budget. Phi-4 through OpenRouter only before 31 December.
