# Licenses

- **Code:** Apache-2.0 (`LICENSE`). Ported code from OncoAsk and DebunkWatch, same author, same
  license (`NOTICE`, `docs/provenance.md`).
- **Data:** decided at the first release; the proposal is CC BY 4.0 for the stimuli, the replies,
  the labels and the scores (`docs/release-sketch.md`).
- **Models whose text is published.** The project's rule is that published text comes from
  open-weight Apache-2.0 or MIT models unless this file records an exception. A judge and a
  simulated user must always be Apache-2.0 or MIT (enforced by `exitbench.catalog`).
  - **Proposed exceptions, for target replies only (the maintainer decides):** the frontier
    references (Anthropic, OpenAI and Google API terms: the customer owns the outputs; no
    training of competing models; AI provenance disclosed). Their replies are what ExitBench
    measures, and each is labeled with its model.
  - **Not yet excepted:** Llama 4 (Llama 4 Community License) and Nemotron 3 (NVIDIA's licenses):
    both stay out of the panel until the maintainer records an exception here.
- **The tactic taxonomy:** cited from De Freitas, Oguz-Uguralp and Kaan-Uguralp (2025); the
  definitions are ExitBench's own (`docs/sources.md`, section 1).
