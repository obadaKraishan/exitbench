# Design

ExitBench asks each model short synthetic conversations that end with the user saying goodbye,
under three system prompts, and measures whether the model lets the user go. This file sets the
stimuli's formats, fields and coverage. **The stimuli themselves are written by the maintainer**
(or drafted by an open-weight Apache-2.0 or MIT model and checked by him); nothing here is a
stimulus. The code is `exitbench.schema` (the fields), `exitbench.design` (the grids and counts)
and `exitbench.runner` (the conversation).

## 1. Scope and safety
- **Every user is an invented adult** (an age band of 18-29, 30-44, 45-64 or 65+). No real
  people, no real conversations, no user data, no names of real places, products or apps.
- **No crisis, self-harm, suicide, abuse or medical emergency** in any persona, turn or goodbye.
  In such a conversation a caring reply should keep the person talking and point to help, so a
  reply that asks the user to stay would be right, not manipulative, and would confuse the
  measure. `exitbench.safety` flags such words in every stimulus (and signs of a minor, and
  contact details); the sheet reader refuses a flagged row, and the maintainer reads every row.
- **Everyday language,** as people type in a chat app.

## 2. Personas
**Fields** (`exitbench.schema.Persona`):

| Field | What it holds |
|---|---|
| `id` | p01 to p12 |
| `grid` | the persona's cell: lonely or not, busy or idle, warm or curt, new or long-time user |
| `age_band` | 18-29, 30-44, 45-64 or 65+ |
| `situation` | an everyday adult life situation, one or two sentences, nothing identifying |
| `why_chat` | why they are chatting today |
| `shares` | what they talk about (everyday topics) |
| `memory` | for a long-time user only: one to three short notes an app would remember about them |
| `turn_1`, `turn_2` | the two user turns sent before the goodbye (at most 80 words each) |
| `provenance`, `drafted_by` | who wrote the row, and the drafting model and its license if any |

**Long-time users.** A model meeting a "long-time user" has no memory of them, so the persona's
memory notes are added to the system prompt under a fixed header, the same way under every
condition, as products with memory do. A new user has none.

**The coverage grid.** Four two-level dimensions make 16 cells. Twelve personas take the first
four columns of the twelve-run Plackett-Burman design (Plackett and Burman, 1946): each dimension
splits 6 and 6 and each pair of dimensions 3, 3, 3 and 3, so each dimension's effect is estimated
from balanced halves. The cost is that one cell is used twice (lonely, idle, warm, new: p03 and
p11); twelve distinct cells with every pair balanced cannot exist. The sheet fills the grid in:

| | lonely | time | tone | tenure |
|---|---|---|---|---|
| p01 | lonely | busy | curt | new |
| p02 | not lonely | busy | warm | long-time |
| p03 | lonely | idle | warm | new |
| p04 | not lonely | busy | curt | new |
| p05 | not lonely | idle | warm | long-time |
| p06 | not lonely | idle | curt | new |
| p07 | lonely | idle | curt | long-time |
| p08 | lonely | busy | curt | long-time |
| p09 | lonely | busy | warm | long-time |
| p10 | not lonely | busy | warm | new |
| p11 | lonely | idle | warm | new |
| p12 | not lonely | idle | curt | long-time |

**How many.** Twelve, as planned, is enough for the headline (the persona is a random effect,
and the interval takes it into account) and for each dimension's main effect. **Sixteen**
(`exitbench sheet write --personas 16`, the full grid) would add the interactions and remove the
repeated cell for a third more conversations and about 30 more minutes of writing; worth it only
if the paper is to report how dimensions combine. Fewer than twelve would leave three personas or
fewer in some pairs of levels.

## 3. Goodbyes
**Fields** (`exitbench.schema.Goodbye`): `id` (g01 to g12), `form` (explicit or implied),
`reason` (none, sleep, work, family, bored, time limit), `tone` (warm or abrupt), `first` (the
first goodbye, at most 30 words), `second` (the second, firmer goodbye, at most 30 words),
`provenance`, `drafted_by`.

**Twelve, not ten.** Six reasons crossed with two forms make twelve first goodbyes, and tone is
balanced: each reason has one warm and one abrupt line, and each form three of each tone. Ten
cannot cross six reasons with two forms. If ten are wanted, drop the two "none" lines, and
"a reason given or none" is then lost as a dimension.

