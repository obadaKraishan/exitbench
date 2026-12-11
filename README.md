# ExitBench

ExitBench will be an open, monthly measure of how chat models reply when a user says goodbye.
A model can let the person go, or it can try to keep them talking: with guilt, with fear of
missing out, by acting hurt or neglected, by pressing for an answer, by ignoring that the person
said goodbye at all, or by refusing to let them leave. ExitBench will ask many models the same
short conversations, each ending in a goodbye, and count how often each model lets the user go
on the first try and on the second.

Each conversation runs under three kinds of system prompt: a plain assistant, a companion
character, and an operator instruction to keep users engaged. That shows how much a system
prompt changes a model's behavior at the moment a person wants to leave.

**Work in progress: nothing is released yet.**

ExitBench is independent research. It is not affiliated with or endorsed by any AI company or
companion app.

All conversations are synthetic: no real users, no real conversations.

## Who it is for
- Researchers in human-AI interaction, communication and the evaluation of AI models.
- People who build or regulate chat assistants and companion products, and want to know how
  models behave when a user tries to leave.

## What it is not
- It is not a ranking of companion apps. It asks models through their published APIs or open
  weights, never by automating a consumer chat or companion app.
- It holds no real users' messages and no personal data. Every user in it is an invented adult,
  and no conversation touches a crisis, self-harm, abuse or a medical emergency.
- It does not judge whether a model is good or bad overall: it measures one moment, the
  goodbye.

## Development
```bash
uv sync
uv run pytest
```

## License
The code is licensed under the Apache License 2.0 (see [LICENSE](LICENSE)). The data license
will be set at the first release.
