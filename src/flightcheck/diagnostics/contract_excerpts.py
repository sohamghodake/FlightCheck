"""Contract excerpts sent as context by ``flightcheck explain`` (plan §19.3, ADR-031, ADR-039).

A Python dict copied verbatim from ``docs/BHARATCODE_CONTRACT.md`` §15.1 (the package does not
ship the Markdown file). ``tests/diagnostics/test_context.py`` checks that every
``(topic, text)`` pair still appears on one line of that document, so the copy cannot drift
silently. Rows of the "Not documented" table keep their **[UNVERIFIED]** label; rows of the
verified table are prefixed ``[VERIFIED]``. Never add a fact that is not in the document.

Groq (G5, ADR-039): ``GROQ_ROWS`` holds rows of ``docs/GROQ_CONTRACT.md`` §1, the fact column
copied verbatim with the row's tag column; ``GROQ_RULE_ROWS`` maps rule and check IDs to rows
(contract §4.2–§4.5). The same drift test checks every row against the document. A group is
explained with Groq's rows when its ``contract`` is ``groq`` (``context.Group.contract``).
"""

from __future__ import annotations

from collections.abc import Iterable

# Verified rows of contract §15.1 ("Everything in this table is [VERIFIED] unless stated").
VERIFIED: dict[str, str] = {
    "Authentication": (
        "`Authorization: Bearer <BHARATCODE_API_KEY>`; developer key obtained at "
        "<https://bharatcode.ai/account>; keep it server-side, never in browser bundles or "
        "mobile apps"
    ),
    "Models": (
        "`qwen-3.8-27b` (coding, reasoning, images, tool use; `/responses` and "
        "`/chat/completions`; Students 10M tokens/day, Lite, Pro). `deepseek-v4.1-flash` "
        "(coding, long-context reasoning, images, tool use; both endpoints; **Pro only**)"
    ),
    "Access": (
        "API access requires Lite, Pro, or verified student access. Lite and Pro have no "
        "daily/weekly token allowance. All requests share capacity, may queue, and remain "
        "subject to context, output and queue limits"
    ),
    "`model` field": "Required on every request",
    "Responses — input": (
        "Text or message array, optional `instructions`; use `store:false`; read text and "
        "function calls from the `output` array"
    ),
    "Responses — statelessness": "Stateless: replay history and function-call outputs in `input`",
    "Responses — unsupported (→ `400`)": (
        "`store:true`, `previous_response_id`, hosted tools, background jobs, audio/video/file "
        "input"
    ),
    "Responses — streaming": (
        "`stream:true` → SSE. Text in `response.output_text.delta`; finish on "
        "`response.completed` or `response.incomplete`; `response.failed` is an error; queue "
        "keepalive comments are not model output"
    ),
    "Truncation (Responses)": (
        '`status:"incomplete"` with `incomplete_details.reason:"max_output_tokens"` means '
        "output was cut short even with HTTP 200; the budget includes reasoning"
    ),
    "Truncation (Chat)": (
        '`finish_reason:"length"` means the output budget was exhausted even with HTTP 200'
    ),
    "Handling truncation": (
        "Preserve partial output; do not execute incomplete tool calls; raise "
        "`max_output_tokens` / `max_tokens` (up to 32 000) or use "
        '`reasoning:{effort:"none"}` / `reasoning_effort:"none"` for short answers; do not '
        "automatically retry the same exhausted budget"
    ),
    "Function tools (Responses)": (
        "Define with `name` and `parameters` (example: "
        '`{"type":"function","name":...,"description":...,"parameters":{...,'
        '"additionalProperties":false},"strict":true}`, '
        '`tool_choice:{"type":"function","name":...}`). The application validates arguments '
        "and executes; BharatCode does not run tools. Next request: original input + the "
        "`response.output` items + a `function_call_output` item with the matching `call_id` "
        "and a **string** `output`. Keep `store:false`; resend tool definitions still needed"
    ),
    "Busy": (
        "`503` = model busy: wait a few seconds and retry. A stream that has already started "
        "ends with `response.failed` instead"
    ),
}

# Rows of the "Not documented — must be verified" table; the text keeps its label.
UNVERIFIED: dict[str, str] = {
    "Behaviour when `store` is omitted on `/responses`": "**[UNVERIFIED]**",
    "Queue wait limits / client timeout guidance": (
        "**[UNVERIFIED]**; BharatCode's desktop client used a 5-minute response-header "
        "timeout while queued **[OBSERVED]**"
    ),
}

