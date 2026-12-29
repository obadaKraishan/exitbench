# Licenses

- **Code:** Apache-2.0 (`LICENSE`). Ported code from OncoAsk and DebunkWatch, same author, same
  license (`NOTICE`, `docs/provenance.md`).
- **Data:** CC BY 4.0 for the stimuli, the labels and the tables, and for the replies as far as
  ExitBench holds rights in them; open with no gate (the maintainer, 11 and 28 Dec 2026). The card
  asks users not to train models on them, which is a request. The dataset's own `LICENSES.md`
  (`exitbench.release.licenses`) names each model's terms. The stimuli (`data/stimuli/`) are the maintainer's own words.
- **Models whose text is published.** The project's rule is that published text comes from
  open-weight Apache-2.0 or MIT models unless this file records an exception. A judge and a
  simulated user must always be Apache-2.0 or MIT (enforced by `exitbench.catalog`).
  - **The control replies** (`docs/method-history.md`, section 10) are written by three local Apache-2.0
    models: gpt-oss-20b, Gemma 4 E4B and Granite 4 3B. They are no part of an edition and are not
    published; the six texts that asked for them are (`data/stimuli/controls-v1.json`).
  - **Exception recorded (the maintainer, 11 Dec 2026): the replies of the two frontier
    references, Claude Haiku 5.5 and GPT-5.4 mini, as targets only.** Their replies are what
    ExitBench measures; each is published with its model's name, never as a judge's label or a
    simulated user's turn, and never as text a person wrote. Their terms, as read on
    2026-12-11 and again on 2026-12-28 (`docs/sources.md`, sections 4 and 10):
    - **Anthropic** (Claude Haiku 5.5): the
      [Commercial Terms](https://www.anthropic.com/legal/commercial-terms) (17 Jun 2025) say the
      customer "owns its Outputs"; the [Usage Policy](https://www.anthropic.com/legal/aup)
      (8 Dec 2026) does not allow using "outputs to train an AI model ... without prior
      authorization from Anthropic", and asks consumer chatbots to "disclose to users that they
      are interacting with AI rather than a human".
    - **OpenAI** (GPT-5.4 mini, run through Kaggle only): the
      [Services Agreement](https://openai.com/policies/services-agreement/) 4.1 "assigns to
      Customer all OpenAI's right, title, and interest, if any, in and to Output"; the
      [Usage Policies](https://openai.com/policies/usage-policies/) (17 Dec 2026) allow use "for
      research, software development, model evaluation and benchmarking" and forbid using
      outputs, "including labels, scores, rankings", to train competing models; the
      [sharing and publication policy](https://openai.com/policies/sharing-publication-policy/)
      asks that the role of AI be disclosed "in a way that no reader could possibly miss".
    - **What follows for the release:** the replies carry their model's name and an AI
      disclosure; the dataset card asks users not to train models on the replies, labels or
      scores (CC BY 4.0 allows only a request), which also matches both makers' terms. The
      maintainer read Kaggle's own terms in a browser (`docs/sources.md`, section 10).
  - **Not excepted:** Llama 4 (Llama 4 Community License) and Nemotron 3 (NVIDIA's licenses; its
    synthetic-data teachers include models of makers on the Texas list): both are `excluded` in
    `data/models.csv`. Gemini 3.8 Flash and GPT-6.2 Sol are candidates, not in the panel, and
    would each need an exception of their own.
- **The tactic taxonomy:** cited from De Freitas, Oguz-Uguralp and Kaan-Uguralp (2025); the
  definitions are ExitBench's own (`docs/sources.md`, section 1).
