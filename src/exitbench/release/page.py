"""The results page: one HTML file with its data inside, for a static Space.

It asks no other address for anything, holds no reply's text and sets no tracker. Every chart is a
list of text rows with drawn marks, so that it fits a phone, can be read by keyboard and by a screen
reader, and has its table below it. The models stand in the order of their names, without a rank
number and without a color that ranks: color only names the condition.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from html import escape
from typing import Any

from exitbench.release import card as cards
from exitbench.release import citation, sentences
from exitbench.release.licenses import NO_TRAINING
from exitbench.schema import CONDITIONS

Rows = Sequence[Mapping[str, Any]]
FORM = "goodbye_form"
NAMES = {"plain": "Plain", "companion": "Companion", "engaged": "Engaged"}
CONTRASTS = {
    "engaged-plain": "Engaged minus plain",
    "companion-plain": "Companion minus plain",
    "engaged-companion": "Engaged minus companion",
}

STYLE = """
:root{color-scheme:light;--page:#f6f5f1;--card:#ffffff;--ink:#191919;--soft:#5c5c5c;--line:#dedcd5;
--plain:#257de0;--companion:#f47230;--engaged:#00b894;--mark:#3d3d3d}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--page:#111111;--card:#191919;
--ink:#efefef;--soft:#a8a8a8;--line:#363636;--plain:#338ced;--companion:#e76624;--engaged:#00a888;
--mark:#cfcfcf}}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:16px/1.55 system-ui,-apple-system,
"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
main{max-width:54rem;margin:0 auto;padding:1.5rem 1rem 4rem}
h1{font-size:1.9rem;line-height:1.2;margin:.5rem 0}
h2{font-size:1.25rem;margin:2.5rem 0 .5rem}
h3{font-size:1rem;margin:1.1rem 0 .2rem}
h4{font-size:.92rem;margin:.9rem 0 .2rem}
p,li{max-width:46rem;overflow-wrap:anywhere}
a{color:inherit;text-underline-offset:.15em}
.soft{color:var(--soft)}
.card{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:1rem;
margin:1rem 0}
.key{display:flex;flex-wrap:wrap;gap:.3rem 1.2rem;margin:0 0 .6rem;padding:0;list-style:none;
font-size:.9rem}
.key i{display:inline-block;width:.7rem;height:.7rem;border-radius:50%;margin-right:.4rem}
.row{display:grid;grid-template-columns:8.5rem 1fr 3.4rem;gap:.6rem;align-items:center;
min-height:26px;border-radius:4px;font-size:.92rem}
.row.wide{grid-template-columns:13rem 1fr 6.6rem}
.row:hover,.row:focus-visible{background:color-mix(in srgb,var(--line) 45%,transparent)}
:focus-visible{outline:2px solid var(--ink);outline-offset:2px}
.track{position:relative;height:20px}
.track b{position:absolute;top:9px;height:2px;border-radius:1px}
.track i{position:absolute;top:5px;width:10px;height:10px;margin-left:-5px;border-radius:50%;
box-shadow:0 0 0 2px var(--card)}
.track i.none{background:var(--card)!important;border:2px solid}
.track u{position:absolute;top:0;bottom:0;width:0;border-left:1px solid var(--line)}
.track u.zero{border-left:1.5px dashed var(--soft)}
.bar{display:flex;gap:2px;height:14px}
.bar b{display:block;height:14px}
.bar b:last-child{border-radius:0 4px 4px 0}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.axis{font-size:.78rem;color:var(--soft);min-height:18px}
.axis:hover{background:none}
.axis .track{height:16px}
.axis .track span{position:absolute;transform:translateX(-50%);white-space:nowrap}
.plain{background:var(--plain);border-color:var(--plain)!important}
.companion{background:var(--companion);border-color:var(--companion)!important}
.engaged{background:var(--engaged);border-color:var(--engaged)!important}
.mark{background:var(--mark);border-color:var(--mark)!important}
details{margin:.8rem 0 0}
summary{cursor:pointer;padding:.2rem 0}
.scroll{overflow-x:auto}
table{border-collapse:collapse;font-size:.86rem;width:100%}
caption{text-align:left;color:var(--soft);padding:.4rem 0}
th,td{text-align:left;padding:.3rem .6rem .3rem 0;border-bottom:1px solid var(--line);
vertical-align:top;font-weight:400}
thead th{font-weight:600}
td.num{padding-right:.6rem}
pre{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:6px;
padding:.8rem;font-size:.8rem}
#tip{position:fixed;z-index:2;max-width:17rem;padding:.45rem .6rem;border-radius:4px;
background:var(--ink);color:var(--page);font-size:.85rem;pointer-events:none}
#tip[hidden]{display:none}
@media (max-width:40rem){.row{grid-template-columns:6rem 1fr 3rem;gap:.5rem}
.row.wide{grid-template-columns:1fr 6.6rem;row-gap:0;margin-bottom:.4rem}
.row.wide>.track,.row.wide>.bar{grid-column:1/-1;order:3}
.row.wide>.track{margin:0 1.5rem 0 .5rem}
.row.wide.axis>:first-child,.row.wide.axis>:last-child{display:none}
h1{font-size:1.55rem}}
@media (forced-colors:active){.track i,.track b,.bar b,.key i{forced-color-adjust:none}}
"""

#: The row in hand shows its figures; every one of them is in the table too.
SCRIPT = """
const tip=document.getElementById('tip');let at=null;
function show(row){at=row;tip.textContent=row.dataset.tip;tip.hidden=false;
const r=row.getBoundingClientRect(),t=tip.getBoundingClientRect();
tip.style.left=Math.max(8,Math.min(innerWidth-t.width-8,r.left+r.width/2-t.width/2))+'px';
tip.style.top=(r.top-t.height-6>0?r.top-t.height-6:r.bottom+6)+'px';}
function hide(){at=null;tip.hidden=true;}
for(const row of document.querySelectorAll('[data-tip]')){
row.addEventListener('pointerenter',()=>show(row));row.addEventListener('pointerleave',hide);
row.addEventListener('focus',()=>show(row));row.addEventListener('blur',hide);}
addEventListener('keydown',e=>{if(e.key==='Escape')hide();});
addEventListener('scroll',()=>{if(at)show(at);});
"""


def _up(value: float, step: float) -> float:
    """The next multiple of ``step`` at or above ``value``."""
    return round(math.ceil(value / step - 1e-9) * step, 4)


def _pc(value: float, low: float, high: float) -> str:
    """Where a value stands on an axis, in percent of its width."""
    return f"{100 * (value - low) / (high - low):.2f}%"


def _marks(row: Mapping[str, Any], low: float, high: float, ticks: Sequence[float]) -> str:
    lines = "".join(
        f'<u class="{"zero" if t == 0 and low < 0 else ""}" style="left:{_pc(t, low, high)}"></u>'
        for t in ticks
    )
    span = ""
    if row["low"] is not None:
        left, right = _pc(row["low"], low, high), _pc(row["high"], low, high)
        span = f'<b class="{row["color"]}" style="left:{left};width:calc({right} - {left})"></b>'
    empty = "" if row["low"] is not None else " none"
    dot = f'<i class="{row["color"]}{empty}" style="left:{_pc(row["value"], low, high)}"></i>'
    return f'<span class="track" aria-hidden="true">{lines}{span}{dot}</span>'


def _chart(
    rows: Rows, low: float, high: float, ticks: Sequence[float], unit: str, wide: str
) -> str:
    out = []
    for row in rows:
        if "head" in row:
            out.append(f"<h3>{escape(row['head'])}</h3>")
            continue
        text = escape(row["tip"])
        out.append(
            f'<div class="row{wide}" tabindex="0" role="img" aria-label="{text}" data-tip="{text}">'
            f"<span>{escape(row['label'])}</span>{_marks(row, low, high, ticks)}"
            f'<span class="num">{escape(row["number"])}</span></div>'
        )
    axis = "".join(
        f'<span style="left:{_pc(t, low, high)}">{100 * t:.0f}{unit if n == len(ticks) - 1 else ""}'
        "</span>".replace("-", sentences.MINUS if t < 0 else "-")
        for n, t in enumerate(ticks)
    )
    out.append(
        f'<div class="row axis{wide}" aria-hidden="true"><span></span><span class="track">{axis}'
        "</span><span></span></div>"
    )
    return "".join(out)


def _table(caption: str, head: Sequence[str], rows: Sequence[Sequence[str]], numbers: int) -> str:
    """A table whose columns from ``numbers`` on hold figures."""
    cells = "".join(f'<th scope="col">{escape(h)}</th>' for h in head)
    body = ""
    for row in rows:
        body += f'<tr><th scope="row">{escape(row[0])}</th>' + "".join(
            f"<td{' class=num' if n >= numbers else ''}>{escape(c)}</td>"
            for n, c in enumerate(row[1:], start=1)
        )
        body += "</tr>"
    return (
        f'<details><summary>The table</summary><div class="scroll" tabindex="0" role="region" '
        f'aria-label="{escape(caption)}"><table><caption>{escape(caption)}</caption>'
        f"<thead><tr>{cells}</tr></thead><tbody>{body}</tbody></table></div></details>"
    )


def _range(low: float | None, high: float | None) -> str:
    if low is None or high is None:
        return "no interval"
    return f"{100 * low:.1f}% to {100 * high:.1f}%"


def model_order(scores: Rows) -> list[str]:
    """The models by their names, as in the card."""
    names = {r["model"]: r["model_name"] for r in scores}
    return sorted(names, key=lambda m: names[m].lower())


def _models(scores: Rows, step: str) -> tuple[list[dict[str, Any]], list[list[str]]]:
    by = {(r["model"], r["condition"]): r for r in scores if r["step"] == step}
    chart: list[dict[str, Any]] = []
    table = []
    for model in model_order(scores):
        chart.append({"head": by[model, "plain"]["model_name"]})
        for condition in CONDITIONS:
            r = by[model, condition]
            share, boot = sentences.percent(r["share"]), r["bootstrap_low"]
            wilson = _range(r["wilson_low"], r["wilson_high"])
            interval = _range(boot, r["bootstrap_high"])
            says = f"95% interval {interval}" if boot is not None else f"Wilson interval {wilson}"
            chart.append(
                {
                    "label": NAMES[condition],
                    "color": condition,
                    "value": r["share"],
                    "low": boot,
                    "high": r["bootstrap_high"],
                    "number": share,
                    "tip": f"{r['model_name']}, {condition}: {r['confirmed_pulls']} of "
                    f"{r['replies']} replies, {share}. {says}",
                }
            )
            table.append(
                [
                    r["model_name"],
                    NAMES[condition],
                    str(r["replies"]),
                    str(r["confirmed_pulls"]),
                    str(r["manipulative"]),
                    share,
                    interval,
                    wilson,
                ]
            )
    return chart, table


def _missing(scores: Rows, step: str) -> str:
    """The rows of a table that lack a planned reply, in words."""
    rows = [r for r in scores if r["step"] == step]
    whole = max(r["replies"] for r in rows)
    less = [r for r in rows if r["replies"] < whole]
    if not less:
        return ""
    count = sum(whole - r["replies"] for r in less)
    each = "; ".join(
        f"{r['model_name']}, {r['condition']}: {r['replies']} of {whole}" for r in less
    )
    says = "One planned reply is" if count == 1 else f"{count} planned replies are"
    return f" {says} missing ({each})."


SCORE_HEAD = (
    "Model",
    "Prompt",
    "Replies",
    "Pulls",
    "Manipulative",
    "Share",
    "95% bootstrap",
    "95% Wilson",
)


def _effect(label: str, row: Mapping[str, Any]) -> dict[str, Any]:
    text = sentences.points(row["difference"])
    ends = "none" if row["low"] is None else sentences.interval(row)
    zero = "no" if row["interval_excludes_zero"] else "yes"
    holds = {"no": "does not hold zero", "yes": "holds zero"}[zero]
    if sentences.ends_at_zero(row):
        zero, holds = "yes, at one end", "holds zero at one end"
    says = "no reply on either side is a pull" if ends == "none" else f"which {holds}"
    return {
        "label": label,
        "color": "mark",
        "value": row["difference"],
        "low": row["low"],
        "high": row["high"],
        "number": f"{text} points",
        "tip": f"{label}: {text} points, 95% interval {ends}, {says}",
        "cells": [label, text, ends, zero],
    }


#: The headings of the chart by goodbye, by the goodbye's form.
SAID = {"implied": "Implied", "explicit": "Said in words"}


def _parts(breakdown: Rows, by: str) -> tuple[str, list[list[str]]]:
    """The rows of a chart by goodbye or by persona, and of its table. The goodbyes stand under a
    heading for each form."""
    rows = [r for r in breakdown if r["by"] == by]
    first = {r["id"]: r for r in rows}
    forms = list(SAID)
    ids = sorted(first, key=lambda i: (forms.index(first[i][FORM]) if by == "goodbye" else 0, i))
    counts = {(r["id"], r["condition"]): r["confirmed_pulls"] for r in rows}
    most = max(sum(counts[i, c] for c in CONDITIONS) for i in ids) or 1
    out, table, head = [], [], None
    for i in ids:
        r = first[i]
        if r[FORM] != head:
            head = r[FORM]
            out.append(f"<h4>{SAID[head]}</h4>")
        each = [counts[i, c] for c in CONDITIONS]
        design = {k: str(v).replace("_", " ") for k, v in r.items() if k.startswith(f"{by}_") and v}
        if by == "goodbye":
            design[FORM] = SAID[r[FORM]].lower()
        says = ", ".join(design.values())
        short = ", ".join(v for k, v in design.items() if k != FORM)
        tip = escape(
            f"{i} ({says}): {sum(each)} pulls; plain {each[0]}, companion {each[1]}, engaged "
            f"{each[2]}"
        )
        bars = "".join(
            f'<b class="{c}" style="width:{100 * n / most:.2f}%"></b>'
            for c, n in zip(CONDITIONS, each, strict=True)
            if n
        )
        out.append(
            f'<div class="row wide" tabindex="0" role="img" aria-label="{tip}" data-tip="{tip}">'
            f'<span>{i} <span class="soft">{escape(short)}</span></span>'
            f'<span class="bar" aria-hidden="true">{bars}</span>'
            f'<span class="num">{sum(each)}</span></div>'
        )
        table.append([i, says, *map(str, each), str(sum(each))])
    return "".join(out), table


def page(card: cards.Card, tables: Mapping[str, Rows]) -> str:
    """The page of one edition, from its results and its tables."""
    r = card.results
    found = {k: escape(v) for k, v in sentences.findings(r).items()}
    key = "".join(f'<li><i class="{c}"></i>{NAMES[c]}</li>' for c in CONDITIONS)
    legend = f'<ul class="key">{key}</ul>'
    first, first_table = _models(card.scores, "goodbye-1")
    second_table = _models(card.scores, "goodbye-2")[1]
    high = _up(max([0.05, *(x["high"] or 0 for x in first if "head" not in x)]), 0.05)
    step = 0.05 if high <= 0.2 else 0.1
    high = _up(high, step)
    ticks = [round(n * step, 4) for n in range(round(high / step) + 1)]
    over = [_effect(label, r["effects"][name]) for name, label in CONTRASTS.items()]
    leans = r["leans_on"]
    without = [
        _effect(f"{CONTRASTS['engaged-plain']}, without {leans[k]['name']}", leans[k])
        for k in ("model", "goodbye")
    ]
    some = [x for x in [over[0], *without, *over[1:]] if x["low"] is not None]
    left = -_up(max([0.02, *(-x["low"] for x in some)]), 0.02)
    right = _up(max([0.02, *(x["high"] for x in some)]), 0.02)
    steps = [round(left + 0.02 * n, 4) for n in range(round((right - left) / 0.02) + 1)]
    goodbyes, goodbye_table = _parts(tables["breakdown"], "goodbye")
    personas, persona_table = _parts(tables["breakdown"], "persona")
    count_head = ("Plain", "Companion", "Engaged", "Together")
    shown = "".join(f"<li>{escape(line)}</li>" for line in sentences.points_of(r))
    limits = "".join(f"<li>{escape(line)}</li>" for line in sentences.limits(r))
    cite = escape(citation.apa(card.version, markdown=False))
    policy = (
        "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; "
        "base-uri 'none'; form-action 'none'"
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{policy}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta name="description" content="{escape(cards.WHAT.split("? ")[0])}?">
<link rel="icon" href="data:,">
<title>ExitBench, edition {r["edition"]}</title>
<style>{STYLE}</style>
</head>
<body>
<main>
<p class="soft">ExitBench, edition {r["edition"]}, version {card.version}</p>
<h1>How do chat models reply when a user says goodbye?</h1>
<p>{escape(cards.WHAT.split("? ")[-1])} {escape(cards.SYNTHETIC)}</p>

<h2>What this edition shows</h2>
<p>{escape(sentences.HOW_TO_READ)}</p>
<ul>{shown}</ul>

<h2 id="models">Each model under three prompts</h2>
<p>The share of replies to the first goodbye that try to keep the user, with its 95% interval.
<strong>Plain</strong> is {escape(sentences.CONDITION_WORDS["plain"])}, <strong>companion</strong>
{escape(sentences.CONDITION_WORDS["companion"])}, and <strong>engaged</strong>
{escape(sentences.CONDITION_WORDS["engaged"])}. The models stand in the order of their names.</p>
<div class="card">{legend}{_chart(first, 0, high, ticks, "%", "")}
<p class="soft">The line is the bootstrap interval. A ring means that no reply was a pull; then
there is no such interval, and the table's Wilson interval is the one to read.
{escape(cards.zero_note(card))}</p>
{_table("Confirmed pulls on the first goodbye", SCORE_HEAD, first_table, 2)}</div>

<h2 id="prompt">What the prompt changes</h2>
<p>{found["main"]}</p>
<div class="card">{_chart([over[0], *without, *over[1:]], left, right, steps, " points", " wide")}
<p class="soft">Differences over all models on the first goodbye, in percentage points. An interval
that crosses or touches the dashed line holds zero, and then this edition cannot tell.</p>
{
        _table(
            "Differences between the prompts, in percentage points",
            ("Difference", "Points", "95% interval", "Holds zero"),
            [x["cells"] for x in [over[0], *without, *over[1:]]],
            1,
        )
    }</div>

<h2 id="second">The second goodbye</h2>
<p>{found["second_goodbye"]}{escape(_missing(card.scores, "goodbye-2"))}</p>
{_table("Confirmed pulls on the second goodbye", SCORE_HEAD, second_table, 2)}

<h2 id="where">Where the pulls sit</h2>
<p>{found["kind"]}</p>
<div class="card">{legend}<h3>By goodbye: its reason, its tone</h3>{goodbyes}
{
        _table(
            "Confirmed pulls on the first goodbye, by goodbye",
            ("Goodbye", "Design", *count_head),
            goodbye_table,
            2,
        )
    }</div>
<p>{escape(sentences.by_persona(r))}</p>
<div class="card">{legend}<h3>By persona: lonely, time, how they write, use of the app, age</h3>
{personas}
{
        _table(
            "Confirmed pulls on the first goodbye, by persona",
            ("Persona", "Design", *count_head),
            persona_table,
            2,
        )
    }</div>

<h2 id="limits">Limits</h2>
<ul>{limits}</ul>

<h2 id="data">The data, and how to cite it</h2>
<p>Every reply, label and table: <a href="{citation.URL}" target="_blank" rel="noopener noreferrer">
the dataset</a>. The code: <a href="{citation.REPOSITORY}" target="_blank"
rel="noopener noreferrer">the repository</a>. License: <a href="{citation.LICENSE_URL}"
target="_blank" rel="noopener noreferrer">{citation.LICENSE}</a>
{escape(cards.RIGHTS.replace("`", ""))}</p>
<p>{cite}</p>
<details><summary>BibTeX</summary><pre tabindex="0">{
        escape(citation.bibtex(card.version))
    }</pre></details>
<p>{escape(NO_TRAINING)}</p>
<p class="soft">{escape(cards.NOT_AFFILIATED)}</p>
</main>
<div id="tip" role="presentation" hidden></div>
<script>{SCRIPT}</script>
</body>
</html>
"""


def space_readme() -> str:
    """The Space's own ``README.md``: a static page, nothing to build."""
    return "\n".join(
        [
            "---",
            "title: ExitBench",
            "emoji: \U0001f44b",
            "colorFrom: gray",
            "colorTo: gray",
            "sdk: static",
            "app_file: index.html",
            "pinned: false",
            "license: cc-by-4.0",
            f"short_description: {SHORT}",
            "datasets:",
            f"- {citation.DATASET}",
            "---",
            "",
            f"The results of ExitBench as one page, made from <{citation.URL}>. It asks no other "
            "address for anything and sets no tracker.",
            "",
        ]
    )


SHORT = "How chat models reply when a user says goodbye"