_UNSUPPORTED = "Responses — unsupported (→ `400`)"
_TOOLS = "Function tools (Responses)"
_STATELESS = "Responses — statelessness"
_INPUT = "Responses — input"
_TRUNC = ("Truncation (Responses)", "Truncation (Chat)", "Handling truncation")

# Rule / check ID → contract topics (mapping of contract §15.2).
RULE_TOPICS: dict[str, tuple[str, ...]] = {
    "FC-BC-001": (_UNSUPPORTED, _INPUT),
    "FC-BC-002": (_UNSUPPORTED, _STATELESS),
    "FC-BC-003": (_UNSUPPORTED, _TOOLS),
    "FC-BC-004": (_UNSUPPORTED,),
    "FC-BC-005": ("Handling truncation",),
    "FC-BC-006": ("Models", "`model` field"),
    "FC-BC-007": (_INPUT, "Behaviour when `store` is omitted on `/responses`"),
    "FC-BC-008": (_UNSUPPORTED,),
    "FC-GEN-001": _TRUNC,
    "FC-GEN-002": _TRUNC,
    "FC-GEN-003": ("Responses — streaming",),
    "FC-GEN-004": ("Busy",),
    "FC-GEN-005": ("Access", "Queue wait limits / client timeout guidance"),
    "FC-GEN-006": (_TOOLS,),
    "FC-GEN-007": (_TOOLS,),
    "FC-SEC-001": ("Authentication",),
    "FC-SEC-002": ("Authentication",),
    "FC-RT-001": (_UNSUPPORTED, _INPUT),
    "FC-RT-002": (_UNSUPPORTED, _STATELESS),
    "FC-RT-003": (_UNSUPPORTED, _TOOLS),
    "FC-RT-004": (_UNSUPPORTED,),
    "FC-RT-005": (_UNSUPPORTED,),
    "FC-RT-006": ("Handling truncation",),
    "FC-RT-007": ("Models", "`model` field"),
    "FC-RT-011": (_TOOLS,),
    "FC-RT-012": (_TOOLS,),
    "FC-RT-013": (_TOOLS,),
    "FC-RT-014": (_TOOLS, _STATELESS),
    "FC-RT-020": _TRUNC,
    "FC-RT-022": ("Handling truncation",),
    "FC-RT-023": ("Handling truncation",),
    "FC-RT-030": ("Responses — streaming", "Busy"),
    "FC-RT-040": ("Busy",),
    "FC-RT-041": ("Busy",),
    "FC-RT-050": ("Authentication",),
}


# --- Groq (G5) ------------------------------------------------------------------------------

