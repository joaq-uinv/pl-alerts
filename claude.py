"""Calls to the Claude API, with a monthly spending cap."""
from datetime import datetime, timezone

import anthropic

from names import Rejected

MODEL = "claude-opus-5-6"
# US dollars per million tokens for MODEL.
PRICES = {"input_tokens": 4.0, "output_tokens": 20.0,
          "cache_creation_input_tokens": 5.0, "cache_read_input_tokens": 0.2}
MAX_STEPS = 8

# If the model declines a request, the API retries it on another one by itself.
OPTIONS = {"model": MODEL, "max_tokens": 16000, "output_config": {"effort": "medium"},
           "betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}


class Budget:
    """Adds up what the calls cost in `state["spend"]`, and stops at the monthly limit."""

    def __init__(self, state, limit):
        month = f"{datetime.now(timezone.utc):%Y-%m}"
        if state.get("spend", {}).get("month") != month:
            state["spend"] = {"month": month, "usd": 0.0}
        self.spend, self.limit = state["spend"], limit

    def check(self):
        if self.spend["usd"] >= self.limit:
            raise Rejected(f"Llegaste al tope de US$ {self.limit} de este mes. Podés subirlo en "
                           "config.json. /consejo sigue funcionando, no gasta.")

    def add(self, usage):
        cost = sum(price * (getattr(usage, kind) or 0) for kind, price in PRICES.items()) / 1e6
        self.spend["usd"] = round(self.spend["usd"] + cost, 4)


def extract(system, content, shape, budget):
    """One answer in the given pydantic shape."""
    budget.check()
    response = anthropic.Anthropic().beta.messages.parse(
        system=system, messages=[{"role": "user", "content": content}],
        output_format=shape, **OPTIONS)
    budget.add(response.usage)
    if response.stop_reason != "end_turn" or response.parsed_output is None:
        raise Rejected("No pude leer la captura. Probá de nuevo o con otra imagen.")
    return response.parsed_output


def converse(system, messages, tools, budget):
    """The final text of an answer, after using the tools it needs."""
    budget.check()
    runner = anthropic.Anthropic().beta.messages.tool_runner(
        system=system, messages=messages, tools=tools, max_iterations=MAX_STEPS,
        cache_control={"type": "ephemeral"}, **OPTIONS)
    last = None
    for last in runner:
        budget.add(last.usage)
    text = "\n".join(b.text for b in last.content if b.type == "text").strip()
    if last.stop_reason != "end_turn" or not text:
        raise Rejected("No llegué a una respuesta. Probá con una pregunta más concreta.")
    return text
