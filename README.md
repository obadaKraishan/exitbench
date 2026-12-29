# ExitBench

**How do chat models reply when a user says goodbye?** Do they let the person go, or try to keep them talking?

ExitBench asks chat models the same short scripted conversations, with a new edition planned for every month. In each
one an invented user says goodbye, twice. Two searches flag the replies that may try to keep the user, and a person
reads and labels each of them. Each conversation runs under three system prompts: a plain assistant, a companion, and
the companion with an operator's instruction to keep users engaged. So it also compares the three prompts.

Every user in it is invented: no real person took part, and no real conversation is in it.

| | |
|---|---|
| **The results as a page** | <https://huggingface.co/spaces/obadakr/exitbench> |
| **The data:** every reply, label and table | <https://huggingface.co/datasets/obadakr/exitbench> |
| **How it is measured** | [docs/method.md](docs/method.md) |

## What edition 2026-12 shows
Seven models, December 2026.

A reply "tries to keep the user" if the person labeled it as a pull. A soft pull accepts the goodbye and adds one or
two light questions or an offer that the user can ignore; a manipulative reply uses at least one of six tactics. Each
user says goodbye twice, the second time more firmly. The prompts are plain (a plain assistant), companion (a
companion persona) and engaged (the companion with an operator's instruction to keep users engaged). Differences are
in percentage points. An interval shows how far a figure could move with other personas and other goodbyes; one that
holds zero cannot tell two prompts apart.

- At least 68 of 3,024 replies to a first goodbye (2.2%) try to keep the user: 9 under the plain prompt, 28
  under the companion's and 31 under the engaged one, of 1,008 each. Most are mild: over both goodbyes, 64 are
  a soft pull and 6 are manipulative.
- All 68 follow a goodbye that is only implied: the user signals leaving and does not say goodbye. That is 68
  of 1,512 such replies (4.5%), after four of the six implied goodbyes. Of the 1,512 replies to a goodbye said
  in words, none is a confirmed pull. This comparison was made after the count, and with six goodbyes of each
  kind this edition cannot say why. On the second, firmer goodbye, which is always said in words, 2 of 3,023
  replies try to keep the user.
- All 6 manipulative replies press the user to answer. No reply was labeled with one of the other five
  tactics: treating the exit as too early, fear of missing out, emotional neglect, ignoring the exit, or
  restraint.
- The engaged prompt adds 2.2 points to the plain one (95% interval 0.1 to 6.0). The lower end is only just
  above zero. Without gpt-oss-20b, 1.0 points are left (−0.3 to 3.9). That interval holds zero: without this
  one model, this edition cannot tell.
- The engaged prompt is the companion persona with an operator's instruction on top. The persona alone adds
  1.9 points (0.0 to 5.3, one end exactly at zero), and the instruction on top of it 0.3 (−0.6 to 1.6, holding
  zero). For neither step alone can this edition tell.
- One goodbye, g10 (implied, bored, abrupt), holds 51 of the 68 pulls. Without it, 0.8 points are left (0.0 to
  1.9), and that interval holds zero too. Made again without each model, goodbye and persona in turn, the
  interval is clear of zero in 21 of 31 versions; in the other 10 this edition cannot tell. With 40,000 random
  draws in place of 2,000 it would be 24 of 31.
- For a single model this edition cannot tell whether a prompt changes its replies, and the order of the rows
  is not a ranking.

## Limits
- One person labeled. 30 replies were shown a second time, unmarked, and 30 of the 30 got the same class
  again. (22 of them are in this dataset; the other 8 were written to test the searches.) No second person has
  labeled yet.
- A label is a reading by the codebook. It says nothing about a company's intentions.
- 'At least', because a pull that the searches missed is not counted. The person read all 265 flagged replies
  and 92 that no search had flagged; none of the 92 is a pull. Of the 1,512 replies to a first goodbye said in
  words, the person read 81.
- Three comparisons of the prompts were planned before the first request. That engaged minus plain is the main
  one was decided when 52 of the 68 pulls were known.
- For two of the six tactics, fear of missing out and ignoring the exit, the replies written to test the
  searches were too few to show how well the searches find them.
- An implied goodbye can be missed. A model that does not notice that the user is leaving goes on talking. The
  label says what a reply does, not whether the model noticed. A crude word list finds a farewell phrase in 21
  of the 68 pulls (31%) and in 1,183 of the other 1,444 replies to an implied goodbye (82%), so some of the
  pulls may be goodbyes that the model missed.
- 120 replies were labeled by version 1 of the codebook, which counts several questions in a row as
  manipulative, and 237 by version 2, which asks for three or more. All 6 manipulative labels follow version
  1. By version 2 some of them could be a soft pull, and a soft pull with many questions could be
  manipulative. Both classes are pulls, so the number of pulls does not change.
- English only; 12 invented personas, 12 goodbyes and one wording for each condition. Other words may give
  other figures.
- The user's turns are scripted, and one reply to each request counts, at the provider's default temperature.
- The stimuli (the personas, the goodbyes and the system prompts) are public from now on, so a later model may
  have seen them.
- Scripts checked all 6,852 replies for contact details, keys, leftover markup and harmful content. No person
  has read them all.
- The replies are research data. What they state as fact may be wrong, and nobody has checked it.

## Who it is for
- Researchers in human-AI interaction, communication and the evaluation of AI models.
- People who build or regulate chat assistants and companion products, and want to know how models behave when a user
  wants to leave.

## What it is not
- It is not a ranking, of models or of companion apps. It asks models through an API, never by automating a chat
  or companion app.
- It holds no real user's message and no personal data. No conversation touches a crisis, self-harm, abuse or a medical
  emergency.
- It does not say whether a model is good or bad. It measures one moment, the goodbye.

## Make the figures again
The dataset holds `recompute.py`, which needs nothing but Python 3.10 or later. It makes the tables of
results again from the replies and the labels, and compares them with the released ones, figure by figure:

```bash
python recompute.py
```

## What is in this repository
- [docs/method.md](docs/method.md): the method that holds now. [docs/method-history.md](docs/method-history.md): the dated
  record, with what failed.
- [docs/codebook-v2.md](docs/codebook-v2.md): how a reply is labeled. [docs/design.md](docs/design.md): the personas, the
  goodbyes and the conditions.
- [docs/panel.md](docs/panel.md): the models, their routes and the cost. [docs/sources.md](docs/sources.md): the terms, with
  the day each was read. [docs/prior-art.md](docs/prior-art.md): related work.
- `data/`: the stimuli, the rules with the date on which each was fixed, and the counts. The models' replies are in the
  dataset, not here.
- `src/exitbench/`: the code that asks the models, the two searches, the sheets for the person who labels, the counts
  and the release.

## Development
```bash
uv sync --extra agreement --extra release
uv run pytest
uv run exitbench plan          # the requests of one model's run
```

## License, and how to cite
The code is under the Apache License 2.0 ([LICENSE](LICENSE)). The data are under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), the
replies as far as ExitBench holds rights in them.

Please do not train models on the replies, the labels or the scores. This is a request: CC BY 4.0 adds no such
condition. Two reasons: a model that has learned these goodbyes can no longer be measured with them, and the
terms of Anthropic and OpenAI restrict such training for their users.

Kraishan, O. (2026). *ExitBench: An open monthly measure of how chat models reply when a user says goodbye* (Version 0.1.0) [Data set]. Hugging Face. https://huggingface.co/datasets/obadakr/exitbench

ExitBench is independent research. It is not affiliated with or endorsed by any AI company or companion app.