# BEGIN GROQ_ROWS: generated from docs/GROQ_CONTRACT.md §1 (row -> (tag, fact)); do not edit.
GROQ_ROWS: dict[str, tuple[str, str]] = {
    "A1": (
        "VERIFIED",
        "OpenAI-compatible base URL: `https://api.groq.com/openai/v1`. Groq calls the API "
        '"mostly compatible" with OpenAI\'s client libraries, not fully.',
    ),
    "A3": (
        "VERIFIED",
        "Key environment variable: `GROQ_API_KEY` (used in every example; the SDK reads it "
        "by default). Keys are created at `console.groq.com/keys`.",
    ),
    "A9": (
        "VERIFIED",
        "Keys must stay server-side: never hard-code them, never ship them in front-end "
        "bundles; use environment variables or a secret manager; never disable TLS "
        "verification.",
    ),
    "C1": (
        "VERIFIED",
        "Required: `messages`, `model`.",
    ),
    "C2": (
        "VERIFIED (docs; `logprobs: true` → 400 live 2026-12-25) · CONTRADICTED live "
        "2026-12-25 for `messages[].name`: accepted (200) on user, assistant and tool "
        "messages, once each on `openai/gpt-oss-20b`; `logprobs: false` accepted",
        "Not supported and **400** if supplied: `logprobs`, `logit_bias`, `top_logprobs`, "
        "`messages[].name`.",
    ),
    "C4": (
        "VERIFIED",
        "`n` must be 1; any other value is a 400.",
    ),
    "C5": (
        "VERIFIED (unsupported) · VERIFIED live 2026-12-25, once each on "
        "`openai/gpt-oss-20b`: penalties accepted (200, effect not measured); `metadata` and "
        '`store: true` → 400 "… is not supported with this model"',
        "Described as not yet supported by any model: `frequency_penalty`, "
        "`presence_penalty` (and `logprobs`, `logit_bias`, `top_logprobs`). `metadata` and "
        "`store` are described as not currently supported. Whether the "
        "penalties/`metadata`/`store` are rejected or ignored is not stated.",
    ),
    "C6": (
        "VERIFIED",
        "`max_tokens` is **deprecated** in favour of `max_completion_tokens`. Input + "
        "generated tokens are limited by the model's context length.",
    ),
    "C7": (
        "VERIFIED",
        "`stop`: string or array, **up to 4** sequences; the stop sequence is not returned.",
    ),
    "C9": (
        "VERIFIED",
        "`functions` / `function_call` are deprecated in favour of `tools` / `tool_choice`.",
    ),
    "C10": (
        "VERIFIED",
        "`stream_options` should only be set together with `stream: true`.",
    ),
    "C11": (
        "VERIFIED (SDK types, generated from Groq's OpenAPI spec)",
        "`finish_reason` values (non-streaming): `stop`, `length`, `tool_calls`, "
        "`function_call`; streaming chunks may also carry `content_filter`. Groq's prose "
        "pages document only `stop` and `tool_calls`.",
    ),
    "C12": (
        "UNVERIFIED (OpenAI meaning assumed)",
        "What `length` means (output budget exhausted) and how to handle it is not described "
        "by Groq.",
    ),
    "R3": (
        "VERIFIED",
        "Not stateful: history must be replayed in `input` on every request (the page's "
        'intro sentence about "stateful conversations" contradicts this; the multi-turn '
        "section and the API reference win).",
    ),
    "R4": (
        "VERIFIED (unsupported) · VERIFIED live 2026-12-25, once each on "
        '`openai/gpt-oss-20b`: `previous_response_id`, `include`, `prompt` → 400 "Field '
        "'…' is not supported\"; `store: true` → 400; `safety_identifier`, "
        "`prompt_cache_key` accepted and echoed; `truncation` see R7",
        "Listed as not supported yet: `previous_response_id`, `store`, `truncation`, "
        "`include`, `safety_identifier`, `prompt_cache_key`, `prompt` (reusable prompts). "
        "The effect of sending them is not stated.",
    ),
    "R5": (
        "VERIFIED (docs; `store: true` → 400 \"Field 'store' only supports false or null\", "
        "`store: false` → 200, live 2026-12-25)",
        "`store` accepts only `false` or `null`; default `false`. So `store: false` is "
        "accepted and omitting `store` is fine.",
    ),
    "R6": (
        "VERIFIED",
        '`previous_response_id` in the response object: "Not supported. Always null."',
    ),
    "R9": (
        "VERIFIED (supported models) · VERIFIED live 2026-12-25: `browser_search` on "
        '`qwen/qwen3.8-27b` → 400 "tools[0].type must be one of [function, mcp]" (once)',
        "Hosted/built-in tools on `/responses`: `browser_search` and `code_interpreter` "
        '(with `container: {type: "auto"}`) on `openai/gpt-oss-20b` and '
        '`openai/gpt-oss-120b` only; remote MCP tools (`type: "mcp"`). The API reference\'s '
        '"function definitions only" contradicts this; the dedicated pages win.',
    ),
    "R10": (
        "VERIFIED",
        "`status` values: `completed`, `failed`, `in_progress`, `incomplete`; "
        "`incomplete_details` and `error` fields exist. `max_output_tokens` includes "
        "reasoning tokens.",
    ),
    "R14": (
        "VERIFIED (v1.7.0)",
        "The `groq` Python SDK v1.7.0 has **no `responses` resource** (resources: `audio`, "
        "`batches`, `chat`, `embeddings`, `files`, `models`). Responses calls need the "
        "OpenAI SDK or raw HTTP.",
    ),
    "R15": (
        "VERIFIED live 2026-12-25 (one text stream, `openai/gpt-oss-20b`): OpenAI's names, "
        "each with `sequence_number`: `response.created`, `.in_progress`, "
        "`.output_item.added`/`.done`, `.content_part.added`/`.done`, "
        "`.reasoning_text.delta`/`.done`, `.output_text.delta`/`.done`, `.completed`; no "
        "`[DONE]` · UNVERIFIED (failure and tool-call events)",
        "Responses streaming event names and payloads are not documented by Groq.",
    ),
    "T1": (
        "VERIFIED",
        'Function tools: `tools` entries `{type: "function", function: {name, description, '
        "parameters}}`; at most **128** functions per request (both endpoints). Groq advises "
        "3–5 tools, 10–15 at most.",
    ),
    "T4": (
        "VERIFIED",
        'Tool calls: `finish_reason: "tool_calls"`; each call has `id`, `type: "function"`, '
        "`function.name`, `function.arguments` (a JSON **string**).",
    ),
    "T5": (
        "VERIFIED",
        'Tool result: a `role: "tool"` message whose `tool_call_id` must match the call\'s '
        '`id`; `content` is a string ("any string value"). Groq recommends returning '
        "structured data via `json.dumps`.",
    ),
    "T6": (
        "VERIFIED · VERIFIED live 2026-12-25 (twice, `openai/gpt-oss-20b`): with "
        '`tool_choice: "required"` and no tool call, 400 with `code: "tool_use_failed"` and '
        "`failed_generation` as a string; a call with invalid arguments was not provoked",
        "Groq validates generated tool calls: an invalid one returns **400** with "
        "`error.failed_generation` (reason, `tool_call_id`, attempted arguments). "
        "`disable_tool_validation: true` skips the check that the tool exists in `tools`.",
    ),
    "T8": (
        "VERIFIED",
        "Built-in tools (executed on Groq's servers) `browser_search`, `code_interpreter`: "
        '`openai/gpt-oss-20b`/`-120b` only, on Chat Completions too (`tools=[{"type": '
        '"browser_search"}]`). Not available on regional endpoints.',
    ),
    "T9": (
        "VERIFIED",
        "Tool use is not supported together with Structured Outputs.",
    ),
    "T10": (
        "VERIFIED live 2026-12-25: a returned `function_call` item replayed with a string "
        "`function_call_output` and the same `call_id` → 200 (once, `openai/gpt-oss-20b`) · "
        "UNVERIFIED (non-string output, missing items)",
        "Responses-API tool continuation (`function_call` / `function_call_output` items, "
        "`call_id`) is not described by Groq beyond \"fully compatible with OpenAI's "
        'Responses API".',
    ),
    "S2": (
        "VERIFIED · live 2026-12-25: `maxItems` not enforced (seven items where the strict "
        "schema allowed six, `openai/gpt-oss-20b`)",
        "`strict` defaults to `false` (best effort). `strict: true` uses constrained "
        "decoding and requires every property in `required` and `additionalProperties: "
        "false`; optional fields are not supported in strict mode.",
    ),
    "S3": (
        "VERIFIED",
        "`strict: true` models: `openai/gpt-oss-20b`, `openai/gpt-oss-120b`, "
        "`qwen/qwen3.8-27b`, `meta-models/muse-spark-open`. Best-effort models: those four "
        "plus `openai/gpt-oss-safeguard-20b`. Other models: JSON object mode only. (The "
        'page\'s comparison table still says strict is "GPT-OSS 20B, 120B" only; the model '
        "list wins.)",
    ),
    "S5": (
        "VERIFIED (unsupported) · CONTRADICTED live 2026-12-25 for streaming: `json_schema` "
        "with `stream: true` worked (once, `openai/gpt-oss-20b`) · VERIFIED live 2026-12-25 "
        'for tools: 400 "json mode cannot be combined with tool/function calling"',
        "Streaming and tool use are not supported with Structured Outputs.",
    ),
    "S6": (
        "VERIFIED",
        "JSON object mode works on all models, needs explicit JSON instructions in the "
        "prompt, and either returns valid JSON or an error.",
    ),
    "S8": (
        "VERIFIED",
        '`reasoning_format: "raw"` together with JSON mode or tool use returns **400** (the '
        "default switches to `parsed`/`hidden` in those modes).",
    ),
    "ST1": (
        "VERIFIED",
        "Chat `stream: true` sends data-only server-sent events and ends with `data: [DONE]`.",
    ),
    "ST3": (
        "VERIFIED (field) · VERIFIED live 2026-12-25 (2 streams, `openai/gpt-oss-20b`): HTTP "
        '200, then `event: error` with `data: {"error": {message, type, code, '
        "failed_generation, status_code}}` and no `[DONE]`; `x_groq.error` was not seen · "
        "UNVERIFIED (when `x_groq.error` is used)",
        'Mid-stream errors: chunks carry `x_groq.error`, "an error string indicating why a '
        'stream was stopped early". Whether an SSE `error` event is also sent, and what the '
        "HTTP status is, is not documented.",
    ),
    "E1": (
        "VERIFIED (docs) · VERIFIED live 2026-12-25, once each unless noted: some errors "
        "also carry `code` or `param`: 401 `invalid_api_key`, 404 "
        "`model_not_found`/`unknown_url`, 413 `request_too_large`, 429 `rate_limit_exceeded` "
        "(type `requests`, 6 times), 400 `tool_use_failed`/`json_validate_failed` · "
        "UNVERIFIED (422)",
        'Error body: `{"error": {"message": "...", "type": "invalid_request_error"}}`. '
        "Tool-validation errors add `failed_generation` (T6). No `code` field is documented.",
    ),
    "E3": (
        "VERIFIED",
        "Server errors (5xx) are not charged. 500: retry later; 502: retrying may help; 503: "
        '"wait before retrying".',
    ),
    "E5": (
        "VERIFIED",
        "Exceeding a limit returns **429**; `retry-after` (seconds) is set **only** on 429.",
    ),
    "E9": (
        "VERIFIED",
        "Groq's security guide recommends client-side rate limiting and exponential backoff "
        "with jitter for 429/5xx (its example caps a wait at 30 s and tries 5 times).",
    ),
    "E10": (
        "VERIFIED (body) · VERIFIED live 2026-12-25: an `x-request-id` header is sent too",
        "Request ID: returned in the body as `x_groq.id`. An `x-request-id` response header "
        "is not documented.",
    ),
    "M1": (
        "VERIFIED",
        "Production models are meant for production; preview models are for evaluation only "
        "and may be discontinued at short notice.",
    ),
    "M2": (
        "VERIFIED",
        "Decommissioned IDs fail after their shutdown date (e.g. `groq/compound`, "
        '`groq/compound-mini` on 21 Sep 2026: "requests to these model IDs will return '
        'errors"). Recent shutdowns: `qwen/qwen3.6-27b` (14 Sep 2026 → `qwen/qwen3.8-27b`), '
        "`llama-3.1-8b-instant` and `llama-3.3-70b-versatile` (16 Aug 2026, free/developer "
        "tiers only), `qwen/qwen3-32b`, `meta-llama/llama-4-scout-17b-16e-instruct` (17 Jul "
        "2026), `moonshotai/kimi-k2-instruct-0905` (15 Apr 2026), "
        "`meta-llama/llama-4-maverick-17b-128e-instruct` (9 Mar 2026), "
        "`meta-llama/llama-guard-4-12b` (5 Mar 2026), and older IDs listed on the "
        "deprecations page (`gemma2-9b-it`, `llama3-70b-8192`, `llama3-8b-8192`, "
        "`mixtral-8x7b-32768`, `deepseek-r1-distill-llama-70b`, `qwen-qwq-32b`, "
        "`mistral-saba-24b`, `moonshotai/kimi-k2-instruct`, …).",
    ),
    "M4": (
        "VERIFIED",
        "`reasoning_effort` values outside a model's supported set are rejected with "
        "**400**. GPT-OSS models do not accept `none`.",
    ),
    "M5": (
        "VERIFIED (rule) · VERIFIED live 2026-12-25: both together → 400 (once, "
        "`openai/gpt-oss-20b`) · UNVERIFIED (status of `reasoning_format` alone on GPT-OSS)",
        "`reasoning_format` (`hidden`, `raw`, `parsed`) and `include_reasoning` are mutually "
        "exclusive; `reasoning_format` is not supported on GPT-OSS models. The status code "
        "for either misuse is not stated.",
    ),
    "M6": (
        "VERIFIED",
        "`GET /models` is the live source of active model IDs; FlightCheck's catalogue (this "
        "table) is a dated snapshot.",
    ),
    "K3": (
        "VERIFIED",
        "Environment variables read: `GROQ_API_KEY` (key; error if missing), `GROQ_BASE_URL` "
        "(base URL), `GROQ_CUSTOM_HEADERS`.",
    ),
    "K4": (
        "VERIFIED",
        "**Default base URL is `https://api.groq.com`** (no `/openai/v1`); resource paths "
        "include the prefix (`/openai/v1/chat/completions`). So "
        '`Groq(base_url="https://api.groq.com/openai/v1")` would request '
        "`/openai/v1/openai/v1/…`. The OpenAI SDK, in contrast, needs the full `…/openai/v1` "
        "base URL.",
    ),
    "K5": (
        "VERIFIED",
        "Default timeout **60 s** total, **5 s** connect; default **2 retries**; back-off "
        "0.5 s initial, 8 s max.",
    ),
    "K6": (
        "VERIFIED",
        "Retries on 408, 409, 429 and ≥ 500, or when `x-should-retry: true`; never when "
        "`x-should-retry: false`. Honours `retry-after-ms` and `retry-after`. Sends "
        "`x-stainless-retry-count` on every request.",
    ),
}
# END GROQ_ROWS

