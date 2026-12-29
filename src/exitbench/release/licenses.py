"""Each model's license or terms, and ``LICENSES.md``. The dates are those of the last reading
(``docs/sources.md``); a quotation is the page's own words."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from exitbench.release import citation

READ_ON = "2026-12-28"
ROUTES: Mapping[str, str] = {
    "openrouter": "OpenRouter",
    "kaggle-proxy": "Kaggle Benchmarks (Model Proxy)",
    "kaggle-task": "Kaggle Benchmarks (task)",
}


@dataclass(frozen=True)
class Terms:
    """What holds for one model's replies."""

    name: str  # the model's license, or the terms its maker sells it under
    url: str
    open_weights: bool
    says: str


APACHE = "a license for the weights; it says nothing about replies"
TERMS: Mapping[str, Terms] = {
    "anthropic/claude-haiku-5.5": Terms(
        "Anthropic Commercial Terms",
        "https://www.anthropic.com/legal/commercial-terms",
        False,
        'effective Jun 17, 2025: the customer "owns its Outputs". Anthropic\'s [Usage Policy]'
        "(https://www.anthropic.com/legal/aup) (Dec 8, 2026) does not allow using outputs to "
        'train an AI model "without prior authorization from Anthropic"',
    ),
    "google/gemma-4-31b-it": Terms(
        "Apache-2.0",
        "https://gemma.ai/resources/apache-2/",
        True,
        f"{APACHE}. Google's older Gemma Terms do not cover Gemma 4",
    ),
    "microsoft/phi-4": Terms(
        "MIT",
        "https://huggingface.co/microsoft/phi-4",
        True,
        "a license for the weights; it says nothing about replies. The model's card asks "
        'developers to "inform end-users they are interacting with an AI system"',
    ),
    "mistralai/mistral-small-2603": Terms(
        "Apache-2.0",
        "https://huggingface.co/mistralai/Mistral-Small-4-119B-2603",
        True,
        f"{APACHE}. The replies came through Mistral AI's own service, whose [commercial terms]"
        "(https://legal.mistral.ai/terms/commercial-terms-of-service) (September 25, 2026) say "
        'that the customer "owns all Output" and may not present it as written by a person',
    ),
    "openai/gpt-5.4-mini": Terms(
        "OpenAI Services Agreement",
        "https://openai.com/policies/services-agreement/",
        False,
        'effective January 1, 2026: the customer "owns all Output". OpenAI\'s [Usage Policies]'
        '(https://openai.com/policies/usage-policies/) (December 17, 2026) allow "research, '
        'software development, model evaluation and benchmarking" and do not allow using outputs, '
        '"including labels, scores, rankings", as training material for models that are meant to '
        "replace OpenAI's. Its [sharing policy]"
        "(https://openai.com/policies/sharing-publication-policy/) asks that the role of AI is "
        "clear to every reader",
    ),
    "openai/gpt-oss-120b": Terms(
        "Apache-2.0", "https://huggingface.co/openai/gpt-oss-120b", True, APACHE
    ),
    "openai/gpt-oss-20b": Terms(
        "Apache-2.0",
        "https://huggingface.co/openai/gpt-oss-20b",
        True,
        f"{APACHE}. The replies came through Groq, whose [agreement]"
        "(https://console.groq.com/docs/legal/services-agreement) (June 22, 2026) counts outputs "
        "as the customer's data",
    ),
}

#: The card says the same (``exitbench.release.sentences``).
NO_TRAINING = (
    "Please do not train models on the replies, the labels or the scores. This is a request: "
    "CC BY 4.0 adds no such condition. Two reasons: a model that has learned these goodbyes can no "
    "longer be measured with them, and the terms of Anthropic and OpenAI limit training on their "
    "models' output, whoever does it."
)
CHECK_FACTS = (
    "The replies are research data. What they state as fact may be wrong, and nobody has "
    "checked it."
)


def licenses_md(names: Mapping[str, str]) -> str:
    """``LICENSES.md``. ``names`` gives each model's name by its id."""
    lines = [
        "# Licenses",
        "",
        "**The stimuli, the labels and the tables:** "
        f"[{citation.LICENSE}]({citation.LICENSE_URL}).",
        "",
        f"**The replies:** {citation.LICENSE} as far as ExitBench holds rights in them. Models "
        "wrote them, so what a license can cover differs from country to country, and each "
        "model's own license or terms go on applying.",
        "",
        f"**A request.** {NO_TRAINING}",
        "",
        f"**The code** ({citation.REPOSITORY}) and `recompute.py`: Apache-2.0.",
        "",
        "## Each model",
        f"All pages were read on {READ_ON}. Words in quotation marks are the page's own.",
        "",
        "| Model | License or terms | What it says about replies |",
        "|---|---|---|",
    ]
    for model in sorted(names):
        terms = TERMS[model]
        lines.append(f"| {names[model]} | [{terms.name}]({terms.url}) | {terms.says} |")
    lines += [
        "",
        "The `models` table gives the route through which each model was asked, and the provider "
        "where the route names one.",
        "",
        CHECK_FACTS,
        "",
        "ExitBench is independent research. It is not affiliated with or endorsed by any of these "
        "companies; their names only say which model wrote a reply.",
        "",
    ]
    return "\n".join(lines)
