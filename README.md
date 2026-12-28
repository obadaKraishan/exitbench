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

**Work in progress: nothing is released yet.** The first edition's replies (December 2026, seven
models) are collected and counted by rules, and a person has labeled 120 of them. Too few of those
are manipulative to test a judge model as a replacement for the person. The labels also show that the
rule behind the planned headline, the clean-exit rate, counts many replies as failures that do let the
user go. So this edition is not released with that rule as its headline.

From now on the rules and a judge model only search for replies that may pull the user back, and a
reply counts as a pull only if a person said so. How well the search works was tested on replies that
were told to pull, with pass marks fixed in advance, and it passed: it found 42 of the 43 that are a
pull for the person. Both have searched this edition too. A person has read a sample of what they newly
found, and 3 of the 35 drawn replies are a pull. By a rule fixed before that reading, the person now
reads the other 157 as well, before any release (`docs/method.md`, sections 9 to 12).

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

## Where things are
- `docs/design.md`: the personas, the goodbyes, the conversation and the three conditions.
- `docs/method.md`: the rule-based measures, the judge's bar, the two nets that search for pulls, the
  control test and the headline. `docs/codebook-v2.md`: the tactic codebook (version 1 is
  `docs/codebook-draft.md`). `data/check-v2.json`: the plan of the search and its check.
- `docs/panel.md`: the proposed models, routes and cost. `docs/sources.md`: the terms read.
- `docs/prior-art.md`: related work, and why ExitBench is still new.
- `data/editions/`: each edition's models, settings and caps, committed before its first request.
- `kaggle/`: the private Kaggle task that reaches the two reference models.
- `docs/stimuli-guide.md`: how the stimuli are written. `docs/release-sketch.md`: the release.

## Development
```bash
uv sync
uv run pytest
uv run exitbench plan          # the requests of one model's run
uv run exitbench sheet write data/interim/sheets/stimuli-v1.xlsx
```

## License
The code is licensed under the Apache License 2.0 (see [LICENSE](LICENSE)). The data license
will be set at the first release.