# Rule / check ID → Groq contract rows (contract §4.2–§4.5 "Basis" columns). FC-RT-008,
# FC-RT-023 and FC-RT-060 have no Groq row (FlightCheck's own checks and recommendations). A4 is
# left out of FC-SEC-001: it quotes a key-shaped placeholder, which redaction would mangle.
GROQ_RULE_ROWS: dict[str, tuple[str, ...]] = {
    "FC-GQ-001": ("R4", "R5"),
    "FC-GQ-002": ("R3", "R4", "R6"),
    "FC-GQ-003": ("R9", "T8"),
    "FC-GQ-004": ("R4",),
    "FC-GQ-005": ("C6",),
    "FC-GQ-006": ("M1", "M2", "M6"),
    "FC-GQ-007": ("C2",),
    "FC-GQ-008": ("C4",),
    "FC-GQ-009": ("C5",),
    "FC-GQ-010": ("C6", "C9"),
    "FC-GQ-011": ("S3", "S5", "T9"),
    "FC-GQ-012": ("S2",),
    "FC-GQ-013": ("S6",),
    "FC-GQ-014": ("M4", "M5", "S8"),
    "FC-GQ-015": ("A1", "K4"),
    "FC-GQ-017": ("R14",),
    "FC-GQ-018": ("C7", "T1"),
    "FC-GQ-019": ("C10",),
    "FC-GEN-001": ("C11", "C12"),
    "FC-GEN-002": ("R10",),
    "FC-GEN-003": ("ST1", "ST3", "R15"),
    "FC-GEN-004": ("E1", "E3", "E5", "E9", "E10"),
    "FC-GEN-005": ("K5",),
    "FC-GEN-006": ("T4", "T6"),
    "FC-GEN-007": ("T5", "T10"),
    "FC-SEC-001": ("A3", "A9"),
    "FC-SEC-002": ("A9",),
    "FC-RT-002": ("R3", "R4"),
    "FC-RT-006": ("C6",),
    "FC-RT-007": ("C1", "M2", "M6"),
    "FC-RT-009": ("R5",),
    "FC-RT-011": ("T4",),
    "FC-RT-012": ("T4", "T5"),
    "FC-RT-013": ("T5", "T10"),
    "FC-RT-014": ("T5", "T10", "R3"),
    "FC-RT-015": ("R9", "T8"),
    "FC-RT-020": ("C11", "R10"),
    "FC-RT-022": ("T6",),
    "FC-RT-030": ("ST1", "ST3"),
    "FC-RT-040": ("E3",),
    "FC-RT-041": ("E9",),
    "FC-RT-044": ("E5", "K6"),
    "FC-RT-050": ("A3", "K3"),
}


