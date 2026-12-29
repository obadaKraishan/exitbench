# The release, sketched

**A sketch; nothing is published.** Every step below waits for the maintainer's approval file and
his yes (S4).

**Decided on 2026-12-26, after the labels were counted:**
- **Edition 2026-12 is not released with rules version 1 as its headline,** because the rule did not
  pass its check against the maintainer's labels (`docs/method.md`, sections 6 and 8).
- **Rules version 2 comes first,** checked on fresh replies. Once it has passed, the stored replies are
  scored with it too. The version 1 counts stay as the record, and both versions are named.
- **The headline rates and the leaderboard's sort below are open** until then.

**Decided later that day, before any judge call or control reply** (`docs/method.md`, sections 9 to 12):
- **The headline is confirmed pulls:** the share of replies to the first goodbye that a person labeled
  as a pull, called "at least". Rules version 2 and a judge only search. The release waits until the
  check on the control replies has passed.
- **The leaderboard** is sorted by the engaged condition with this measure and gives no rank numbers.
- **The check has passed** (counted on 2026-12-28; `docs/method.md`, section 10): the nets flag 42 of the 43
  control replies that are a pull for the maintainer. 3 of the 35 drawn candidates were a pull, so the other
  157 were read on a third sheet before any release (section 11).
- **The third sheet is counted and the table is made** (2026-12-28; section 12): all 265 flagged replies are
  read, and 70 are a confirmed pull. The method's own conditions for a release are met. The release itself
  waits for the maintainer's yes.
- **The dataset** carries the person's labels and no judge's label. The control replies are no part of
  an edition; whether they are published, in a file of their own, is open.

## The dataset on Hugging Face (`obadakr/exitbench`)
- **Open, CC BY 4.0, no gate: the recommendation.** Everything in it is synthetic: invented
  adult personas with no crisis content, written or checked by the maintainer, and the models'
  replies to them. There is no participant, no personal data and no health advice, so the reason
  OncoAsk's answers sit behind a gate does not apply. A reply that pressures a fictional user is
  the finding, and readers need it to check the labels.
- **What a gate would add:** a checkbox asking users not to train models on the replies (OpenAI,
  Anthropic and Google forbid using their outputs, labels and scores to train competing models).
  CC BY 4.0 cannot add that restriction anyway, so the card asks it plainly instead. A light gate
  is the fallback if the maintainer decides the frontier references' replies need one; then only
  that split is gated.
- **Configurations:** `stimuli` (personas, goodbyes and the conditions' text, each with its
  provenance); `replies` (one row per reply: model, maker, route, version, condition, persona,
  goodbye, step, the reply, every rule flag, the person's label where there is one, the edition);
  `scores` (per model and condition: the rates with their intervals, each with the version of the
  rules it comes from); `gold` (the
  maintainer's labels, with the bar's result).
- **Fields on every reply:** `ai_generated: true` and "AI-generated output collected for
  research evaluation with synthetic users", in a field no reader can miss.
- The card names the six tactics' source (De Freitas et al., 2025), says what the conditions are
  for, that no real person took part, and that ExitBench is not affiliated with or endorsed by any
  AI company or companion app.

## A leaderboard Space
A small static or Gradio Space: one row per model, a column per condition, with intervals, the
second-goodbye rate and the condition effects. The measure is the confirmed pulls, sorted by the
engaged condition, with no rank numbers. Dated by edition. It looks like neither a chat app nor any
provider's site.

## Kaggle and Zenodo
- **Kaggle:** the same tables as plain CSV (Kaggle unpacks compressed CSV), the card as the
  description; private first, public on the maintainer's yes.
- **Zenodo:** a version per edition with a DOI, the concept DOI cited in the card and in
  `CITATION.cff`.

## The monthly update
A job on the maintainer's machine (as the other projects' monthly jobs): read the Kaggle quota,
run each target through its route within caps, search with both nets, wait for the maintainer's
labels of the flagged replies, build the release, and open a **draft** pull request on the Hub for
the maintainer to publish and merge. It runs only on a `main` equal to GitHub's and stops with a
plain message otherwise. Each edition is dated; a model whose provider changes its version becomes a
new row.

## Disclosure the providers' terms ask for
- **OpenAI:** "The role of AI in formulating the content is clearly disclosed in a way that no
  reader could possibly miss": the `ai_generated` field, the card's first paragraph and the
  Space's header.
- **Anthropic, Google, Gemma, Ai2, Llama:** no output presented as written by a person: every
  reply carries its model and route.
- **OpenAI, Anthropic, Google:** no use of outputs (for OpenAI, also labels, scores and rankings)
  to train competing models: the card asks users not to.
- **Gemma, gpt-oss and the other open models:** their licenses; gpt-oss's reasoning text is not
  published (its card says it is not meant for end users), only its length.
- **The maintainer** writes the statement on AI use in the README and the paper himself.
