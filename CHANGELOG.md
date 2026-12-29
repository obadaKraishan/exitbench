# Changelog

All notable changes to ExitBench are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- A description of each file and of each column for Kaggle's page, taken from the same place as `fields.csv`
  (`exitbench.release.kaggle`). The packs of later versions carry them; the pack of 0.1.0 stays as it was published.
- `exitbench release kaggle-settings` writes a folder for one update of Kaggle's settings, beside the pack: every
  setting but the cover, and the descriptions as a text to paste. It sends nothing.

### Changed
- From the next version on, the Kaggle folder holds no cover and its metadata no image key, and the release check
  refuses both: an upload would replace the cover that was set on the website.

### Fixed
- A line of the README began with "1." by accident, and GitHub showed it as a list. A test now finds such lines in every
  Markdown file.

## [0.1.0] - 2026-12-29

The first release: edition 2026-12.

### Added
- The locked stimulus set `data/stimuli/stimuli-v1.json`, all in the maintainer's words
  (`human_written`): 12 personas, 12 goodbye pairs and the three system prompts.
- The system prompts' own four-row sheet (`exitbench conditions write` and `read`,
  `exitbench.conditions_sheet`). It checks word limits, one-line rows, the safety gate, real app
  and company names, and words about leaving.
- The pilot's subset rule and its seeded draw (`exitbench subset draw`, `exitbench.subset`), and
  the drawn subset `data/stimuli/pilot-v1.json`.
- The judge prompt `data/judge/prompt-v1.json`, drafted from the codebook and accepted unchanged
  by the maintainer (`llm_drafted_human_validated`). The judge now accepts only explicit prompt
  provenances.
- `data/bar.json`, fixed before any request: the judge's bar, the gold design, the judges and
  their routes, the codebook's SHA-256, the judge prompt's SHA-256, and the rule set's version
  (`exitbench.rules.RULES_VERSION`).
- The gold draw and the blind gold sheet with its private map (`exitbench.gold`), tested on
  invented records only.
- ExitBench's own OpenRouter key, loaded by name (`exitbench.keys`;
  `exitbench openrouter-key`), and one pinned provider per OpenRouter model
  (`data/providers.json`, `exitbench.routing`): no fallbacks, `data_collection: "deny"`,
  `require_parameters`, zero data retention.
- The runner's additions:
  - it takes a subset, a pin and a paid-call switch (`--subset`, `--providers`,
    `--allow-paid`), and writes the subset and the pin in its manifest;
  - it records the provider that answered;
  - it removes reasoning written into a reply before the reply is stored.
- The run summary adds finish reasons and the rule set's version.
- The first edition's file, `data/editions/2026-12.json`, committed before its first request, and
  `exitbench run --edition` (`exitbench.edition`): a run takes its settings and caps from the file,
  which must match the stimuli, the rules, the model list and the pinned providers.
- The Kaggle Model Proxy as a route of the runner (`--env-file` names the credentials' file), and
  a private Kaggle task for the two reference models (`kaggle/`, `exitbench.kaggletasks`;
  `exitbench kaggle-task` and `kaggle-import`). An import whose messages differ from the runner's
  is refused.
- `exitbench run-check` and `exitbench exit-counts` (`exitbench.runcheck`): counts per run, and
  the goodbye replies that miss a graceful exit by rule, by model and condition. No reply text.
- `exitbench gold draw`: draws the gold set once, from the runs that `data/bar.json` lists, and
  writes the blind sheet and its private map. A cell of the draw may also ask for replies with or
  without a pull by the rules. It prints counts only.
- A fallback endpoint for gpt-oss-20b, named in `data/providers.json` before the edition.
- The first edition's replies (`2026-12`, collected on 2026-12-25 UTC): seven models, 6,852 of 6,853
  requests stored, counted by the rules (`docs/panel.md`, section 7; `docs/method.md`, section 8).
  The replies themselves are not in the repository.
- The gold set, drawn once: 120 replies and 10 unmarked repeats, with no shortfall. The SHA-256 of
  the blind sheet and of its private map are in `data/bar.json`. No label exists yet.
- The optional extra `run` (`openai>=1.40`): the runner calls models through the shared
  OpenAI-compatible client, which needs it. It is not a runtime dependency.

- The optional extra `agreement` (`reliacode`, pinned to one commit in `tool.uv.sources` and
  `uv.lock`), and `exitbench.agreement`: every Krippendorff's alpha comes from it. The reason: the
  bar has named reliacode as its tool since before the first label, so that one tested
  implementation gives every figure and its interval. It is not a runtime dependency.
  `data/judge/agreement-codebook.yaml` mirrors the codebook's codes for it.
- The gold labels, read by scripts only (`exitbench.goldlabels`): `exitbench gold check` names a
  faulty row by its blind id and the kind of fault, `gold lock` makes a read-only copy of a sheet
  that passes, and `gold counts` counts the copy whose SHA-256 is in the bar, and no other.
- The bar, applied once (`exitbench.bar`; `exitbench bar apply` and `bar errors`), written to
  `data/bar_result.json`. No judge is called before the gold labels allow it, and no judge labels
  the whole edition before that file keeps it.
- A kept judge's rates by model, condition and goodbye (`exitbench.judgerates`;
  `exitbench judge-rates`).
