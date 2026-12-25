"""Prompt and request construction for ``explain`` (plan §19.5, ADR-031, ADR-039).

``POST /chat/completions`` on Groq through a ``ChatRequest`` with a system message (the
instructions) and a user message (the input document), ``response_format`` strict JSON schema,
``max_completion_tokens`` and, where the catalogue documents it, ``reasoning_effort: "low"`` with
``include_reasoning: false`` (contract §3). ``preview_chat_payload`` mirrors
``GroqAdapter.chat_payload`` for ``--dry-run``, which must not need an API key; a test keeps the
two identical.

The checked contract (``Group.contract``) and the explaining backend are separate: findings
that are not about Groq (``none``) are explained by Groq without Groq's contract excerpts, and the
instructions say so.
"""

from __future__ import annotations

import json
from typing import Any

from flightcheck.core.config import GROQ_MODELS
from flightcheck.diagnostics.context import ContextLevel, Group
from flightcheck.diagnostics.contract_excerpts import excerpt_for
from flightcheck.diagnostics.sanitize import Sanitizer
from flightcheck.diagnostics.schema import response_format
from flightcheck.providers.base import ChatRequest
from flightcheck.providers.groq import clamp_budget

INSTRUCTIONS = """\
You are FlightCheck's diagnostic explainer. A deterministic analysis tool has already produced \
the findings below. You must NOT decide whether a finding is valid and must NOT invent API \
behaviour. Use only the Groq contract excerpts provided; excerpts labelled [UNVERIFIED] \
are not confirmed behaviour and must be described as unconfirmed. For each finding group: \
explain the root cause, the practical impact, and the smallest fix. If the evidence is \
insufficient, say so in "caveats". Only propose a code patch when a snippet is provided, and \
only by quoting the snippet's original lines exactly. Respond with JSON matching the schema."""

_CONTRACT_PHRASE = "Use only the Groq contract excerpts provided"
_CONTRACT_PHRASES = {
    "groq": _CONTRACT_PHRASE,
    "none": "No provider contract is provided, so use only the findings themselves and never "
    "attribute a rule to a provider; any contract excerpts",
    "mixed": "Use only the Groq contract excerpts provided, and only for the groups that have "
    "one (the others are not about Groq)",
}

# Without response_format (prompt-only mode) the schema has to be spelled out in the prompt.
PROMPT_ONLY_SUFFIX = """

Respond with one JSON object and nothing else (no Markdown, no code fences), shaped exactly \
like this; use only rule_id and finding_id values from the input:
{"explanations": [{"rule_id": "...", "finding_ids": ["..."], "summary": "≤600 chars", \
"root_cause": "≤1200 chars", "impact": "≤800 chars", "fix_steps": ["≤6 items"], \
"patch": null, "caveats": ["≤5 items"], "model_stated_confidence": "low|medium|high"}]}
"patch" may instead be {"path": "...", "original_snippet": "...", "proposed_snippet": "..."} \
only when a snippet was provided for that path."""

# ADR-039. The limits are AIExplanation's; a test keeps them equal.
GROQ_LIMITS = """

Keep within these limits: summary 600 characters, root_cause 1200, impact 800; at most 6 \
fix_steps and 5 caveats. Write in plain, short sentences."""
GROQ_NO_PATCH = """ No code snippet is provided, so do not propose a code patch."""

GROQ_REASONING_EFFORT = "low"  # contract §3 (M4: GPT-OSS accepts low, medium, high)

__all__ = [
    "GROQ_REASONING_EFFORT",
    "INSTRUCTIONS",
    "PROMPT_ONLY_SUFFIX",
    "build_groq_request",
    "build_input",
    "contract_of",
    "instructions_for",
    "preview_chat_payload",
]


def contract_of(groups: list[Group]) -> str:
    """``groq``, ``none`` or ``mixed``: the contracts the groups' excerpts come from."""
    contracts = {group.contract for group in groups}
    if len(contracts) > 1:
        return "mixed"
    return contracts.pop() if contracts else "none"


