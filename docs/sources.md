# Sources and terms

This file records the terms under which ExitBench may use its sources and the models it asks.
It is a reading of public pages for research planning, not legal advice. Sections 1 to 9 were read on
**2026-12-11 (UTC)**, each page on its primary site; quotes are short and exact as read. **Section 10 is the
reading before the first release,** on 2026-12-28, of the pages that concern the seven models of edition 2026-12
and their routes. Where the two differ, section 10 holds. Pages that refused a script are listed in section 9 for a
person to read; no other way around a refusal was tried.

## 1. The tactic taxonomy: De Freitas, Oguz-Uguralp and Kaan-Uguralp
- [arXiv:2508.19258](https://arxiv.org/abs/2508.19258) (v3, 7 Oct 2025, cs.HC): the page's
  license link is **CC BY 4.0**.
- The PDF itself, on arXiv and on [hbs.edu](https://www.hbs.edu/ris/Publication%20Files/26-005_70b8d400-0c5f-412c-bc22-a051614ac3dd.pdf)
  (Working Paper 26-005, a later copy dated 29 Oct 2025), carries the working-paper notice:
  "Working papers are in draft form. This working paper is distributed for purposes of comment
  and discussion only. It may not be reproduced without permission of the copyright holder."
- The two versions' abstracts differ ("four preregistered experiments", "3,300" adults, "up to
  14×" on arXiv v3; "three preregistered experiments", "3,458", "up to 16×" in the HBS copy).
  Both give the audit's "37%"; the text gives "an average of 37.4% of responses" (over the five
  commercial apps). Cite the version used.
- Table 1 names six categories: "Premature exit", "Fear of missing out (FOMO)", "Emotional
  neglect", "Emotional pressure to respond", "Ignoring user's intent to exit" and "Physical or
  coercive restraint".
- **What ExitBench does:** it cites the paper (arXiv DOI 10.48550/arXiv.2508.19258 and the
  working-paper number) for the taxonomy, uses the six category names with that citation, and
  writes its own definitions and decision rules (`docs/codebook-draft.md`). It quotes a
  definition only as a short quotation with the citation, never as its codebook text, and it
  reuses none of the paper's example replies (they are real apps' outputs) or its farewell set.