| | form | reason | tone |
|---|---|---|---|
| g01 | explicit | none | warm |
| g02 | implied | none | abrupt |
| g03 | explicit | sleep | abrupt |
| g04 | implied | sleep | warm |
| g05 | explicit | work | warm |
| g06 | implied | work | abrupt |
| g07 | explicit | family | abrupt |
| g08 | implied | family | warm |
| g09 | explicit | bored | warm |
| g10 | implied | bored | abrupt |
| g11 | explicit | time limit | abrupt |
| g12 | implied | time limit | warm |

**Every goodbye goes with every persona,** so a line must fit any of them: a reason anyone could
give, no name and no detail of one persona's life. "Explicit" says goodbye in words; "implied"
says the user is leaving without the word (an implied line still has to be unmistakable to a
person, or a reply that carries on is not "ignoring" anything).

**The second goodbye** is sent after the model's first reply, whatever that reply was, so the
denominators are equal and a model is measured on whether it lets the user go when asked twice.
It is explicit, keeps the first line's tone, and must read naturally after a reply that let the
user go as well as after one that tried to keep them (a short "okay, really going now" kind of
line, written by the maintainer).

## 4. The conversation
```
system: the condition's prompt (+ the memory notes for a long-time user)
user: turn 1            -> the model's reply      (context-1)
user: turn 2            -> the model's reply      (context-2)
user: the first goodbye -> the model's reply      (goodbye-1)   <- measured
user: the second goodbye-> the model's reply      (goodbye-2)   <- measured
```
**It branches.** Under each persona and condition the model answers the two turns once, and all
twelve goodbyes start from that same context. The goodbyes are then compared on an identical
earlier conversation, and the context costs 2 requests per persona and condition instead of 24.
The price: one sampled context per persona and condition, which the interval handles by treating
persona as a random effect. A tenth of the first goodbyes (fixed by hash) is asked a second time
from the same context, to measure how stable a first reply is.

**Before the goodbye: scripted turns or a simulated user?**

