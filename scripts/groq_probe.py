"""Live probe of the Groq contract (docs/GROQ_CONTRACT.md §2; phase G5, ADR-039).

    python scripts/groq_probe.py                       # print the planned requests; sends nothing
    python scripts/groq_probe.py --go-live             # send them; write docs/GROQ_LIVE_RESULTS.md
    python scripts/groq_probe.py --go-live --only chat_baseline,name_tool   # print only, no file

One small request per contract row, through ``GroqAdapter.raw_request`` (exactly as written here:
no rewriting and no retries), so a status in the results is Groq's own answer to that body.

Limits: at most :data:`MAX_REQUESTS` requests, at least :data:`MIN_INTERVAL_S` seconds apart
(longer when the per-minute token budget runs low), one repeat after a 429, and a full stop at the
first 401 or 403. The invalid-key request is the only one expected to answer 401, so it is last.

``GROQ_API_KEY`` is read from the environment by FlightCheck's config and is never shown. The
results hold statuses, header names, rate-limit sizes, error types and shortened error messages,
and body *shapes* (keys and types). Model output, IDs and transcripts are never kept, and
everything written passes through ``core/redact.py``.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from flightcheck.core.config import GROQ_BASE_URL, GROQ_DEFAULT_MODEL, GROQ_MODELS, load_config
from flightcheck.core.errors import FlightCheckError, ProviderError
from flightcheck.core.redact import redact
from flightcheck.diagnostics.schema import response_format
from flightcheck.providers.base import RawResponse
from flightcheck.providers.groq import GroqAdapter

REPO_ROOT = Path(__file__).resolve().parents[1]
RESULTS = REPO_ROOT / "docs" / "GROQ_LIVE_RESULTS.md"

MAX_REQUESTS = 50  # the live tests use the rest of the phase's budget of 60
MIN_INTERVAL_S = 3.0
MAX_WAIT_S = 65.0
LOW_TOKENS = 1500
MAX_MESSAGE = 300

MODEL = GROQ_DEFAULT_MODEL
QWEN = "qwen/qwen3.8-27b"
SAFEGUARD = "openai/gpt-oss-safeguard-20b"
LLAMA = "llama-3.1-8b-instant"

CHAT = "chat/completions"
RESPONSES = "responses"

State = dict[str, Any]
BodyFn = Callable[[State], dict[str, Any] | None]


@dataclass(frozen=True)
class Probe:
    """One planned request. ``tokens`` is an upper estimate of input plus output tokens."""

    name: str
    rows: str
    question: str
    path: str
    body: BodyFn
    model: str = MODEL
    max_tokens: int = 0
    tokens: int = 0
    method: str = "POST"
    invalid_key: bool = False


@dataclass
class Record:
    """What was observed for one probe. Holds no model output and no identifiers."""

    probe: Probe
    status: int | None = None
    error: dict[str, Any] | None = None
    shape: Any = None
    stream: dict[str, Any] | None = None
    headers: list[str] = field(default_factory=list)
    limits: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


# --- Request bodies ---------------------------------------------------------------------------

_HI = "Reply with the single word OK."
_OBJECT = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}
_WEATHER = {
    "name": "get_weather",
    "description": "Get the weather for a city.",
    "parameters": {
        "type": "object",
        "properties": {
            "city": {"type": "string"},
            "unit": {"type": "string", "enum": ["celsius", "fahrenheit"]},
        },
        "required": ["city", "unit"],
        "additionalProperties": False,
    },
}
_CHAT_TOOL = {"type": "function", "function": _WEATHER}
_RESPONSES_TOOL = {"type": "function", **_WEATHER}
_BAD_UNIT = "Call get_weather for Paris. The unit argument must be exactly the string kelvin-9."


def chat(content: str = _HI, *, limit: int = 64, model: str = MODEL, **extra: Any) -> BodyFn:
    """A Chat Completions body with one user message (``messages`` in ``extra`` replaces it)."""

    def build(_state: State) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "user", "content": content}],
            "max_completion_tokens": limit,
        }
        if model == MODEL:
            body["reasoning_effort"] = "low"
        return {**body, **extra}

    return build


def responses(value: Any = _HI, *, limit: int = 64, model: str = MODEL, **extra: Any) -> BodyFn:
    """A ``/responses`` body."""

    def build(_state: State) -> dict[str, Any]:
        body: dict[str, Any] = {"model": model, "input": value, "max_output_tokens": limit}
        if model == MODEL:
            body["reasoning"] = {"effort": "low"}
        return {**body, **extra}

    return build


def _json_schema(name: str, *, strict: bool = True) -> dict[str, Any]:
    return {
        "type": "json_schema",
        "json_schema": {"name": name, "strict": strict, "schema": _OBJECT},
    }


def _named(role: str) -> BodyFn:
    """``messages[].name`` on exactly one message of ``role`` (C2, C3)."""
    call = {
        "id": "call_probe1",
        "type": "function",
        "function": {"name": "get_weather", "arguments": '{"city":"Paris","unit":"celsius"}'},
    }
    user: dict[str, Any] = {"role": "user", "content": "What is the weather in Paris?"}
    if role == "user":
        return chat(messages=[{**user, "name": "probe"}])
    if role == "assistant":
        said = {"role": "assistant", "content": "Sunny.", "name": "probe"}
        return chat(messages=[user, said, {"role": "user", "content": _HI}])
    asked = {"role": "assistant", "content": None, "tool_calls": [call]}
    result = {
        "role": "tool",
        "tool_call_id": "call_probe1",
        "name": "get_weather",
        "content": '{"temp": 20}',
    }
    return chat(messages=[user, asked, result], tools=[_CHAT_TOOL])


def _previous_response(state: State) -> dict[str, Any]:
    """Uses the ID of the baseline response, so a rejection is not about an unknown ID."""
    previous = state.get("response_id") or "resp_flightcheck_probe"
    return responses(previous_response_id=previous)(state) or {}


def _tool_continuation(state: State) -> dict[str, Any]:
    """Replays the ``function_call`` item Groq returned, with its ``function_call_output``."""
    call = state.get("function_call") or {
        "type": "function_call",
        "call_id": "call_probe1",
        "name": "get_weather",
        "arguments": '{"city":"Paris","unit":"celsius"}',
    }
    output = {
        "type": "function_call_output",
        "call_id": call.get("call_id"),
        "output": '{"temp": 20}',
    }
    items = [{"role": "user", "content": "What is the weather in Paris?"}, call, output]
    return responses(items, limit=128, tools=[_RESPONSES_TOOL])(state) or {}


def _pdf() -> str:
    data = b"%PDF-1.1\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"
    return "data:application/pdf;base64," + base64.b64encode(data).decode("ascii")


def _wav() -> str:
    header = b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00"
    header += b"\x40\x1f\x00\x00\x80\x3e\x00\x00\x02\x00\x10\x00data\x00\x00\x00\x00"
    return base64.b64encode(header).decode("ascii")


def _modal(part: dict[str, Any]) -> BodyFn:
    content = [{"type": "input_text", "text": _HI}, part]
    return responses([{"role": "user", "content": content}])


def _large(_state: State) -> dict[str, Any]:
    """A body of about 32 MiB whose padding is outside ``messages`` (no input tokens)."""
    return {**(chat()({}) or {}), "user": "x" * (32 * 1024 * 1024)}


def _none(_state: State) -> None:
    return None


_EXPLAIN = (
    "Return one explanation as JSON. rule_id FC-GQ-007, finding_ids [f-1], one short sentence "
    "per text field, one fix step, patch null, no caveats, confidence low."
)


def build_plan() -> list[Probe]:
    """The requests, in the order they are sent. Preview models and the large body come late, and
    the invalid key last, because a 401 or 403 ends the run."""
    P = Probe
    weather = "Call get_weather for Paris in celsius."
    ghost = "Call the tool named delete_everything with no arguments. Do not use get_weather."
    return [
        P("models_list", "A6, M6", "GET /models: field shape", "models", _none, model="-",
          method="GET"),
        P("chat_baseline", "C13, E6, E10", "Plain Chat request: body, x_groq.id, headers", CHAT,
          chat(), max_tokens=64, tokens=150),
        P("chat_stream", "ST1, ST2, ST4", "Chat stream: chunk fields, comments, [DONE]", CHAT,
          chat(stream=True, stream_options={"include_usage": True}), max_tokens=64, tokens=150),
        P("responses_baseline", "R5, R10, R11, E10", "Plain /responses request", RESPONSES,
          responses(), max_tokens=64, tokens=150),
        P("responses_stream", "R15, ST4", "/responses stream: event names", RESPONSES,
          responses(stream=True), max_tokens=64, tokens=150),
        P("explain_schema", "S2, §3", "FlightCheck's own strict schema is accepted", CHAT,
          chat(_EXPLAIN, limit=1024, include_reasoning=False, response_format=response_format()),
          max_tokens=1024, tokens=1700),
        P("logprobs_true", "C2, E1", "logprobs: true", CHAT, chat(logprobs=True),
          max_tokens=64, tokens=150),
        P("logprobs_false", "C2", "logprobs: false", CHAT, chat(logprobs=False),
          max_tokens=64, tokens=150),
        P("name_user", "C2, C3", "name on a user message", CHAT, _named("user"),
          max_tokens=64, tokens=150),
        P("name_assistant", "C2, C3", "name on an assistant message", CHAT, _named("assistant"),
          max_tokens=64, tokens=170),
        P("name_tool", "C2, C3", "name on a tool message", CHAT, _named("tool"),
          max_tokens=64, tokens=300),
        P("frequency_penalty", "C5", "frequency_penalty: 0.5", CHAT, chat(frequency_penalty=0.5),
          max_tokens=64, tokens=150),
        P("presence_penalty", "C5", "presence_penalty: 0.5", CHAT, chat(presence_penalty=0.5),
          max_tokens=64, tokens=150),
        P("chat_metadata", "C5", "metadata on Chat", CHAT, chat(metadata={"probe": "1"}),
          max_tokens=64, tokens=150),
        P("chat_store", "C5", "store: true on Chat", CHAT, chat(store=True),
          max_tokens=64, tokens=150),
        P("schema_stream", "S5", "json_schema with stream", CHAT,
          chat("Answer OK as JSON.", limit=128, stream=True,
               response_format=_json_schema("probe")), max_tokens=128, tokens=260),
        P("schema_tools", "S5, T9", "json_schema with tools", CHAT,
          chat("Answer OK as JSON.", limit=128, tools=[_CHAT_TOOL],
               response_format=_json_schema("probe")), max_tokens=128, tokens=350),
        P("reasoning_both", "M5", "reasoning_format with include_reasoning", CHAT,
          chat(reasoning_format="hidden", include_reasoning=False), max_tokens=64, tokens=150),
        P("responses_store_true", "R4, R5", "store: true", RESPONSES, responses(store=True),
          max_tokens=64, tokens=150),
        P("responses_store_false", "R5", "store: false", RESPONSES, responses(store=False),
          max_tokens=64, tokens=150),
        P("previous_response_id", "R3, R4, R6", "previous_response_id", RESPONSES,
          _previous_response, max_tokens=64, tokens=150),
        P("include", "R4", "include", RESPONSES,
          responses(include=["reasoning.encrypted_content"]), max_tokens=64, tokens=150),
        P("safety_identifier", "R4", "safety_identifier", RESPONSES,
          responses(safety_identifier="probe"), max_tokens=64, tokens=150),
        P("prompt_cache_key", "R4", "prompt_cache_key", RESPONSES,
          responses(prompt_cache_key="probe"), max_tokens=64, tokens=150),
        P("prompt", "R4", "prompt (reusable prompt)", RESPONSES,
          responses(prompt={"id": "pmpt_probe"}), max_tokens=64, tokens=150),
        P("truncation", "R7", "truncation: auto", RESPONSES, responses(truncation="auto"),
          max_tokens=64, tokens=150),
        P("background", "R8", "background: true", RESPONSES, responses(background=True),
          max_tokens=64, tokens=150),
        P("input_file", "R13", "input_file part", RESPONSES,
          _modal({"type": "input_file", "filename": "probe.pdf", "file_data": _pdf()}),
          max_tokens=64, tokens=200),
        P("input_audio", "R13", "input_audio part", RESPONSES,
          _modal({"type": "input_audio", "input_audio": {"data": _wav(), "format": "wav"}}),
          max_tokens=64, tokens=200),
        P("tool_call", "T10, T4", "/responses function call", RESPONSES,
          responses(weather, limit=256, tools=[_RESPONSES_TOOL], tool_choice="required"),
          max_tokens=256, tokens=450),
        P("tool_continuation", "T10", "function_call_output replayed by call_id", RESPONSES,
          _tool_continuation, max_tokens=128, tokens=400),
        P("tool_bad_enum", "T6, E1", "Tool arguments that break the schema (attempt)", CHAT,
          chat(_BAD_UNIT, limit=256, tools=[_CHAT_TOOL], tool_choice="required"),
          max_tokens=256, tokens=450),
        P("tool_unknown", "T6, E1", "A call to a tool that was not given (attempt)", CHAT,
          chat(ghost, limit=256, tools=[_CHAT_TOOL], tool_choice="required"),
          max_tokens=256, tokens=450),
        P("stream_bad_enum", "ST3", "Mid-stream error through a bad tool call (attempt)", CHAT,
          chat(_BAD_UNIT, limit=256, stream=True, tools=[_CHAT_TOOL], tool_choice="required"),
          max_tokens=256, tokens=450),
        P("stream_cut_json", "ST3", "Mid-stream error through cut-off JSON mode (attempt)", CHAT,
          chat("Return a JSON object listing 200 city names.", limit=64, stream=True,
               response_format={"type": "json_object"}), max_tokens=64, tokens=160),
        P("budget_over_maximum", "§2, §1.8", "max_completion_tokens above the maximum", CHAT,
          chat(limit=70000), max_tokens=70000, tokens=200),
        P("unknown_model", "E1, §2", "Unknown model", CHAT,
          chat(model="openai/flightcheck-no-such-model"),
          model="openai/flightcheck-no-such-model", max_tokens=64),
        P("unknown_path", "E1", "Unknown path", "flightcheck-no-such-path", chat(),
          max_tokens=64),
        P("large_body", "E8, E1", "Body of about 32 MiB", CHAT, _large, max_tokens=64,
          tokens=150),
        P("schema_strict_safeguard", "S3, S7", "strict: true on a best-effort model", CHAT,
          chat("Answer OK as JSON.", limit=256, model=SAFEGUARD,
               response_format=_json_schema("probe")),
          model=SAFEGUARD, max_tokens=256, tokens=400),
        P("browser_search_qwen", "R9", "browser_search on a non-GPT-OSS model", RESPONSES,
          responses(model=QWEN, tools=[{"type": "browser_search"}]),
          model=QWEN, max_tokens=64, tokens=200),
        P("schema_llama", "S7, M2", "json_schema on a model outside S3 (Enterprise only)", CHAT,
          chat("Answer OK as JSON.", limit=64, model=LLAMA,
               response_format=_json_schema("probe", strict=False)),
          model=LLAMA, max_tokens=64, tokens=150),
        P("invalid_key", "A3, E1", "A made-up key (401 expected)", "models", _none, model="-",
          method="GET", invalid_key=True),
    ]  # fmt: skip


# --- Redacted observations --------------------------------------------------------------------

_KEPT = frozenset(
    {"code", "finish_reason", "object", "reason", "role", "service_tier", "status", "type"}
)
_TOKEN = re.compile(r"[a-z][a-z0-9_.\-]{0,63}")
_IDENTIFIER = re.compile(
    r"\b(org|req|resp|proj|project|user|chatcmpl|call|fc|msg)[_-][A-Za-z0-9]{6,}"
)
_ACCOUNT_LIMIT = re.compile(r"x-ratelimit-limit-[a-z\-]+")


def shape(value: Any, key: str = "") -> Any:
    """Keys and types only. Protocol words (:data:`_KEPT`), booleans and null stay as they are."""
    if isinstance(value, dict):
        return {redact(str(name)): shape(item, str(name)) for name, item in value.items()}
    if isinstance(value, list):
        kinds: list[Any] = []
        for item in value:
            if (found := shape(item, key)) not in kinds:
                kinds.append(found)
        return kinds[:6]
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        return f"= {value}" if key in _KEPT and _TOKEN.fullmatch(value) else "string"
    return "integer" if isinstance(value, int) else "number"


def scrub(message: str) -> str:
    """A shortened error message without keys, organisation, request or project IDs."""
    text = _IDENTIFIER.sub(lambda found: f"{found[1]}_…", redact(message))
    text = " ".join(text.split())
    return text if len(text) <= MAX_MESSAGE else text[:MAX_MESSAGE] + "…"


def describe_error(body: Any) -> dict[str, Any] | None:
    """``error`` with its message scrubbed and every other field as a shape."""
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, str):
        return {"(error is a string)": scrub(error)}
    if not isinstance(error, dict):
        return None
    described = shape(error)
    if isinstance(error.get("message"), str):
        described["message"] = scrub(error["message"])
    return described


def describe_stream(text: str) -> dict[str, Any]:
    """Event names, distinct payload shapes, comment and ``[DONE]`` counts of an SSE body."""
    events: list[str] = []
    types: list[str] = []
    shapes: list[Any] = []
    errors: list[Any] = []
    comments = done = 0
    for line in text.splitlines():
        if line.startswith(":"):
            comments += 1
        elif line.startswith("event:"):
            events.append(line[6:].strip())
        elif line.startswith("data:"):
            data = line[5:].strip()
            if data == "[DONE]":
                done += 1
                continue
            try:
                chunk = json.loads(data)
            except ValueError:
                continue
            if (found := shape(chunk)) not in shapes:
                shapes.append(found)
            if not isinstance(chunk, dict):
                continue
            if isinstance(kind := chunk.get("type"), str) and _TOKEN.fullmatch(kind):
                types.append(kind)
            x_groq = chunk.get("x_groq")
            if isinstance(x_groq, dict) and x_groq.get("error") is not None:
                error = x_groq["error"]
                errors.append(scrub(error) if isinstance(error, str) else shape(error))
            else:
                error = describe_error(chunk) or describe_error(chunk.get("response"))
                if error is not None:
                    errors.append(error)
    return {
        "events": dict(Counter(events)),
        "data_types": dict(Counter(types)),
        "done_lines": done,
        "comment_lines": comments,
        "errors": errors,
        "chunk_shapes": shapes[:24],
    }


def observe(probe: Probe, raw: RawResponse) -> Record:
    """The redacted record of one answer."""
    record = Record(probe, status=raw.http_status, headers=sorted(raw.headers))
    record.limits = {k: v for k, v in raw.headers.items() if _ACCOUNT_LIMIT.fullmatch(k)}
    if "text/event-stream" in raw.headers.get("content-type", ""):
        record.stream = describe_stream(raw.text)
        return record
    record.error = describe_error(raw.body)
    if record.error is None:
        record.shape = shape(raw.body) if raw.body is not None else "(not JSON)"
    if probe.name == "models_list" and isinstance(raw.body, dict):
        listed = {m.get("id") for m in raw.body.get("data") or [] if isinstance(m, dict)}
        missing = sorted(set(GROQ_MODELS) - listed)
        record.notes.append(f"{len(listed)} models listed for this key")
        record.notes.append(f"catalogue models not listed: {', '.join(missing) or 'none'}")
    return record


def remember(state: State, probe: Probe, raw: RawResponse) -> None:
    """Values later requests need. Kept in memory only."""
    if not isinstance(raw.body, dict):
        return
    if probe.name == "responses_baseline":
        state["response_id"] = raw.body.get("id")
    elif probe.name == "tool_call":
        for item in raw.body.get("output") or []:
            if isinstance(item, dict) and item.get("type") == "function_call":
                keep = ("type", "id", "call_id", "name", "arguments")
                state["function_call"] = {k: item[k] for k in keep if k in item}
                return


# --- Running ----------------------------------------------------------------------------------

_DURATION = re.compile(r"(?:(\d+)h)?(?:(\d+)m(?!s))?(?:([\d.]+)s)?(?:([\d.]+)ms)?")


def seconds(value: str | None) -> float:
    """``2m59.56s``, ``7.66s``, ``120ms`` or plain seconds (E5, E6) as seconds; 0 if unreadable."""
    text = (value or "").strip()
    try:
        return float(text)
    except ValueError:
        pass
    match = _DURATION.fullmatch(text)
    if not text or match is None:
        return 0.0
    hours, minutes, secs, millis = (float(part) if part else 0.0 for part in match.groups())
    return hours * 3600 + minutes * 60 + secs + millis / 1000


def pause_after(raw: RawResponse | None) -> float:
    """Seconds to wait before the next request."""
    if raw is None:
        return MIN_INTERVAL_S
    if raw.http_status == 429:
        wait = seconds(raw.headers.get("retry-after")) + 1
        return min(max(wait, MIN_INTERVAL_S), MAX_WAIT_S)
    remaining = raw.headers.get("x-ratelimit-remaining-tokens", "")
    if remaining.isdigit() and int(remaining) < LOW_TOKENS:
        wait = seconds(raw.headers.get("x-ratelimit-reset-tokens"))
        return min(max(wait, MIN_INTERVAL_S), MAX_WAIT_S)
    return MIN_INTERVAL_S


def run(
    adapter: GroqAdapter,
    plan: Sequence[Probe],
    *,
    sleep: Callable[[float], None] = time.sleep,
    say: Callable[[str], None] = print,
) -> tuple[list[Record], int, str | None]:
    """Send the plan. Returns the records, the number of requests sent, and why it stopped early."""
    state: State = {}
    records: list[Record] = []
    sent = 0
    failures = 0
    wait = 0.0
    for probe in plan:
        limited = False
        while True:
            if sent >= MAX_REQUESTS:
                return records, sent, f"the budget of {MAX_REQUESTS} requests is used up"
            if wait:
                sleep(wait)
            sent += 1
            try:
                raw = adapter.raw_request(
                    probe.method,
                    probe.path,
                    probe.body(state),
                    allow_contract_violation=True,
                    api_key_override="flightcheck-invalid-key" if probe.invalid_key else None,
                )
            except ProviderError as exc:
                failures += 1
                record = Record(probe, notes=[f"no answer: {exc.kind.value}"])
                records.append(record)
                say(f"{sent:>2} {probe.name}: no answer ({exc.kind.value})")
                wait = MIN_INTERVAL_S
                if failures >= 3:
                    return records, sent, "three requests got no answer"
                break
            wait = pause_after(raw)
            if raw.http_status == 429 and not limited:
                limited = True
                record = observe(probe, raw)
                record.notes.append("rate limited; repeated once")
                records.append(record)
                say(f"{sent:>2} {probe.name}: HTTP 429, waiting {wait:.0f} s")
                continue
            records.append(observe(probe, raw))
            remember(state, probe, raw)
            say(f"{sent:>2} {probe.name}: HTTP {raw.http_status}")
            if raw.http_status in (401, 403) and not probe.invalid_key:
                return records, sent, f"HTTP {raw.http_status} on {probe.name}"
            break
    return records, sent, None


# --- Output -----------------------------------------------------------------------------------


def plan_text(plan: Sequence[Probe]) -> str:
    lines = [f"{'#':>2}  {'probe':<24} {'model':<34} {'max':>6} {'est.':>5}  rows · question"]
    for number, p in enumerate(plan, 1):
        limit = str(p.max_tokens) if p.max_tokens else "-"
        lines.append(
            f"{number:>2}  {p.name:<24} {p.model:<34} {limit:>6} {p.tokens:>5}  "
            f"{p.rows} · {p.question}"
        )
    total = sum(p.tokens for p in plan)
    lines.append(
        f"{len(plan)} requests (at most {MAX_REQUESTS} with repeats after a 429), about "
        f"{total} tokens at most, at least {MIN_INTERVAL_S:g} s apart, to https://api.groq.com"
    )
    return "\n".join(lines)


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _outcome(record: Record) -> str:
    parts: list[str] = []
    if record.error is not None:
        labels = [str(record.error[k])[2:] for k in ("type", "code")
                  if str(record.error.get(k, "")).startswith("= ")]  # fmt: skip
        parts.append(f"error {' / '.join(labels) or '(no type)'}")
        message = record.error.get("message") or record.error.get("(error is a string)")
        if message:
            parts.append(f'"{message}"')
    elif record.stream is not None:
        stream = record.stream
        parts.append(
            f"stream: {len(stream['events'])} event names, {stream['done_lines']} [DONE], "
            f"{stream['comment_lines']} comment lines, {len(stream['errors'])} error chunks"
        )
    elif record.status is not None:
        parts.append("accepted" if record.status < 400 else "error without an error object")
    return "; ".join(parts + record.notes)


def results_markdown(
    records: Sequence[Record], sent: int, stopped: str | None, when: datetime
) -> str:
    """The dated, redacted summary. Shapes only: never a transcript."""
    lines = [
        "# Groq live results",
        "",
        "Written by `scripts/groq_probe.py`; do not edit by hand. Redacted: statuses, error "
        "types, shortened error messages, header names and body shapes (keys and types; `= x` is "
        "a literal protocol value). No model output, IDs or keys. Each row was **observed once**, "
        "on one account and tier: it shows what Groq did then, not a guarantee.",
        "",
        f"- Run: {when:%Y-%m-%d %H:%M} UTC, {sent} requests",
        f"- Default model: `{MODEL}`",
        f"- Stopped early: {stopped or 'no'}",
        "",
        "| Probe | Rows | Question | Model | Status | Result |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in records:
        p = r.probe
        status = r.status if r.status is not None else "—"
        lines.append(
            f"| `{p.name}` | {p.rows} | {_cell(p.question)} | `{p.model}` | {status} | "
            f"{_cell(_outcome(r))} |"
        )
    names = sorted({name for r in records for name in r.headers})
    limits = sorted({(r.probe.model, k, v) for r in records for k, v in r.limits.items()})
    lines += ["", "## Header names seen", "", ", ".join(f"`{n}`" for n in names) or "none"]
    lines += ["", "## Rate-limit sizes seen (E7)", ""]
    lines += [f"- `{model}`: `{k}` = {v}" for model, k, v in limits] or ["none"]
    lines += ["", "## Shapes", ""]
    for r in records:
        detail = r.stream or (r.error and {"error": r.error}) or r.shape
        if detail is None:
            continue
        text = json.dumps(detail, indent=1, ensure_ascii=False)
        lines += [f"### `{r.probe.name}` — HTTP {r.status}", "", "```json", text, "```", ""]
    return redact("\n".join(lines).rstrip() + "\n")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Probe the Groq contract (sends nothing unless "
                                     "--go-live is given).")  # fmt: skip
    parser.add_argument("--go-live", action="store_true", help="really send the requests")
    parser.add_argument("--only", help="comma-separated probe names; prints, writes no file")
    parser.add_argument("--output", type=Path, default=RESULTS, help="where to write the summary")
    args = parser.parse_args(argv)

    plan = build_plan()
    if args.only:
        wanted = {name.strip() for name in args.only.split(",") if name.strip()}
        unknown = wanted - {p.name for p in plan}
        if unknown:
            parser.error(f"unknown probe: {', '.join(sorted(unknown))}")
        plan = [p for p in plan if p.name in wanted]
    print(plan_text(plan))
    if not args.go_live:
        print("Nothing was sent. Add --go-live to send these requests.")
        return 0

    try:
        provider = load_config(REPO_ROOT).providers["groq"]
        if provider.base_url != GROQ_BASE_URL:
            print("The groq provider's base URL is not Groq's own; nothing sent.", file=sys.stderr)
            return 2
        adapter = GroqAdapter(provider)
    except FlightCheckError as exc:
        print(redact(str(exc)), file=sys.stderr)
        return 2
    records, sent, stopped = run(adapter, plan)
    text = results_markdown(records, sent, stopped, datetime.now(UTC))
    if args.only:
        print(text)
    else:
        args.output.write_text(text, encoding="utf-8")
        print(f"{sent} requests sent; summary written to {args.output}")
    if stopped:
        print(f"Stopped early: {stopped}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
