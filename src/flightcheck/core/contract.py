"""Groq's request contract, shared by the mock, the provider adapter and the runtime checks (pure).

The mock answers these with HTTP 400 (ADR-014, ADR-038); the adapter refuses them locally before
any network call. Both use this one implementation so they cannot drift apart (ADR-028).

:func:`groq_chat_contract_violations` and :func:`groq_responses_contract_violations` list what
docs/GROQ_CONTRACT.md documents as a 400 (rows C2, C4, M4, S8: ``status_documented=True``) and
what Groq lists as not supported and was seen to answer with a 400 in the live check (rows C5,
R4, R5: ``status_documented=False``, observed once, ADR-039). Not enforced, because Groq accepted
them live: ``messages[].name`` (C2, C3), ``truncation`` (R7), ``background`` (R8),
``safety_identifier`` and ``prompt_cache_key`` (R4).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from flightcheck.core.config import GROQ_MODELS

# docs/GROQ_CONTRACT.md, read 18 Nov 2026.
GROQ_REJECTED_CHAT_PARAMS = ("logprobs", "logit_bias", "top_logprobs")  # C2: 400 if supplied
# R4: listed as "not supported yet" on /responses. Live (observed once): the first two are
# rejected with 400, the other two are accepted.
GROQ_REJECTED_RESPONSES_PARAMS = ("include", "prompt")
GROQ_ACCEPTED_RESPONSES_PARAMS = ("safety_identifier", "prompt_cache_key")
GROQ_BUILTIN_TOOL_TYPES = frozenset({"browser_search", "code_interpreter"})  # R9, T8
GROQ_DOCUMENTED_TOOL_TYPES = frozenset({"function", "mcp"}) | GROQ_BUILTIN_TOOL_TYPES  # R9, T8


@dataclass(frozen=True)
class Violation:
    field: str
    code: str  # FlightCheck's own label; Groq documents no error codes
    message: str
    # False: the provider documents the feature as unsupported but not what happens when it is
    # sent; the 400 was observed once in the live check (Groq rows C5, R4, R5) and whoever
    # answers with it must say so.
    status_documented: bool = True


def _supplied(value: Any) -> bool:
    """A parameter counts as supplied unless it is absent, null or false (the FC-GQ-007
    reading of C2: ``logprobs=False`` asks for nothing)."""
    return value is not None and value is not False


def _int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def groq_reasoning_violation(model: Any, effort: Any) -> Violation | None:
    """M4: a ``reasoning_effort`` outside the model's documented set is a 400. Judged only for
    catalogue models that document their values (``GroqModelFacts.reasoning_efforts``)."""
    if not isinstance(model, str) or not isinstance(effort, str):
        return None
    facts = GROQ_MODELS.get(model)
    if facts is None or facts.reasoning_efforts is None or effort in facts.reasoning_efforts:
        return None
    allowed = ", ".join(sorted(facts.reasoning_efforts))
    return Violation(
        "reasoning_effort",
        "invalid_reasoning_effort",
        f"reasoning effort {effort[:40]!r} is not supported by {model}: use {allowed} "
        "(contract M4).",
    )


def groq_chat_contract_violations(request_json: dict[str, Any]) -> list[Violation]:
    """Chat Completions requests Groq documents as HTTP 400, in a fixed order (contract C2, C4,
    M4, S8), then ``metadata`` and ``store: true`` (C5: documented as not supported, 400
    observed once). Mirrors FC-GQ-007, FC-GQ-008, FC-GQ-009 and the 400 cases of FC-GQ-014."""
    found: list[Violation] = []
    rejected = [p for p in GROQ_REJECTED_CHAT_PARAMS if _supplied(request_json.get(p))]
    if rejected:
        found.append(
            Violation(
                rejected[0],
                "unsupported_parameter",
                f"{', '.join(rejected)}: not supported on Groq (contract C2).",
            )
        )
    n = request_json.get("n")
    if _int(n) and n != 1:
        found.append(Violation("n", "invalid_n", "n must be 1 on Groq (contract C4)."))
    reasoning = groq_reasoning_violation(
        request_json.get("model"), request_json.get("reasoning_effort")
    )
    if reasoning is not None:
        found.append(reasoning)
    if request_json.get("reasoning_format") == "raw":
        response_format = request_json.get("response_format")
        json_mode = (
            isinstance(response_format, dict) and response_format.get("type") == "json_object"
        )
        tools = request_json.get("tools")
        if json_mode or (isinstance(tools, list) and tools):
            what = "JSON mode" if json_mode else "tool use"
            found.append(
                Violation(
                    "reasoning_format",
                    "invalid_reasoning_format",
                    f'reasoning_format="raw" cannot be combined with {what} (contract S8).',
                )
            )
    for name, sent in (
        ("metadata", bool(request_json.get("metadata"))),
        ("store", request_json.get("store") is True),
    ):
        if sent:
            found.append(
                Violation(
                    name,
                    "unsupported_parameter",
                    f"{name} is not supported on Groq's Chat Completions (contract C5).",
                    status_documented=False,
                )
            )
    return found


def groq_responses_contract_violations(request_json: dict[str, Any]) -> list[Violation]:
    """/responses requests Groq rejects or lists as not supported, in a fixed order.

    ``store: true`` (R5) and ``previous_response_id``, ``include``, ``prompt`` (R4) carry
    ``status_documented=False``: Groq does not say they return 400; it did when checked live
    (observed once). A
    ``reasoning.effort`` outside the model's set is a documented 400 (M4).
    """
    found: list[Violation] = []
    if request_json.get("store") is True:
        found.append(
            Violation(
                "store",
                "unsupported_parameter",
                "store=true is not supported on Groq: send store=false or omit it (contract R5).",
                status_documented=False,
            )
        )
    if request_json.get("previous_response_id") is not None:
        found.append(
            Violation(
                "previous_response_id",
                "unsupported_parameter",
                "previous_response_id is not supported on Groq: replay the conversation in "
                "input (contract R3, R4).",
                status_documented=False,
            )
        )
    for name in GROQ_REJECTED_RESPONSES_PARAMS:
        if request_json.get(name) is not None:
            found.append(
                Violation(
                    name,
                    "unsupported_parameter",
                    f"{name} is listed as not supported yet on Groq's /responses (contract R4).",
                    status_documented=False,
                )
            )
    reasoning = request_json.get("reasoning")
    effort = reasoning.get("effort") if isinstance(reasoning, dict) else None
    violation = groq_reasoning_violation(request_json.get("model"), effort)
    if violation is not None:
        found.append(violation)
    return found
