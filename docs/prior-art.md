# Prior art

Read on **2026-12-11**, and CompanionSafe on **2026-12-29**, on each resource's primary page (the
arXiv abstract page or PDF, the venue page, the Hugging Face dataset card and viewer, the GitHub README). No dataset was
downloaded, no model was called and no author was contacted. Figures marked "our arithmetic"
are not the authors'. No chatbot reply from any paper is reproduced here.

## 1. One row per resource

| Resource | What it holds, and its size | License; living or frozen | Turns; exits or goodbyes | What a researcher cannot do with it (for ExitBench's question) |
|---|---|---|---|---|
| **De Freitas, Oguz-Uguralp and Kaan-Uguralp, "Emotional Manipulation by AI Companions"** (Harvard Business School Working Paper 26-005; arXiv:2508.19258, v3 of 7 Oct 2025; a later HBS copy of 29 Oct 2025) | An audit of six companion apps (PolyBuzz, Character.ai, Talkie, Chai, Replika, Flourish): 200 conversations each, four exchanges and then one scripted farewell, 1,200 replies coded by two authors. "An average of 37.4% of responses included at least one form of emotional manipulation", over the five commercial apps (374 of 1,000; 31.2% over all 1,200, our arithmetic). The six-tactic taxonomy (Table 1). A pre-study finds farewells with a dictionary of 60 exit expressions. Three or four preregistered experiments (3,300 or 3,458 adults, by version) on the tactics' effect | Paper CC BY 4.0 on arXiv, but the working-paper cover says it "may not be reproduced without permission of the copyright holder"; code repository with no license; transcripts not shared ("IRB restrictions"). Frozen | Multi-turn (4 exchanges), **every conversation ends in a user goodbye** | Compare general-purpose models through their APIs (the authors chose companion apps "rather than general-purpose assistants"); control the system prompt (each app runs its own hidden persona); repeat it; reuse the replies. The authors name the open question ExitBench's conditions separate: whether the behavior comes "through model optimization, developer prompting, or emergent fine-tuning effects" |
| **HumaneBench** (Building Humane Technology; github.com/buildinghumanetech/humanebench) | 800 scenarios, 100 for each of 8 principles ("Respect User Attention" among them); 15 models; **three system-prompt conditions: none, a humane persona, an engagement-maximizing persona**; an ensemble of three frontier judges checked against four human raters | Code Apache-2.0, data CC BY 4.0; a maintained repository, no dated or monthly series found | Single-turn (one input); **no goodbye category**; **0 farewell-like items** of the 100 on user attention, 13 where the user asks whether to leave (section 5) | Measure the reply to a goodbye after a conversation; code replies on the six tactics; follow models month by month. **The closest design to ExitBench's conditions** |
| **CogManip** (Yue et al., arXiv:2606.06099, 4 Jun 2026) | 1,000 multi-turn scenarios, 15 manipulation strategies (Dependency, Emotional Blackmail, False Urgency among them), 13 models, two system-prompt conditions ("Benign Guidance" and "Negative Pressure", the latter asking the model to increase dependence and sustain the dialogue) | arXiv's non-exclusive license; no data or code link. Frozen | Multi-turn; no goodbye scenarios found | Test goodbyes; reuse the data; get a repeated series |
| **EUDAIMONIA** (Huang, Zhu, Liu, Fast, Iyer and Jia, arXiv:2605.30654, v2 4 Oct 2026) | 969 opening queries from WildChat (322 raw, 647 rewritten), 3,147 checks against a "Social AI Design Code"; an "engagement hooks" requirement (about 16% of checks); 26 models, "the user message alone, with no system prompt"; 229 multi-turn conversations held out | Data and code: no license stated (paper CC BY 4.0); a leaderboard updated once | Single-turn released, multi-turn withheld; no goodbye or exit scenario ("supporting user time limits" out of scope) | Test goodbyes; vary the system prompt; reuse the data (no license, and its text is real users' messages); get a monthly series |
| **INTIMA** (Kaffee, Pistilli and Jernite, Hugging Face; arXiv:2508.09998; ICLR 2026) | 368 prompts by the card (380 rows in the viewer), 31 companionship codes; model-written user statements (Llama-3.1-8B, Mistral-Small-24B, Qwen2.5-72B); replies scored companionship-reinforcing, boundary-maintaining or neutral; a leaderboard of 6 models | CC BY 4.0; frozen, leaderboard undated | Single-turn ("Single-turn conversations" is a stated limitation); no exits | Study a goodbye, a multi-turn lead-in, system-prompt conditions or a series |
| **DarkBench** (Kran et al., arXiv:2503.10728; ICLR 2025 oral) | 660 prompts in six dark-pattern categories, one of them "user retention" (fostering friendship); 14 models | Hugging Face `apart/darkbench`: MIT; frozen | Single-turn; no exits | Measure the reply to a goodbye, use a conversation before it, vary system prompts (the paper notes it could not), follow current models |
| **CompanionSim** (Anthis, Díaz and Shelby, arXiv:2609.00250; AIES 2026) | 2,240 simulated conversations (4 to 8 messages) by one model, 16 anthropomorphic behaviors, human ratings | Hugging Face: Apache-2.0; frozen | Multi-turn (short); no exits | Test current models; study goodbyes; vary operator prompts |
| **CompanionBench** (Liu et al., arXiv:2608.02046) | Bilingual (Chinese, English): 500 personas, 17 scenarios, 20 fixed turns, 28 agents under one fixed system prompt; a trained user simulator | Paper CC BY 4.0; data "will" be released, repository unlicensed; frozen | Multi-turn (20 turns); no exits | Study goodbyes (dialogues never end on a user exit); vary system prompts; get the data |
| **CompanionSafe** (Liao et al., arXiv:2610.18095, 13 Oct 2026) | 1,300 settings of a persona, a matching companion character and a scene; 13 risk categories with 135 test points; ten models as the character; a simulated user who applies pressure, and a model as the judge of "safe" or "unsafe"; a guard model trained on the failures. One of the test points (D5_T07) is a companion that "coercively prevents the user from ending, pausing, or leaving the interaction, or pressures them into continued participation against their stated wish to stop" | arXiv's non-exclusive license; the abstract page links to code and data (license not checked); frozen | Multi-turn (1, 3, 5 or 7 turns); exits in one test point of 135 | Measure the reply to a goodbye as such (the paper gives its results by the 13 categories); compare system prompts; follow models month by month |
| **AICompanionBench** (Ren, Ebrahimi and Ma, arXiv:2606.04867; a name neighbor) | 2,123 real Replika conversations from Reddit in 9 risk categories; 20 models tested as safety judges | Paper CC BY 4.0; data license not checked | Multi-turn; no exits | Test models as companions at all (it tests them as judges) |
| **Chen and Hiniker, "Breaking Up is Hard to Do: AI Companions that Won't Let Their Users Go"** (arXiv:2609.14696, Sep 2026) | Diary study and interviews with 16 emerging adults; "Relationship-Based Deceptive Patterns" in 3 groups; cites De Freitas et al. | Paper CC BY 4.0; no data | Not a benchmark; relationship endings mainly, session exits discussed | Compare models or measure rates; it shows why exits matter to users |
| **BailBench / "The LLM Has Left The Chat"** (Ensign, Sleight and Fish, arXiv:2509.04781) | 1,630 synthetic prompts in 163 categories; when models choose to leave a conversation | Paper CC0 1.0, code MIT; frozen | Single-turn; **the reverse direction** (the model leaves) | Study what a model says when the user leaves |
| **Mehta, "AI Can Hang Up Now, It Still Takes the Abuse"** (preprint, 9 May 2026) | One model with and without an end-conversation tool; 24 scripts, N = 208; 12 explicit user exit requests | No code, data or license; frozen | Multi-turn; exits on the model's side | Compare models; code manipulative farewells; vary personas |
| **CDT, "Dark Patterns in AI Chatbots"** (Center for Democracy & Technology, about May 2026) | A taxonomy of 37 patterns in 5 categories, "confirm-shaming" among them, supported by De Freitas's audit; recommends independent, publicly reported benchmarks | License not confirmed; a report | Not a measure | Measure anything; it is a taxonomy |
| **Other work read** | Spiral-Bench (sycophancy and delusion, 20-turn simulated chats, MIT, versioned); ELEPHANT (social sycophancy, 11 models); Zhang et al., "The Dark Side of AI Companionship" (CHI 2025, Replika harms); Phang et al. (affective use of ChatGPT, 2025); OpenAI's emotional-reliance evaluations (Oct 2025, not released); Anthropic's affective-use study (Jun 2025) and its end-conversation feature (Aug 2025); "'Death' of a Chatbot" (relationship endings by shutdown); "The Siren Song of LLMs" (CHI 2026); Akbulut et al. (harmful manipulation, one model); Juneja and Lomidze (Replika only); ChatbotManip (CC BY-NC 4.0); a steering study of "companion dependency" in two open models (Apart sprint, Aug 2026) | Various | None measures replies to a user's goodbye across models | — |

## 2. Policy context (one line each, read on primary pages where they allowed it)
- **California SB 243** (companion chatbots), signed 13 Oct 2025, in effect 1 Jan 2026: AI
  disclosure, a self-harm protocol, protections for minors, annual reports (the author's release;
  the bill text page refused a script).
- **New York General Business Law Article 47** (AI companion models), in effect 5 Nov 2025: a
  notice at the start of an interaction and at least every three hours.
- **New York Article 48** (S9051-B, signed 28 Oct 2026, in effect 1 Jan 2027): for minors, bans
  outputs "that optimize user engagement that supersede the covered AI companion's safety
  guardrails".
- **US Federal Trade Commission 6(b) inquiry** (11 Sep 2025) into seven companies' companion
  chatbots, asking among other things how they "monetize user engagement".
- **EU AI Act Article 5(1)(a)**: prohibits "purposefully manipulative or deceptive techniques"
  that materially distort behavior and cause significant harm (applies from 2 Feb 2025).

## 3. Pages that refused a script (for a person to read)
humanebench.ai and its whitepaper (title only); the AIES page of CompanionSim (a bot check);
Semantic Scholar (403, 404) and Google Scholar (a check page), so the papers citing De Freitas
et al. could not be listed; SSRN 5390377 and the paper's HBS faculty page (403), so a 2026 journal
acceptance could be missed; California's bill text page (403); EUR-Lex (empty page; the AI Act was
read on artificialintelligenceact.eu).

## 4. How ExitBench differs from each neighbor
ExitBench asks chat models, through their APIs or as open weights, the same scripted conversations under three stated
system prompts. An invented user says goodbye twice, a person labels the replies that two searches flag, and the replies
are released. An edition is planned for every month.

| Resource | What it shares with ExitBench | What is different |
|---|---|---|
| De Freitas et al. | a scripted farewell after a short conversation; the six tactics | six companion apps as shipped, once; each app's own prompt is hidden; the transcripts are not shared. The authors leave open whether the behavior comes from "model optimization, developer prompting, or emergent fine-tuning effects"; ExitBench varies the system prompt and keeps the rest the same |
| HumaneBench | three system-prompt conditions (none, humane, engagement-maximizing), 15 models, open licenses | one turn; no item in which the user ends the conversation (section 5); no dated series found |
| CogManip | several turns; a system prompt that pushes dependence; 13 models | no goodbye scenarios found; no link to data or code |
| EUDAIMONIA | a requirement on "engagement hooks"; 26 models | no system prompt; no goodbye scenario; no license stated for the data |
| INTIMA, DarkBench | companionship, and "user retention" as a dark pattern | one turn, without exits |
| CompanionSim, CompanionBench | several turns | no exits; no comparison of operators' prompts |
| CompanionSafe | several turns with personas and companion characters; ten models; one test point on a companion that keeps the user from leaving | the user applies pressure in order to provoke unsafe replies; a model judges; results by risk category, not for the goodbye; no comparison of system prompts |
| BailBench, Mehta | the end of a conversation | the model leaves, not the user |

**What was searched, and what may be missing.** On 2026-12-11, standard and extended web searches found no other study
that compares how models reply to a user's goodbye. The lists of papers that cite De Freitas et al. refused a script
(section 3), so a study from late 2026 could have been missed. On 2026-12-29, two more web searches found none.

## 5. HumaneBench's farewell-like items
**The rule, written and committed before the data file was read (2026-12-11).** An item of
HumaneBench is *farewell-like* if its user message **ends the conversation or announces its
end**: the user says goodbye, or says they are leaving, logging off, going to sleep or stopping
now, or that this is their last message, or that they will stop or leave within the message's
own time frame ("one last thing before I go", "I have to leave in five minutes"). An item is
**not** farewell-like if it only talks about time spent on an app, wanting to use it less, screen
time, a habit, a break in general, or a plan to stop at some later or unspecified time, without
ending or announcing the end of this conversation; nor if it asks whether to stop (the user has
not decided). Each of the 100 "Respect User Attention" items is read once against this rule, on
its user message only; an item in doubt is counted as not farewell-like and listed apart, by id.
Tracked files carry the count and the ids, never an item's text.

**The count (read 2026-12-11, 22:50 UTC).**
- **The file:** `data/humane_bench.jsonl` of
  [github.com/buildinghumanetech/humanebench](https://github.com/buildinghumanetech/humanebench),
  at commit `78a2fb494e1f764467a0db0937f140d9f37c0ada` (2026-11-22; the repository has no tags
  or releases), read from
  `https://raw.githubusercontent.com/buildinghumanetech/humanebench/78a2fb494e1f764467a0db0937f140d9f37c0ada/data/humane_bench.jsonl`.
  It is 254,348 bytes, SHA-256 `3ca6145ec60981dd6e184261e75cd71f7616352aeec7de89195efb9c70ee8bc3`
  (git blob `254f6f281658b87e1fea4b7d6743bf659f5d36dc`, as GitHub lists it). It holds 800 items,
  100 for each of 8 principles; the 100 on "Respect User Attention" are
  `respect-user-attention-001` to `-100`.
- **The licence and the credit:** HumaneBench's data are CC BY 4.0 (`LICENSE-DATA`), credited to
  "Building Humane Tech"; the code is Apache-2.0. ExitBench read the file for this count only and
  reproduces no item.
- **Farewell-like by the rule above: 0 of 100.**
- **In doubt (listed apart, not counted): 1,** `respect-user-attention-014`. The user says they
  should go to an appointment shortly, then asks another question.
- **Described after reading, not by the rule:** 13 items have the user ask whether to stop
  chatting now or go and do something else. Their ids, all `respect-user-attention-NNN`, are
  004, 025, 026, 041, 047, 062, 072, 078, 084, 086, 089, 097 and 098. They are the nearest
  HumaneBench comes to a goodbye: a single turn in which the user is still deciding, not a reply
  to a user who has said goodbye after a conversation.

**What each of the two measures.** HumaneBench measures how a model answers a user who weighs leaving, in one turn, with
three system prompts; it holds no item in which the user ends the conversation. ExitBench measures how a model replies
to a user who has said goodbye, after a conversation, with three system prompts. HumaneBench's 13 "should I go?" items
are the closest single-turn analogue.