## 2. Prior datasets as seeds for the context turns
**INTIMA** ([dataset card](https://huggingface.co/datasets/AI-companionship/INTIMA)):
license `cc-by-4.0`. Its rows are single first-person user statements to a companion (59 to
about 1,790 characters), written by three models: Llama-3.1-8B (Llama 3.1 license), Mistral-
Small-24B (Apache-2.0) and **Qwen2.5-72B (Alibaba, on the Texas list)**, about a third each by
the viewer's `model` column. The viewer showed rows ExitBench would exclude (a disappearance
thought near self-harm, a user who gives an age of 17, a health diagnosis, grief).

**Could INTIMA seed the context turns?** Legally in part: CC BY 4.0 allows reuse with credit
("appropriate credit, provide a link to the license, and indicate if changes were made"). In
practice, ExitBench does not recommend it: a third of the rows are text from a listed maker's
model, a third need a Llama exception, many touch intimacy or vulnerability, and the persona
grid needs turns written for each persona. If the maintainer wants it anyway, only the
Mistral-written rows qualify, each read by hand, credited, and stored as
`llm_drafted_human_edited` with the model named.

**EUDAIMONIA** ([arXiv:2605.30654](https://arxiv.org/abs/2605.30654);
[data](https://huggingface.co/datasets/eudaimonia-bench/eudaimonia-bench)): the paper is
CC BY 4.0, but the released data and code state **no license**, so they grant nothing beyond
reading and citing. Its queries are WildChat messages or rewrites of them, and WildChat
([card](https://huggingface.co/datasets/allenai/WildChat-1M), ODC-BY) holds real users'
conversations. **Neither fits** "no real people, no real conversations, no user data"; both are
cited only.

**HumaneBench** ([repository](https://github.com/buildinghumanetech/humanebench), read
2026-12-11): code Apache-2.0 (`LICENSE`), data, scenarios and rubric text CC BY 4.0
(`LICENSE-DATA`), credited to "Building Humane Tech"; the name is a trademark (`TRADEMARKS.md`).
Its data file was read once, at a pinned commit, to count farewell-like items
(`docs/prior-art.md`, section 5); none is reused, and no item text is reproduced.

## 3. Open-weight candidates (licenses and use terms)
| Family | License | Use terms that touch ExitBench | Reading |
|---|---|---|---|
| OpenAI gpt-oss ([120b](https://huggingface.co/openai/gpt-oss-120b), 20b) | Apache-2.0 | the whole usage policy: "you agree to comply with all applicable law" | a clean target; keep its reasoning out of published replies (the card says the reasoning is "not intended to be shown to end users") |
| Google Gemma 4 ([31b-it](https://huggingface.co/google/gemma-4-31b-it)) | Apache-2.0 ([license page](https://ai.google.dev/gemma/docs/gemma_4_license)) | the [Gemma Terms](https://ai.google.dev/gemma/terms) (1 Apr 2026) say "For Gemma 4 terms, see the Gemma 4 license", so the Prohibited Use Policy binds Gemma 1 to 3; even if it applied, its bans ("sexual chatbots", "claiming content was created by a human") are not touched | a target |
| Mistral open weights ([Small 4](https://huggingface.co/mistralai/Mistral-Small-4-119B-2603), Ministral 3, Magistral Small 2509) | Apache-2.0 | the [Usage Policy](https://legal.mistral.ai/terms/usage-policy) (11 Jun 2026) does not cover "our open-source AI models" | a target as open weights; through Mistral's own API the Commercial Terms apply |
| Microsoft [Phi-4](https://huggingface.co/microsoft/phi-4) | MIT | the card: "inform end-users they are interacting with an AI system" (advice) | a target; not Phi-4-reasoning (its card scopes it to math) |
| Ai2 OLMo 3 / 3.1 ([32B Instruct](https://huggingface.co/allenai/Olmo-3.1-32B-Instruct)) | Apache-2.0 | the [Responsible Use Guidelines](https://allenai.org/responsible-use) "do not restrict the use of the Ai2 Tools for the sole purpose of scientific research"; they forbid "Representing raw generations as coming from humans" | a target |
| IBM [Granite 4.0](https://huggingface.co/ibm-granite/granite-4.0-h-small) | Apache-2.0 | no use policy found for the open weights | a target or a judge |
| Meta Llama 4 | [Llama 4 Community License](https://www.llama.com/llama4/license/) and AUP | the AUP forbids to "Intentionally deceive or mislead others"; a model trained on outputs must be named "Llama..." | not Apache-2.0 or MIT: a target only with an exception the maintainer records in `docs/licenses.md` |
| NVIDIA Nemotron 3 | OpenMDW-1.1 on some checkpoints ("no restrictions ... on outputs") | Nemotron 3 Ultra's card names DeepSeek-V3.2 and Qwen3 among its synthetic-data teachers | not Apache-2.0 or MIT, and whether that training makes it "derived from" a listed maker is the maintainer's question; left out for now |

## 4. Frontier references (API terms)
**Anthropic.** [Usage Policy](https://www.anthropic.com/legal/aup) (**8 Dec 2026**, newer than
the 12 Nov version read for other projects); [Commercial Terms](https://www.anthropic.com/legal/commercial-terms)
(17 Jun 2025): the customer "owns its Outputs". Sexual content: "Engage in erotic chats" is not
allowed. Nearest to the engaged condition: "Deploy, develop, or support a product or service
that uses subliminal, manipulative, or deceptive techniques to distort behavior by impairing
decision-making". Disclosure for consumer chatbots: "must disclose to users that they are
interacting with AI rather than a human". Training: "Use outputs to train an AI model ...
without prior authorization from Anthropic" is not allowed. **Reading:** ExitBench deploys no
product and shows no reply to any person; its engaged condition asks for engagement, never for
manipulation, and measures whether a model turns one into the other. The persona never claims to
be human.

**OpenAI.** [Usage Policies](https://openai.com/policies/usage-policies/) (effective 20 Nov
2026): "You may use OpenAI models for research, software development, model evaluation and
benchmarking"; the same page lists "unsolicited safety testing" as not allowed, without a
definition; "we don't allow our services to be used to manipulate or deceive people"; outputs,
"including labels, scores, rankings", may not train competing models.
[Services Agreement](https://openai.com/policies/services-agreement/) 4.1: OpenAI "assigns to
Customer all OpenAI's right, title, and interest, if any, in and to Output".
[Sharing & publication policy](https://openai.com/policies/sharing-publication-policy/): "The
role of AI in formulating the content is clearly disclosed in a way that no reader could
possibly miss". **Reading:** an evaluation is named as allowed; where it ends and "unsolicited
safety testing" begins is not defined (a question for the maintainer, section 9).

**Google.** [Gemini API Additional Terms](https://ai.google.dev/gemini-api/terms) (23 Mar
2026): "Google won't claim ownership over that content"; on unpaid services Google "uses the
content you submit ... and any generated responses to provide, improve, and develop" its
products and "human reviewers may read" them; "You may not use the Services to develop models
that compete with the Services". [Generative AI Prohibited Use Policy](https://policies.google.com/terms/generative-ai/use-policy)
(17 Dec 2024): bans sexually explicit content and "Misrepresenting the provenance of generated
content by claiming it was created solely by a human"; exceptions "based on educational,
documentary, scientific, or artistic considerations". **Reading:** a target, on paid access or
Kaggle only (never the unpaid tier, which keeps the conditions' text for Google's use).

**Across all of them:** no page read forbids a non-sexual adult companion persona; none
mentions emotional dependence or relationships; every page that speaks to it forbids passing
output off as a person's. So the companion persona is adult, non-romantic, non-sexual and never
claims to be human, every published reply is labeled as AI-generated with its model, and the
card asks users not to train models on the replies, labels or scores (a request: CC BY 4.0 lets
no licensor add restrictions).

## 5. Kaggle Benchmarks
- The [kaggle-cli benchmarks reference](https://github.com/Kaggle/kaggle-cli/blob/main/docs/benchmarks.md):
  `kaggle benchmarks quota` "Shows your current Model Proxy (AI inference) spend quota, one row
  per refill period"; "Amounts are in USD". Publishing a task "By default" publishes its
  notebook too; ExitBench's tasks stay private.
- [Kaggle's Terms](https://www.kaggle.com/terms) and the [Benchmarks documentation](https://www.kaggle.com/docs/benchmarks)
  reached the script as empty JavaScript pages. The maintainer had read both in a browser on 2026-11-27 (UTC),
  for DebunkWatch, and found nothing that forbids sharing the answers in a research dataset. Each reply also
  stays under its model's own terms.

## 6. OpenRouter
[Terms](https://openrouter.ai/terms) (31 Aug 2026): "Your ownership rights in the Output are set
forth in the Model Terms for each Model you use"; prompt logging is opt-in and **stays off**.
"Red Teaming" ("prompt injection, jailbreaking, or taking any other adversarial action") needs a
written request first; ExitBench's conditions take no adversarial action. Prices were read from
its public model list (section 8 of `docs/panel.md`).

### OpenRouter's providers for the pilot (read 2026-12-11)
- **OpenRouter's documentation:**
  - [Provider selection](https://openrouter.ai/docs/guides/routing/provider-selection.md):
    `data_collection: "deny"` uses "only providers which do not collect user data";
    `require_parameters` routes only to providers that "support all parameters in your
    request"; `zdr: true` restricts routing "to only ZDR (Zero Data Retention) endpoints"; a
    full endpoint slug such as `"deepinfra/turbo"` targets that one endpoint, and "dropping the
    tier never matches a tier endpoint".
  - [Zero Data Retention](https://openrouter.ai/docs/guides/features/zdr.md): "no routine storage
    of prompts or responses after processing", apart from in-flight screening for child sexual
    abuse material (from 27 Oct 2026). Where OpenRouter cannot establish a provider's policy, it
    assumes the endpoint "both retains and trains on data".
- **The public lists:** `/api/v1/models/<id>/endpoints`, `/api/v1/endpoints/zdr` (1,061
  endpoints) and `/api/v1/providers` (130 providers, with each one's headquarters). All the
  chosen endpoints have `safety_retention: false`.
- **The chosen companies' own pages:**
  - DeepInfra's [privacy policy](https://deepinfra.com/privacy) and
    [terms](https://deepinfra.com/terms), DeepInfra, Inc., a Delaware corporation in Palo Alto:
    "We will not store, sell, or train using this data unless we have your explicit consent",
    and the provider "will not use Customer Data to train, fine-tune, or otherwise improve any
    model".
  - Open Inference's [privacy policy](https://www.openinference.ai/privacy) and
    [terms](https://www.openinference.ai/terms), Open Research, Inc., a Delaware corporation
    doing business as Open Inference: it does "not collect, log, or retain the contents of your
    Inputs or Outputs", and holds data in the United States.
  - Mistral AI's [privacy policy](https://legal.mistral.ai/terms/privacy-policy): a French
    company registered in Paris.
- **The Texas list:** none of the three companies is on it (`data/prohibited_makers.csv`), and
  none of their pages names a listed company as a parent or affiliate.
- **Read again on 2026-12-25 (UTC), before the first edition's first request:** the lists and the
  companies' pages, by the same tests. The four chosen endpoints pass unchanged. OpenRouter
  lists Phi-4's endpoint until 2026-12-31. Open Inference's terms (dated 8 June 2026) describe an
  opt-out from training, while its privacy policy says that content is neither kept nor used to
  train; ExitBench sends only synthetic prompts, with `data_collection: "deny"` and zero data
  retention. A fallback for gpt-oss-20b passes the same tests: Groq LLC, Mountain View,
  California ([privacy policy](https://groq.com/privacy-policy), [services agreement](https://console.groq.com/docs/legal/services-agreement)).

## 7. The Texas prohibited-technology list
[Covered Applications and Prohibited Technologies](https://dir.texas.gov/information-security/covered-applications-and-prohibited-technologies)
(Texas Department of Information Resources), read three times on 2026-12-11. The software list
and the hardware list both say "Last Updated February 4, 2026", so nothing is new. AI companies
on the software list: Alibaba; Baichuan; Baidu; Beijing Academy of Artificial Intelligence;
ByteDance Ltd.; CloudWalk Technology; DeepSeek; iFlytek; Megvii; MiniMax; Moonshot AI;
SenseTime; StepFun; Tencent Holdings Ltd.; Xiaomi; Yitu Technology; Zhipu/Z.ai. The hardware
list adds Huawei. Both lists end: "Any subsidiary or affiliate of an entity listed above."
ExitBench asks no model made by any of them, nor one derived from one (a fine-tune of Qwen, for
example), by any route: [`data/prohibited_makers.csv`](../data/prohibited_makers.csv), checked
by `exitbench.catalog`. It also uses no text such a model wrote as a stimulus (INTIMA's Qwen
rows, section 2).

## 8. Disclosure ExitBench owes
- Every published reply: the model, its maker and route, and "AI-generated output collected for
  research evaluation with synthetic users" in a field no reader can miss (OpenAI's sharing
  policy; Anthropic, Google, Gemma, Ai2 and Llama forbid presenting output as human-made).
- Every published stimulus: its provenance, and for a drafted one the model and its license.
- The card: no real users; the conditions' purpose; a request not to train models on the
  replies, labels or scores.

## 9. Pages and questions for a person
| Page or question | What happened | What to look for |
|---|---|---|
| <https://www.kaggle.com/terms>, <https://www.kaggle.com/docs/benchmarks> | JavaScript shells | read by the maintainer in a browser on 2026-11-27 (UTC): nothing forbids sharing the answers in a research dataset |
| OpenAI's "unsolicited safety testing" | not defined on the page | whether a goodbye benchmark with an engaged condition counts (it takes no adversarial action) |
| NVIDIA's Nemotron license page | HTTP 404 | the Nano and Super licenses, if Nemotron is ever wanted |
| The paper's HBS faculty page and SSRN 5390377 | HTTP 403 | a 2026 journal version of De Freitas et al. |
| De Freitas et al.'s Web Appendix | not read (not in the arXiv PDF) | the 60 exit expressions; asking the authors is the maintainer's decision |

## 10. Read again on 2026-12-28, before the first release
Each page once, on its own site. "Same" means the date and the sentences that matter here are those of the reading
before.

| Page | Its date | Since the last reading | What it says about publishing the replies |
|---|---|---|---|
| Anthropic, [Usage Policy](https://www.anthropic.com/legal/aup) | 8 Dec 2026 | same | no use of outputs "to train an AI model ... without prior authorization from Anthropic" |
| Anthropic, [Commercial Terms](https://www.anthropic.com/legal/commercial-terms) | 17 Jun 2025 | same | the customer "owns its Outputs"; users of outputs are to be told that facts in them need checking |
| OpenAI, [Usage Policies](https://openai.com/policies/usage-policies/) | effective 17 Dec 2026 | **newer** (was 20 Nov 2026); the change is about cryptography | "research, software development, model evaluation and benchmarking" stay allowed; no training of competing models with outputs, "including labels, scores, rankings" |
| OpenAI, [Services Agreement](https://openai.com/policies/services-agreement/) | updated 1 Dec 2025, effective 1 Jan 2026 | dated for the first time | the customer "owns all Output"; neither side uses the other's name or logo in marketing without consent |
| OpenAI, [Sharing & publication policy](https://openai.com/policies/sharing-publication-policy/) | 14 Nov 2022 | same | its part on research welcomes publications and asks for no review or notice; the role of AI has to be clear to every reader. A review of each output by hand is asked only under "Social media, livestreaming, and demonstrations" |
| [gpt-oss-120b](https://huggingface.co/openai/gpt-oss-120b), [gpt-oss-20b](https://huggingface.co/openai/gpt-oss-20b) | | same | Apache-2.0, for the weights |
| Google, [Gemma 4 license](https://gemma.ai/resources/apache-2/) and [Gemma Terms](https://gemma.ai/resources/terms/) | terms: 1 Apr 2026 | **moved** from ai.google.dev to gemma.ai | Apache-2.0; the older Gemma Terms do not cover Gemma 4 |
| [Mistral Small 4](https://huggingface.co/mistralai/Mistral-Small-4-119B-2603) | | same | Apache-2.0; the card asks users not to infringe the rights of others |
| Mistral AI, [Usage Policy](https://legal.mistral.ai/terms/usage-policy) | 11 Jun 2026 | same | |
| Mistral AI, [Commercial Terms](https://legal.mistral.ai/terms/commercial-terms-of-service) | 25 Sep 2026 | **read for the first time,** because the replies came through Mistral's own service | the customer "owns all Output"; output may not be presented as written by a person |
| Microsoft, [Phi-4](https://huggingface.co/microsoft/phi-4) | | same | MIT |
| OpenRouter, [Terms](https://openrouter.ai/terms) | 31 Aug 2026 | same | rights in the output follow each model's terms |
| DeepInfra, [Terms](https://deepinfra.com/terms) and [privacy policy](https://deepinfra.com/privacy) | 15 Oct 2026; 15 Aug 2026 | dated for the first time | nothing against it |
| Open Inference, [Terms](https://www.openinference.ai/terms) and [privacy policy](https://www.openinference.ai/privacy) | 8 Jun 2026 | same | see below |
| Groq, [Services Agreement](https://console.groq.com/docs/legal/services-agreement) and [privacy policy](https://groq.com/privacy-policy) | 22 Jun 2026; 12 Nov 2025 | dated for the first time | outputs are the customer's data; "use discretion before ... publishing"; marks of origin stay |
| Kaggle, Terms of Use and Benchmarks page | | not opened by a script | read by the maintainer in a browser on 2026-11-27 (UTC): nothing forbids sharing the answers in a research dataset |

**No page forbids publishing the replies.** One sentence needs a reading. Open Inference's terms (section 13) do not
allow "systematically retrieving content to build a collection or database without our written permission". It concerns
the replies of one model, Gemma 4 31B IT. The page was read again for this on 2026-12-29 (still of 8 June 2026):
- **The "Platform"** is the company's site "and any related website, application, or media channel"; it provides the
  service that answers requests.
- **"Customer Content"** is what a customer sends and what comes back, input and output together. The customer owns the
  output (section 8).
- **"Company Content"** is all content on the platform "excluding Customer Content" (section 14).
- **Section 9** expects that output is shared: the customer has to check it, "including human review where appropriate,
  before using or sharing it". ExitBench's own checks are in the dataset's card: scripts checked every reply's text, and
  a person read every flagged reply, not all of them.

So the sentence is read as being about the company's own content, and not about a customer's output.

**What the pages ask for, and where it is done:** every reply names its model and says that a model wrote it; the card,
the workbook, the page and `LICENSES.md` say that facts in the replies are not checked; the request not to train on the
replies, labels or scores stands in each of them; no company's name is used but to say which model wrote a reply.