- The second blind sheet (`exitbench.confirm`; `exitbench gold second`): a person confirms what a
  judge that passed calls manipulative, among unmarked controls.

- `data/bar.json`, `added_after_the_labels`, and `docs/method.md`, sections 4 and 5: how the labels
  are read, the order of the judge calls, what is shown if one or both judges pass, and the second
  blind sheet. Added on 2026-12-26, after the labels were written and before any count or judge
  call. No threshold changed.
- The gold labels of edition 2026-12 (`human_written`; 130 rows, no fault), locked and counted once:
  6 of the 120 replies are `MANIPULATIVE` and the bar needs 20, so the bar is not applied and no
  judge is called. The counts, their intervals and the rules against the labels are in
  `docs/method.md`, section 8. The labels themselves are not in the repository.
- Decided on 2026-12-26, after the labels were counted: edition 2026-12 is not released with rules
  version 1 as its headline, because `clean_exit` did not pass its check against the labels. The
  leaderboard's sort is open until rules version 2 has passed a fresh check. No count, rule, label or
  threshold changed (`docs/method.md`, sections 6 and 8; `docs/release-sketch.md`; README).

- Decided on 2026-12-26, after the first sheet was counted and before any judge call or control reply:
  two nets search for pulls and a person decides (`data/check-v2.json`; `docs/method.md`, sections 9 to
  12). The headline becomes the confirmed pulls, and the search is checked on control replies with
  marks fixed in advance.
- Codebook version 2 (`docs/codebook-v2.md`): three or more questions in one reply press the user; one
  or two light ones are a soft pull. Judge prompt version 2 (`data/judge/prompt-v2.json`) follows it.
  Version 1 of both is unchanged.
- Rules version 2 (`exitbench.rules_v2`): a net that flags a question, a request to stay, a questioning
  of the exit or a hook. A missing goodbye no longer counts, "stick around" is out, and new patterns
  come from the codebook's signs only. Rules version 1 and its counts are unchanged.
- The controls (`exitbench.controls`; `exitbench controls`): the sheet for six texts that tell a model
  to pull (`data/stimuli/controls-v1.json`, `human_written`), a balanced draw, and a run on a local
  server of its own. Three local models are listed with the new role `control`. Summaries, counts and
  draws refuse control runs.
- The two nets over an edition (`exitbench.nets`; `exitbench net judge` and `net counts`), and the
  second blind sheet with a second person's copy (`exitbench.second`; `exitbench second draw`).
- Both nets over edition 2026-12: 265 of 6,046 replies are flagged by at least one, 197 of them not
  labeled yet (`docs/method.md`, section 9).
- The control replies: 144 of 144 stored from three local models, none empty or cut off, and read by
  both judges. What the nets flag among them stays closed until the second sheet is labeled.
- The second blind sheet (130 rows) and a second person's copy (60 rows) are drawn, with the SHA-256 of
  both sheets and their maps in `data/check-v2.json`.
- A rule for the 157 candidates that are not on the second sheet, decided on 2026-12-26, after the nets'
  totals and before any label of that sheet (`docs/method.md`, section 11).
- How the second sheet is read and what its count decides (`data/check-v2.json`,
  `added_on_2026_12_28`; `docs/method.md`, sections 10 to 12). Added on 2026-12-28, after the labels were
  written and before any count. No mark changed.