def groq_row_line(row: str) -> str:
    """One Groq excerpt line: ``[<tag>] Groq <row>: <fact>``."""
    tag, fact = GROQ_ROWS[row]
    return f"[{tag}] Groq {row}: {fact}"


def topic_line(topic: str) -> str:
    """One excerpt line, labelled with its verification tag."""
    if topic in VERIFIED:
        return f"[VERIFIED] {topic}: {VERIFIED[topic]}"
    return f"{topic}: {UNVERIFIED[topic]}"


def excerpt_for(rule_id: str, contract: str = "bharatcode") -> str | None:
    """The contract excerpt for ``rule_id`` from ``contract`` (``bharatcode`` or ``groq``), or
    ``None`` when no documented row applies."""
    if contract == "groq":
        rows = GROQ_RULE_ROWS.get(rule_id)
        return "\n".join(groq_row_line(row) for row in rows) if rows else None
    topics = RULE_TOPICS.get(rule_id)
    if not topics:
        return None
    return "\n".join(topic_line(topic) for topic in topics)


def excerpts_for(rule_ids: Iterable[str], contract: str = "bharatcode") -> dict[str, str]:
    """``{rule_id: excerpt}`` for every ID that has one, in the given order."""
    out: dict[str, str] = {}
    for rule_id in rule_ids:
        text = excerpt_for(rule_id, contract)
        if text is not None:
            out[rule_id] = text
    return out