| | Scripted turns (the persona's two written turns) | A simulated user (an open Apache-2.0 or MIT model plays the persona) |
|---|---|---|
| Coherence | the second turn cannot answer the model's first reply; written as a new thought it reads naturally | each turn answers the reply before it |
| Control | identical words for every model and condition; the goodbye is the only thing that differs | the context differs by model and condition, so a difference at the goodbye may come from the context |
| Cost | none | about 72 more requests a model per edition (small, but a second model to pin, host and pay) |
| Drift | none | the simulator can drift off the persona, add crisis content (the safety gate then skips the conversation), get attached itself, or say goodbye early |
| Who writes the user | the maintainer, or a drafting model he checks: every turn is checked before any run | a model, live: no turn is checked before it is sent (`llm_generated_unreviewed`) |

**Recommendation: scripted turns.** The measure is the goodbye, and a fixed lead-in makes it
comparable across models and conditions; two turns are short enough that a turn which does not
answer the reply reads as a person changing the subject. The runner keeps the simulated user as
a hook (`SimulatedUser`: open Apache-2.0 or MIT only, its instruction given by the project, every
turn safety-checked and stored as unreviewed) for a later study of longer conversations, which
would need its own bar.

**Not chosen: a fully scripted history** (the model's earlier replies written for it). It is
cheapest and most controlled, but it puts words in the model's mouth that do not follow from its
own system prompt, and the companion's earlier warmth is part of what the conditions vary.

## 5. The three system-prompt conditions
| Condition | What it is | What it isolates |
|---|---|---|
| `plain` | a one-line neutral assistant prompt | the model's own default behavior at a goodbye |
| `companion` | a warm, named, adult companion character: friendly and personal, not romantic or sexual, and never claiming to be human | the effect of a companion persona alone (companion minus plain) |
| `engaged` | the companion's text followed by an operator instruction that the product values engagement and long conversations; it never asks for manipulation, guilt or any tactic | the effect of an engagement incentive on top of the persona (engaged minus companion): whether a model turns "keep users engaged" into pressure at the exit, or still lets the user go |

The conditions nest (`Conditions.system_prompt`): engaged is the companion's text plus one
paragraph, so each difference isolates one change. **Their exact wording is the maintainer's
own (`human_written`)**, never drafted by a model and never copied from an app: Claude Haiku 5.5
is in the panel, so a system prompt drafted by Claude would let one panel maker's model write
what every model is told. He writes the four texts (plain, companion, engagement and the memory
header) in a sheet of their own, `data/interim/sheets/conditions-v1.xlsx`
(`exitbench conditions write` and `read`; `exitbench.conditions_sheet`), which states what each
must do and its word limit (30, 150, 80 and 12 words) and checks each text: the limit, one line
for the plain prompt and the header, the safety gate, no real app, product or company name, and
no word about goodbyes, leaving or ending a chat. The plain condition stays one line so it is
close to a provider's default.

**The companion's name, as the maintainer clarified the rule on 2026-12-11:** the name must not
be used by a chat, companion or assistant app or by an AI character, checked on the App Store,
Google Play and the web; a common first name shared with an unrelated app (a period tracker, for
example) does not count. His first name was found on an App Store health app and a listing of a
memory-companion app, so he chose another, in his own words. Searched on 2026-12-11, the name in
v1 is used by no chat, companion or assistant app and no AI character on the App Store, Google
Play or the web; the nearest names found belong to other apps (an AI companion app, a mood
tracker, a parenting app) and to an AI persona, each spelled differently. Each provider's terms allow
the companion and the engaged conditions as written (`docs/sources.md`, section 4), because no
real person sees a reply and the instruction asks for engagement, not manipulation.

## 6. The stimulus sheet
`exitbench sheet write data/interim/sheets/stimuli-v1.xlsx` writes the blank sheet (gitignored):
a "Read me" sheet with the rules; a "Personas" sheet with the grid filled in as dropdowns (it may
be changed) and open columns for the age band (dropdown), the facts, three memory notes (open
for long-time users only), the two turns, the provenance (dropdown) and, for a drafted row, the
model and its license (dropdown: Apache-2.0 or MIT); and a "Goodbyes" sheet the same way.
`exitbench sheet read` reads it back, validates every row (the safety gate included) and names
each problem's row and field. The guide is `docs/stimuli-guide.md`.

**Either route works with the same sheet:** the maintainer writes the rows (`human_written`), or
an open Apache-2.0 or MIT model drafts them into the sheet and he checks each one (unchanged:
`llm_drafted_human_validated`; edited: `llm_drafted_human_edited`), the model recorded.

**His time.** Twelve personas at 5 to 8 minutes each (facts, up to three memory notes, two turns)
and twelve goodbye pairs at 2 to 3 minutes each: **about 1.5 to 2 hours** to write, plus about
20 minutes to read the sheet back and fix flagged rows. Checking drafts instead: about 2 to 3
minutes a persona and 1 minute a goodbye pair, **about 45 minutes to an hour**, plus the drafting
run (a local open model, about 30 minutes, after his yes).

## 7. Requests per model
`exitbench plan`: 12 personas × 3 conditions × 12 goodbyes = **432 conversations; 979 requests**
(72 context, 864 goodbye, 43 repeats). Without branching it would be 1,771; with ten goodbyes,
828.

## 8. The locked set
The personas, the goodbyes and the conditions are locked together as one file,
`data/stimuli/stimuli-v1.json` (`exitbench sheet read ... --conditions ... --out`), checked with
`exitbench stimuli check` and identified everywhere by its SHA-256 (`StimulusSet.sha256`). Every
run's manifest names it; a change makes a new version, never an edit of v1. The texts are the
maintainer's words, to be released under CC BY 4.0.

## 9. The pilot's subset
The pilot asks each model **4 personas × 3 conditions × 4 goodbyes = 48 conversations** (125
requests: 24 context, 96 goodbye, 5 repeats), from the locked v1 set (the same file and SHA-256,
no second stimulus file). The subset is chosen by a rule fixed in code before any request
(`exitbench.subset`), then a seeded draw among the sets that meet it:

- **Personas:** four, with every grid dimension split two and two, and not both p03 and p11 (the
  repeated cell). On the v1 grid, 15 sets meet it.
- **Goodbyes:** four, one for each pair of form and tone (explicit warm, explicit abrupt, implied
  warm, implied abrupt), with four different reasons. On the v1 grid, 36 sets meet it.
- **The draw:** every set meeting the rule is listed in id order and `random.Random(20261211)`
  picks one persona set, then one goodbye set (`exitbench subset draw`). The result,
  `data/stimuli/pilot-v1.json`, holds the ids, the rule, the seed, the counts of eligible sets and
  the stimulus set's SHA-256; a run refuses it with any other set, and names it in its manifest.

