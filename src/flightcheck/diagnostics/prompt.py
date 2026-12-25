"""Prompt and request construction for ``explain`` (plan §19.5, ADR-031, ADR-039).

BharatCode: the request goes through providers' ``ResponsesRequest`` (fields ``text_format`` and
``reasoning_effort``); the adapter serialises them as ``text.format`` and ``reasoning``.
``preview_payload`` mirrors ``BharatCodeAdapter.responses_payload`` for ``--dry-run``, which
must not need an API key; a test keeps the two identical.

Groq (G5): ``POST /chat/completions`` through a ``ChatRequest`` with a system message (the
instructions) and a user message (the input document), ``response_format`` strict JSON schema,
``max_completion_tokens`` and, where the catalogue documents it, ``reasoning_effort: "low"`` with
``include_reasoning: false`` (contract §3). ``preview_chat_payload`` mirrors
``GroqAdapter.chat_payload``; a test keeps them identical too.

The checked contract (``Group.contract``) and the explaining backend are separate: a BharatCode
report explained by Groq still gets BharatCode's excerpts. The instructions name the contract
the excerpts come from.
"""

from __future__ import annotations

import json
from typing import Any

from flightcheck.core.config import GROQ_MODELS
from flightcheck.diagnostics.context import ContextLevel, Group
from flightcheck.diagnostics.contract_excerpts import excerpt_for
from flightcheck.diagnostics.sanitize import Sanitizer
from flightcheck.diagnostics.schema import response_format, text_format
from flightcheck.providers.base import ChatRequest, ResponsesRequest
from flightcheck.providers.groq import clamp_budget

INSTRUCTIONS = """\
You are FlightCheck's diagnostic explainer. A deterministic analysis tool has already produced \
the findings below. You must NOT decide whether a finding is valid and must NOT invent API \
behaviour. Use only the BharatCode contract excerpts provided; excerpts labelled [UNVERIFIED] \
are not confirmed behaviour and must be described as unconfirmed. For each finding group: \
explain the root cause, the practical impact, and the smallest fix. If the evidence is \
insufficient, say so in "caveats". Only propose a code patch when a snippet is provided, and \
only by quoting the snippet's original lines exactly. Respond with JSON matching the schema."""

_CONTRACT_PHRASE = "the BharatCode contract excerpts provided"
_CONTRACT_PHRASES = {
    "bharatcode": _CONTRACT_PHRASE,
    "groq": "the Groq contract excerpts provided",
    "mixed": "the provider contract excerpts provided (each names its contract)",
}

# Without text.format (prompt-only mode) the schema has to be spelled out in the prompt.
PROMPT_ONLY_SUFFIX = """

Respond with one JSON object and nothing else (no Markdown, no code fences), shaped exactly \
like this; use only rule_id and finding_id values from the input:
{"explanations": [{"rule_id": "...", "finding_ids": ["..."], "summary": "≤600 chars", \
"root_cause": "≤1200 chars", "impact": "≤800 chars", "fix_steps": ["≤6 items"], \
"patch": null, "caveats": ["≤5 items"], "model_stated_confidence": "low|medium|high"}]}
"patch" may instead be {"path": "...", "original_snippet": "...", "proposed_snippet": "..."} \
only when a snippet was provided for that path."""

# Groq only (ADR-039). The limits are AIExplanation's; a test keeps them equal.
GROQ_LIMITS = """

Keep within these limits: summary 600 characters, root_cause 1200, impact 800; at most 6 \
fix_steps and 5 caveats. Write in plain, short sentences."""
GROQ_NO_PATCH = """ No code snippet is provided, so do not propose a code patch."""

PROVIDER = "bharatcode"
GROQ_REASONING_EFFORT = "low"  # contract §3 (M4: GPT-OSS accepts low, medium, high)

__all__ = [
    "GROQ_REASONING_EFFORT",
    "INSTRUCTIONS",
    "PROMPT_ONLY_SUFFIX",
    "build_groq_request",
    "build_input",
    "build_request",
    "contract_of",
    "instructions_for",
    "preview_chat_payload",
    "preview_payload",
]


def contract_of(groups: list[Group]) -> str:
    """``bharatcode``, ``groq`` or ``mixed``: the contracts the groups' excerpts come from."""
    contracts = {group.contract for group in groups}
    if len(contracts) > 1:
        return "mixed"
    return contracts.pop() if contracts else PROVIDER


def instructions_for(contract: str, *, structured: bool = True) -> str:
    """The instructions naming ``contract``'s excerpts. For ``bharatcode`` this is exactly
    :data:`INSTRUCTIONS` (unchanged since Phase 8)."""
    text = INSTRUCTIONS.replace(_CONTRACT_PHRASE, _CONTRACT_PHRASES.get(contract, _CONTRACT_PHRASE))
    return text if structured else text + PROMPT_ONLY_SUFFIX


def build_input(groups: list[Group], level: ContextLevel, sanitizer: Sanitizer) -> str:
    """The ``input`` text: one sanitised JSON document (§19.5 "[input]"). ``provider`` names
    the checked contract (``bharatcode``, ``groq`` or ``mixed``); each group's excerpt comes
    from its own contract."""
    excerpts: dict[str, str] = {}
    for group in groups:
        text = excerpt_for(group.rule_id, group.contract)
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


def build_request(
    input_text: str,
    *,
    model: str,
    max_output_tokens: int,
    reasoning_none: bool,
    structured: bool = True,
    contract: str = PROVIDER,
) -> ResponsesRequest:
    """BharatCode: ``POST /responses`` with ``store=false``; ``text.format`` only when
    ``structured``."""
    return ResponsesRequest(
        model=model,
        input=input_text,
        instructions=instructions_for(contract, structured=structured),
        text_format=text_format() if structured else None,
        max_output_tokens=max_output_tokens,
        reasoning_effort="none" if reasoning_none else None,
        store=False,
    )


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
    contract: str = PROVIDER,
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


def preview_payload(req: ResponsesRequest) -> dict[str, Any]:
    """The JSON body the BharatCode adapter would send for ``req`` (no key needed)."""
    payload: dict[str, Any] = {"model": req.model, "input": req.input}
    if req.instructions is not None:
        payload["instructions"] = req.instructions
    if req.text_format is not None:
        payload["text"] = {"format": req.text_format}
    if req.max_output_tokens is not None:
        payload["max_output_tokens"] = req.max_output_tokens
    if req.reasoning_effort is not None:
        payload["reasoning"] = {"effort": req.reasoning_effort}
    payload["store"] = req.store
    return payload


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