def instructions_for(contract: str, *, structured: bool = True) -> str:
    """The instructions for groups checked against ``contract`` (:func:`contract_of`). For
    ``groq`` this is exactly :data:`INSTRUCTIONS`."""
    text = INSTRUCTIONS.replace(_CONTRACT_PHRASE, _CONTRACT_PHRASES[contract])
    return text if structured else text + PROMPT_ONLY_SUFFIX


def build_input(groups: list[Group], level: ContextLevel, sanitizer: Sanitizer) -> str:
    """The ``input`` text: one sanitised JSON document (§19.5 "[input]"). ``provider`` names
    the checked contract (``groq``, ``none`` or ``mixed``); only Groq groups get an excerpt."""
    excerpts: dict[str, str] = {}
    for group in groups:
        text = excerpt_for(group.rule_id) if group.contract == "groq" else None
        if text is not None:
            excerpts[group.rule_id] = text
    document = {
        "provider": contract_of(groups),
        "context_level": level,
        "contract_excerpts": excerpts,
        "groups": [group.to_prompt() for group in groups],
    }
    sanitised = sanitizer.obj(document)
    # Snippets may exceed the generic string cap (§19.3 limits apply instead, ADR-031): put
    # them back after sanitising everything else, already redacted by context.select.
    for out_group, group in zip(sanitised["groups"], groups, strict=True):
        for out_instance, instance in zip(out_group["instances"], group.instances, strict=True):
            if instance.snippet is not None:
                out_instance["snippet"] = instance.snippet
    return json.dumps(sanitised, ensure_ascii=False, indent=1)


def groq_reasoning_effort(model: str) -> str | None:
    """``low`` when the catalogue documents it for ``model`` (M4); otherwise ``None``, so no
    reasoning field is sent to a model whose reasoning support is undocumented."""
    facts = GROQ_MODELS.get(model)
    efforts = facts.reasoning_efforts if facts else None
    return GROQ_REASONING_EFFORT if efforts and GROQ_REASONING_EFFORT in efforts else None


def build_groq_request(
    input_text: str,
    *,
    model: str,
    max_completion_tokens: int,
    minimal_reasoning: bool,
    structured: bool = True,
    contract: str = "groq",
    patch: bool = True,
) -> ChatRequest:
    """Groq: ``POST /chat/completions`` (contract §3). ``response_format`` (strict JSON
    schema) only when ``structured``; never ``stream`` or ``tools`` (S5, T9). ``patch``: a
    snippet was sent, so a code patch may be proposed."""
    extra: dict[str, Any] = {}
    if structured:
        extra["response_format"] = response_format(patch=patch)
    effort = groq_reasoning_effort(model) if minimal_reasoning else None
    if effort is not None:
        extra["include_reasoning"] = False  # M5: no reasoning text in the answer
    instructions = instructions_for(contract, structured=structured) + GROQ_LIMITS
    if not patch:
        instructions += GROQ_NO_PATCH
    return ChatRequest(
        model=model,
        messages=[
            {"role": "system", "content": instructions},
            {"role": "user", "content": input_text},
        ],
        max_tokens=max_completion_tokens,  # sent as max_completion_tokens (C6)
        reasoning_effort=effort,
        extra_body=extra,
    )


def preview_chat_payload(req: ChatRequest) -> dict[str, Any]:
    """The JSON body the Groq adapter would send for ``req`` (no key needed)."""
    payload: dict[str, Any] = {**req.extra_body, "model": req.model, "messages": req.messages}
    if req.tools is not None:
        payload["tools"] = req.tools
    if req.tool_choice is not None:
        payload["tool_choice"] = req.tool_choice
    if req.max_tokens is not None:
        payload.pop("max_tokens", None)
        payload["max_completion_tokens"] = req.max_tokens
    for field in ("max_completion_tokens", "max_tokens"):
        if field in payload:
            payload[field] = clamp_budget(req.model, field, payload[field])
    if req.reasoning_effort is not None:
        payload["reasoning_effort"] = req.reasoning_effort
    payload.pop("stream", None)
    return payload