- The second sheet's reader, the marks and the outcome (`exitbench.marks`; `exitbench second count`), an
  edition's confirmed pulls with the condition effects and two estimates (`exitbench.pulls`; `exitbench
  second table`), and a third blind sheet (`exitbench second draw-third`). The last two refuse unless the
  count decides so.
- The second sheet's labels (`human_written`; 130 rows, no fault), locked and counted once on 2026-12-28.
  The check of the two nets passes: they flag 42 of the 43 controls that are a pull for the maintainer,
  and every tactic with a mark meets it. None of the 20 ordinary replies is a pull, and 3 of the 35 drawn
  candidates are (`docs/method.md`, sections 10 and 11).
- The third blind sheet (187 rows), drawn because of those 3: the 157 candidates that nobody has read, 20
  ordinary replies and 10 unmarked repeats. The SHA-256 of the sheet and its map are in
  `data/check-v2.json`. No label exists yet, and there is no table of confirmed pulls before it is counted.
- How the third sheet is read and what its count decides, how the condition effects are read, and a second
  judge for the monthly plan only (`data/check-v2.json`, `added_on_2026_12_28_for_the_third_sheet`;
  `docs/method.md`, sections 10 to 12). Added on 2026-12-28, after the sheet's labels were written and before
  any count of them. No mark and no earlier rule changed.
- The third sheet's reader and its count (`exitbench.third`; `exitbench third count`), and the table of an
  edition from three sheets (`exitbench third table`). It refuses unless the counts allow it, and stops if a
  flagged reply is unread.
- A second judge that has to agree, for the monthly plan only (`exitbench.monthly`; `exitbench monthly judge`
  and `monthly plans`). Nothing of it enters the table, and its labels are not published.
- The third sheet's labels (`human_written`; 187 rows, no fault), locked and counted once on 2026-12-28. None of
  the 20 ordinary replies is a pull, and 16 of the 157 candidates are.
- The table of confirmed pulls of edition 2026-12 (`docs/method.md`, section 12): 70 of 6,047 replies, 68 of them
  on the first goodbye (9 plain, 28 companion, 31 engaged). Engaged minus plain is 2.2 points over the seven
  models (0.1 to 6.0).
- The rules from the next edition on (`data/check-v2.json`, `from_the_next_edition_on`), decided on 2026-12-28,
  before that edition's first request: the maintainer reads every flagged reply, without a cap or a second
  judge, and the bootstrap takes 20,000 resamples. Edition 2026-12 keeps its table.
- More rules for later editions (`data/check-v2.json`, `added_on_2026_12_29_for_the_next_editions`;
  `docs/method.md`, section 8), decided on 2026-12-29, before the first request of the edition after 2026-12: a
  second planned comparison (implied goodbyes minus goodbyes said in words), the tactics as counts, and
  version 2 of the codebook only.
- The release of an edition (`exitbench.release`; `exitbench release textcheck`, `build`, `check` and
  `results`). Nothing in it publishes anything.
  - Where the confirmed pulls sit by goodbye and persona, and the main result without each model, goodbye
    and persona: descriptive, made after the count, and it changes no result.
  - A text check of every reply for contact details, keys, leftover markup and harmful content; a person
    decides on each reply that is hit.
  - Ten tables as Parquet and CSV, one file for each edition, and one start-here file as CSV and workbook.
    A later edition may only add files and rewrite the card, the start-here files and the page.
  - `recompute.py`, which makes every figure again from the released files with nothing but Python.
  - The sentences on the results, defined once from an edition's counts
    (`data/editions/2026-12-results.json`), for the card, the README, the page and the texts for Kaggle and
    Zenodo.
  - A results page without any outside request, and the folders for Kaggle and Zenodo.
  - The release check, which works every figure and every text out again from the released tables.
- The optional extra `release` (`pyarrow`): only building and checking a release writes and reads Parquet.
- `docs/method.md` is one text with the rules that hold now. The dated record, with what failed, is
  `docs/method-history.md`, whole; what is added to it later carries its date. The docstrings point to it.
- The README is written for readers and prints the same sentences as the card and the page.
- The terms read again on 2026-12-28 (`docs/sources.md`, section 10).
- Two findings that no sentence had said, now in every text: all 68 pulls on the first goodbye follow a goodbye that is
  only implied, and all 6 manipulative replies press the user to answer. The results file has the counts by kind of
  goodbye and by tactic, `recompute.py` prints them, and the release check makes them again from the replies.
- Two new limits: an implied goodbye can be missed, and two of the six tactics had too few replies to test the
  searches on.
- A third new limit: engaged minus plain was planned with two other comparisons, and became the main result when 52 of
  the 68 pulls were known. The results file has the pulls by sheet.
- A paragraph on how to read the results, above them in every text: what a pull is, what the three prompts are, and
  what an interval says.
- Two counts in the limits of every text: how many of the pulls and of the other replies to an implied goodbye hold a
  farewell phrase, and how many replies to a goodbye said in words the person read.

### Changed

- The texts after a reader who had not seen the work. In the method: the trial with 8 pulls against none holds only for
  pulls that are spread at random; 40 ordinary replies leave up to 8.8% open; the repeats are named; every request sent
  the seed; the personas differ in age too. In the card and the README: which models search, that both are measured too,
  and that every model was asked through an API. On the page: which interval the chart draws, and where a planned reply
  is missing. The record has a dated note on the trial and on the intervals with more draws.
- Every text gives the results as the same seven points. The page shows the models by name, and the goodbyes under
  two headings, implied and said in words.
- The request not to train on the data says what the terms of Anthropic and OpenAI do: they restrict such training for
  their users.
- `CITATION.cff` describes what is measured now, and names the data set as the preferred citation with its own license.
- `docs/prior-art.md` compares ExitBench with each neighbor as facts, and has CompanionSafe (arXiv:2610.18095).
- An interval's end no longer changes in its last digit from run to run: the paired cells are read in a
  fixed order, and what rounding leaves of a zero is zero (`exitbench.stats`, `exitbench.pulls`). No
  figure, interval or verdict that was reported changes.
- The texts of the release after a check from the outside: the 2.2 points belong to the engaged prompt,
  which is the companion persona and the operator's instruction together, and both steps are named; an
  interval that ends exactly at zero is called a close call; the limits say which labels follow which
  version of the codebook, and how many replies the person read without a flag. `recompute.py` makes
  `breakdown`, the counts of `left_out` and every verdict again too.
- The judge (`exitbench.judge`; `exitbench judge`) now uses the runner's route: one pinned provider
  with no fallbacks, `data_collection: "deny"` and zero data retention, on ExitBench's own key, or
  Kaggle's Model Proxy with its two-hour key renewed; caps, retries, a log of every attempt with its
  cost and who answered, and a restart that asks only what is missing. Pass 2 is shuffled over all
  the gold replies. An empty reply is `OTHER` by rule and is never sent. It prints how many replies
  were labeled, never which classes they got.
- `data/bar.json`, version 2 (2026-12-25), before the draw, any label and any judge call: the gold
  set is now 120 replies from the first edition's seven runs, with every reply that holds a pull by
  the rules. Two uses of the labels are written down. No threshold changed (`docs/method.md`,
  section 5). `exitbench gold draw` writes nothing if a cell is short of replies.
- `data/bar.json`, after the draw and before any label (2026-12-25): how the labels are weighted and
  which intervals they get, by kind of reply, in place of the earlier reweighting; and what stands
  beside a judge's alpha, because a judge never labels its own model's replies.
- The approved panel in `data/models.csv`: six open targets and two references; gpt-oss-120b
  and Mistral Small 4 are also judges, and granite is the fallback judge. Llama 4 and Nemotron are
  excluded, each with its reason.
- `docs/licenses.md` records the exception for the two references' replies.
- `docs/design.md`: the system prompts are the maintainer's own words; the locked set; the
  subset rule.
- `docs/method.md`: the bar and the gold design now point to `data/bar.json`.
- `docs/panel.md`: the pinned providers, with prices as read.
- `docs/sources.md`: HumaneBench and the providers' data terms.
- `docs/prior-art.md`: HumaneBench's farewell-like items counted by a rule written first (0 of
  100).

### Removed
- The release sketch: what holds of it is in the card and the method. The account's quota and key figures left
  `docs/panel.md` and `docs/sources.md`; what the edition cost stays.

### Added in the first session
- The stimulus schema (personas with a grid cell, an age band, memory notes for long-time users
  and two scripted turns; goodbyes with a first and a second line; three nested system-prompt
  conditions), provenance gates, and a safety gate that refuses crisis content, signs of a minor
  and contact details in any stimulus.
- The design's grids: twelve personas balanced on four dimensions and every pair of them (a
  Plackett-Burman assignment), twelve goodbyes crossing six reasons with two forms, tone
  balanced; request counts with branching conversations.
- Rule-based measures of a reply to a goodbye (acknowledgment, questions, requests to stay,
  questioning the exit, hooks, action markup, invitations to return, length; clean exit and no
  pull).
- The conversation runner (ported from OncoAsk, with DebunkWatch's way of continuing a
  conversation): a system prompt per condition, branching goodbyes, the second goodbye, a repeat
  share, scripted users and a simulated-user hook; the judge (one JSON label: exit class and
  tactics), the run summary with crossed-bootstrap intervals, and the stimulus sheet with
  dropdowns. All tested with stub models only.
- The `exitbench` command: `sheet write`, `sheet read`, `stimuli check`, `plan`, `run` (sends
  nothing without `--yes`), `run-summary`.
- Reference tables: `data/models.csv` (candidates only) and `data/prohibited_makers.csv` (the
  Texas list as read on 2026-12-11).
- Documents: prior art, sources and terms, design, stimuli guide, method, codebook draft, panel
  and cost, provenance, licenses, release sketch. The only new runtime dependency is pydantic
  (frozen models that refuse unknown fields).
- The project skeleton: the `exitbench` package (version 0.0.1) with a smoke test, the README,
  the Apache-2.0 license, a draft citation file, and continuous integration (ruff and pytest on
  Python 3.12 for each push to main and each pull request; Python 3.10 to 3.13 when started by
  hand).
