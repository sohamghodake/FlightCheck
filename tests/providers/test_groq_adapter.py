"""GroqAdapter (phase G5, ADR-039): payloads, pre-flight, error mapping, every retry path,
x_groq.id capture, x_groq.error streams, raw_request and the registry.

No sockets and no real network (ADR-016): the in-process mock behind ``MockTransport`` (Groq
routes under ``/openai/v1``) or scripted transports. ``sleep`` is recorded, never slept.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from provider_bridge import FAKE_KEY, Sleeps, chunked, mock_transport, steps
from pydantic import SecretStr

from flightcheck.core.config import (
    GROQ_BASE_URL,
    FlightCheckConfig,
    ProviderConfig,
    RetryPolicy,
)
from flightcheck.core.errors import ConfigError, ErrorKind, NetworkDisabledError, ProviderError
from flightcheck.core.models import Endpoint
from flightcheck.mock.faults import MockAction as A
from flightcheck.providers.base import ChatRequest, FinishState, ResponsesRequest
from flightcheck.providers.groq import (
    GROQ_RETRY_STATUSES,
    GroqAdapter,
    groq_error_from_response,
    groq_request_id,
)
from flightcheck.providers.registry import build_adapter

MODEL = "openai/gpt-oss-20b"
CHAT = ChatRequest(model=MODEL, messages=[{"role": "user", "content": "hi"}], max_tokens=64)
REQ = ResponsesRequest(model=MODEL, input="hi", max_output_tokens=64)
OK_CHAT = {
    "id": "chatcmpl-1",
    "object": "chat.completion",
    "model": MODEL,
    "choices": [
        {"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}
    ],
    "usage": {"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4},
    "x_groq": {"id": "req_unit_1"},
}


def groq_config(api_key: str | None = FAKE_KEY, **overrides: Any) -> ProviderConfig:
    base = FlightCheckConfig().providers["groq"]
    return base.model_copy(
        update={"api_key": SecretStr(api_key) if api_key is not None else None, **overrides}
    )


def make(transport: httpx2.BaseTransport, **overrides: Any) -> tuple[GroqAdapter, Sleeps]:
    sleeps = Sleeps()
    adapter = GroqAdapter(
        groq_config(**overrides), transport=transport, sleep=sleeps, jitter=lambda: 1.0
    )
    return adapter, sleeps


Answer = tuple[int, Any, dict[str, str]] | Exception


def scripted(*answers: Answer) -> tuple[httpx2.MockTransport, list[httpx2.Request]]:
    """Answers in order (the last one repeats); an exception is raised by the transport."""
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        answer = answers[min(len(seen), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        status, body, headers = answer
        content = body if isinstance(body, bytes) else json.dumps(body).encode()
        return httpx2.Response(status, headers=headers, content=chunked(content, 9))

    return httpx2.MockTransport(handler), seen


def error(status: int, message: str = "nope", **extra: Any) -> dict[str, Any]:
    kind = "invalid_request_error" if status < 500 else "server_error"
    return {"error": {"message": message, "type": kind, **extra}}


def sent(request: httpx2.Request) -> dict[str, Any]:
    return json.loads(request.content)


# --- Construction and registry ---------------------------------------------------------------


def test_registry_builds_a_groq_adapter_for_kind_groq() -> None:
    transport, _ = scripted((200, OK_CHAT, {}))
    adapter = build_adapter(groq_config(), transport=transport)
    assert isinstance(adapter, GroqAdapter) and adapter.name == "groq"
    assert adapter.profile.provider == "groq"
    assert "GroqAdapter" in repr(adapter) and FAKE_KEY not in repr(adapter)


def test_missing_key_is_a_config_error_naming_groq_api_key() -> None:
    transport, _ = scripted((200, OK_CHAT, {}))
    with pytest.raises(ConfigError, match="GROQ_API_KEY"):
        GroqAdapter(groq_config(api_key=None), transport=transport)
    with pytest.raises(ConfigError):
        GroqAdapter(groq_config(api_key="   "), transport=transport)


def test_network_disabled_without_a_transport() -> None:
    with pytest.raises(NetworkDisabledError):
        GroqAdapter(groq_config())


def test_default_groq_profile_matches_contract_section_3() -> None:
    config = FlightCheckConfig().providers["groq"]
    assert config.base_url == GROQ_BASE_URL == "https://api.groq.com/openai/v1"
    assert config.api_key_env == "GROQ_API_KEY" and config.default_model == MODEL
    timeout = config.timeout
    assert (timeout.connect_s, timeout.read_s, timeout.write_s, timeout.pool_s) == (10, 60, 30, 10)
    retry = config.retry
    assert (retry.max_attempts, retry.base_delay_s, retry.max_delay_s) == (3, 1.0, 30.0)
    assert retry.retry_on == {
        ErrorKind.BUSY,
        ErrorKind.RATE_LIMITED,
        ErrorKind.SERVER,
        ErrorKind.CONNECTION,
    }
    assert GROQ_RETRY_STATUSES == {429, 500, 502, 503}


# --- Through the mock (Groq routes) ----------------------------------------------------------


def test_chat_completion_through_the_mock_captures_x_groq_id() -> None:
    bridge = mock_transport(steps(A.OK_TEXT))
    adapter, _ = make(bridge.transport)
    response = adapter.create_chat_completion(CHAT)
    request = bridge.requests[0]
    assert request.url.path == "/openai/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {FAKE_KEY}"
    body = sent(request)
    assert body["max_completion_tokens"] == 64 and "max_tokens" not in body  # C6
    assert "stream" not in body
    assert response.finish_state is FinishState.COMPLETE and response.text
    assert response.request_id and response.request_id.startswith("req_fc_mock_")
    assert response.request_id == response.raw["x_groq"]["id"]
    assert response.raw["_flightcheck_attempts"] == [{"attempt": 1, "outcome": "ok"}]


def test_chat_stream_through_the_mock_completes() -> None:
    bridge = mock_transport(steps(A.OK_TEXT))
    adapter, _ = make(bridge.transport)
    events = list(adapter.stream_chat_completion(CHAT))
    assert sent(bridge.requests[0])["stream"] is True
    assert events[-1].kind == "completed"
    assert "".join(e.text for e in events if e.kind == "text_delta")


def test_x_groq_error_chunk_ends_the_stream_as_stream_failed() -> None:
    bridge = mock_transport(steps((A.STREAM_FAIL_AFTER, {"n": 2})))
    adapter, _ = make(bridge.transport)
    events: list[Any] = []
    with pytest.raises(ProviderError) as caught:
        for event in adapter.stream_chat_completion(CHAT):
            events.append(event)
    # The first chunk carries the role and x_groq.id only (ST2): no text.
    assert [e.kind for e in events] == ["unknown", "text_delta", "text_delta", "failed"]
    assert events[-1].data["reason"] == "x_groq_error"
    assert caught.value.kind is ErrorKind.STREAM_FAILED
    assert "x_groq.error" in caught.value.message
    assert caught.value.request_id and caught.value.request_id.startswith("req_fc_mock_")


def test_responses_through_the_mock_omit_store() -> None:
    bridge = mock_transport(steps(A.OK_TEXT))
    adapter, _ = make(bridge.transport)
    response = adapter.create_response(REQ)
    body = sent(bridge.requests[0])
    assert bridge.requests[0].url.path == "/openai/v1/responses"
    assert "store" not in body and body["max_output_tokens"] == 64  # R5: default false
    assert response.finish_state is FinishState.COMPLETE


def test_list_models_through_the_mock() -> None:
    bridge = mock_transport()
    adapter, _ = make(bridge.transport)
    ids = {model.id for model in adapter.list_models()}
    assert MODEL in ids and bridge.requests[0].url.path == "/openai/v1/models"


def test_tool_validation_error_through_the_mock_is_a_labelled_bad_request() -> None:
    bridge = mock_transport(steps(A.TOOL_VALIDATION_ERROR))
    adapter, sleeps = make(bridge.transport)
    tool = {"type": "function", "function": {"name": "f", "parameters": {"type": "object"}}}
    with pytest.raises(ProviderError) as caught:
        adapter.create_chat_completion(CHAT.model_copy(update={"tools": [tool]}))
    assert caught.value.kind is ErrorKind.BAD_REQUEST and caught.value.http_status == 400
    assert "failed_generation" in caught.value.message and "T6" in caught.value.message
    assert sleeps == [] and len(bridge.requests) == 1  # a 4xx is never retried


# --- Retries -----------------------------------------------------------------------------------


def test_429_waits_for_retry_after_then_succeeds() -> None:
    transport, seen = scripted((429, error(429), {"retry-after": "2"}), (200, OK_CHAT, {}))
    adapter, sleeps = make(transport)
    response = adapter.create_chat_completion(CHAT)
    assert sleeps == [2.0]  # max(back-off 1 s, retry-after 2 s)
    assert len(seen) == 2 and response.request_id == "req_unit_1"
    attempts = response.raw["_flightcheck_attempts"]
    assert attempts[0]["outcome"] == "rate_limited" and attempts[0]["delay_s"] == 2.0


def test_429_with_retry_after_above_the_30_s_cap_stops_retrying() -> None:
    transport, seen = scripted((429, error(429), {"retry-after": "31"}), (200, OK_CHAT, {}))
    adapter, sleeps = make(transport)
    with pytest.raises(ProviderError) as caught:
        adapter.create_chat_completion(CHAT)
    assert sleeps == [] and len(seen) == 1
    assert caught.value.kind is ErrorKind.RATE_LIMITED
    assert "exceeds the limit" in caught.value.message


def test_429_without_retry_after_uses_back_off() -> None:
    transport, seen = scripted((429, error(429), {}), (200, OK_CHAT, {}))
    adapter, sleeps = make(transport)
    adapter.create_chat_completion(CHAT)
    assert sleeps == [1.0] and len(seen) == 2


@pytest.mark.parametrize("status", [500, 502, 503])
def test_server_errors_are_retried_with_exponential_back_off(status: int) -> None:
    transport, seen = scripted((status, error(status), {}))
    adapter, sleeps = make(transport)
    with pytest.raises(ProviderError) as caught:
        adapter.create_chat_completion(CHAT)
    assert len(seen) == 3 and sleeps == [1.0, 2.0]  # 1 s, then doubled (max 3 attempts)
    assert caught.value.http_status == status and "gave up after 3 attempts" in caught.value.message


def test_server_error_then_success() -> None:
    transport, seen = scripted((502, error(502), {}), (200, OK_CHAT, {}))
    adapter, sleeps = make(transport)
    assert adapter.create_chat_completion(CHAT).is_complete
    assert sleeps == [1.0] and len(seen) == 2


def test_back_off_is_capped_and_jittered() -> None:
    transport, _ = scripted((503, error(503), {}))
    sleeps = Sleeps()
    config = groq_config(retry=RetryPolicy(max_attempts=5, base_delay_s=1.0, max_delay_s=3.0))
    config.retry = config.retry.model_copy(
        update={"retry_on": FlightCheckConfig().providers["groq"].retry.retry_on}
    )
    adapter = GroqAdapter(config, transport=transport, sleep=sleeps, jitter=lambda: 1.1)
    with pytest.raises(ProviderError):
        adapter.create_chat_completion(CHAT)
    assert sleeps == pytest.approx([1.1, 2.2, 3.3, 3.3])


def test_connection_errors_are_retried() -> None:
    transport, seen = scripted(httpx2.ConnectError("refused"), (200, OK_CHAT, {}))
    adapter, sleeps = make(transport)
    assert adapter.create_chat_completion(CHAT).is_complete
    assert sleeps == [1.0] and len(seen) == 2


def test_timeouts_are_not_retried_and_hint_names_groq() -> None:
    transport, seen = scripted(httpx2.ReadTimeout("slow"))
    adapter, sleeps = make(transport)
    with pytest.raises(ProviderError) as caught:
        adapter.create_chat_completion(CHAT)
    assert caught.value.kind is ErrorKind.TIMEOUT and sleeps == [] and len(seen) == 1
    assert (
        caught.value.hint and "groq" in caught.value.hint and "BharatCode" not in caught.value.hint
    )


E2_NOT_RETRIED = [
    (400, ErrorKind.BAD_REQUEST),
    (401, ErrorKind.AUTH),
    (403, ErrorKind.FORBIDDEN),
    (404, ErrorKind.NOT_FOUND),
    (413, ErrorKind.BAD_REQUEST),
    (422, ErrorKind.UNPROCESSABLE),
    (424, ErrorKind.BAD_REQUEST),
    (498, ErrorKind.BAD_REQUEST),
    (499, ErrorKind.BAD_REQUEST),
    (504, ErrorKind.SERVER),
]


@pytest.mark.parametrize(("status", "kind"), E2_NOT_RETRIED)
def test_documented_statuses_outside_the_retry_set_are_not_retried(
    status: int, kind: ErrorKind
) -> None:
    transport, seen = scripted((status, error(status, "why"), {}), (200, OK_CHAT, {}))
    adapter, sleeps = make(transport)
    with pytest.raises(ProviderError) as caught:
        adapter.create_chat_completion(CHAT)
    assert caught.value.kind is kind and caught.value.http_status == status
    assert caught.value.retryable is False and sleeps == [] and len(seen) == 1
    assert caught.value.message.startswith(f"groq answered HTTP {status} ({kind.value}) [")


@pytest.mark.parametrize(
    ("status", "hint"),
    [(401, "GROQ_API_KEY"), (403, "A7"), (404, "M6"), (413, "E2"), (429, "E5"), (498, "flex")],
)
def test_status_hints_cite_the_contract(status: int, hint: str) -> None:
    exc = groq_error_from_response(status, httpx2.Headers(), json.dumps(error(status)))
    assert exc.hint and hint in exc.hint


# --- Error mapping ---------------------------------------------------------------------------


def test_error_message_names_type_and_an_undocumented_code_when_present() -> None:
    body = error(404, "The model `x` does not exist", code="model_not_found")
    exc = groq_error_from_response(404, httpx2.Headers(), json.dumps(body))
    assert exc.kind is ErrorKind.NOT_FOUND
    assert "[invalid_request_error, model_not_found]" in exc.message
    assert "does not exist" in exc.message


def test_status_decides_the_kind_not_the_body() -> None:
    # A body that says rate limit does not turn a 400 into RATE_LIMITED (status first, §2).
    body = {"error": {"message": "rate limit", "type": "rate_limit_exceeded"}}
    exc = groq_error_from_response(400, httpx2.Headers(), json.dumps(body))
    assert exc.kind is ErrorKind.BAD_REQUEST and exc.retryable is False


def test_non_json_and_odd_error_bodies() -> None:
    assert "plain text" in groq_error_from_response(500, httpx2.Headers(), "plain text").message
    assert "(empty body)" in groq_error_from_response(502, httpx2.Headers(), "").message
    assert "oops" in groq_error_from_response(400, httpx2.Headers(), '{"error": "oops"}').message
    exc = groq_error_from_response(400, httpx2.Headers(), '{"error": {"type": 5}}')
    assert "[" not in exc.message.split(":")[0]


def test_error_text_is_redacted() -> None:
    planted = "gsk_" + "PLANTEDERRORKEY000001"
    exc = groq_error_from_response(401, httpx2.Headers(), json.dumps(error(401, f"bad {planted}")))
    assert planted not in exc.message and "gsk_" in exc.message


def test_x_request_id_header_is_used_when_present() -> None:
    headers = {"x-request-id": "req_header_1"}
    transport, _ = scripted((200, {**OK_CHAT, "x_groq": {}}, headers))
    adapter, _ = make(transport)
    assert adapter.create_chat_completion(CHAT).request_id == "req_header_1"
    exc = groq_error_from_response(400, httpx2.Headers(headers), json.dumps(error(400)))
    assert exc.request_id == "req_header_1" and "req_header_1" in exc.message


def test_groq_request_id_prefers_the_body() -> None:
    headers = httpx2.Headers({"x-request-id": "req_header"})
    assert groq_request_id({"x_groq": {"id": "req_body"}}, headers) == "req_body"
    assert groq_request_id({"x_groq": "odd"}, headers) == "req_header"
    assert groq_request_id(None) is None


# --- Pre-flight (no request is sent) ---------------------------------------------------------

REFUSED: list[tuple[Callable[[], Any], ErrorKind, str]] = [
    (
        lambda: CHAT.model_copy(update={"extra_body": {"logprobs": True}}),
        ErrorKind.UNSUPPORTED_CAPABILITY,
        "C2",
    ),
    (
        lambda: CHAT.model_copy(update={"extra_body": {"top_logprobs": 2}}),
        ErrorKind.UNSUPPORTED_CAPABILITY,
        "C2",
    ),
    (lambda: CHAT.model_copy(update={"extra_body": {"n": 2}}), ErrorKind.BAD_REQUEST, "C4"),
    (lambda: CHAT.model_copy(update={"reasoning_effort": "none"}), ErrorKind.BAD_REQUEST, "M4"),
    (
        lambda: CHAT.model_copy(
            update={
                "extra_body": {
                    "reasoning_format": "raw",
                    "response_format": {"type": "json_object"},
                }
            }
        ),
        ErrorKind.BAD_REQUEST,
        "S8",
    ),
    (lambda: CHAT.model_copy(update={"model": " "}), ErrorKind.BAD_REQUEST, "C1"),
]


@pytest.mark.parametrize(("build", "kind", "row"), REFUSED)
def test_chat_preflight_refuses_documented_400s_locally(
    build: Callable[[], ChatRequest], kind: ErrorKind, row: str
) -> None:
    transport, seen = scripted((200, OK_CHAT, {}))
    adapter, _ = make(transport)
    with pytest.raises(ProviderError) as caught:
        adapter.create_chat_completion(build())
    assert seen == [] and caught.value.kind is kind and caught.value.http_status is None
    assert caught.value.message.startswith("Not sent to Groq") and row in caught.value.message
    with pytest.raises(ProviderError):
        adapter.stream_chat_completion(build())  # refused when called, before iteration
    assert seen == []


@pytest.mark.parametrize(
    "extra", [{"previous_response_id": "resp_1"}, {"include": ["x"]}, {"prompt": {"id": "p"}}]
)
def test_responses_preflight_refuses_unsupported_parameters(extra: dict[str, Any]) -> None:
    transport, seen = scripted((200, {}, {}))
    adapter, _ = make(transport)
    with pytest.raises(ProviderError) as caught:
        adapter.create_response(REQ.model_copy(update={"extra_body": extra}))
    assert seen == [] and caught.value.kind is ErrorKind.UNSUPPORTED_CAPABILITY


def test_store_true_is_sent_only_to_be_refused() -> None:
    transport, seen = scripted((200, {}, {}))
    adapter, _ = make(transport)
    assert adapter.responses_payload(REQ.model_copy(update={"store": True}))["store"] is True
    with pytest.raises(ProviderError, match="R5"):
        adapter.create_response(REQ.model_copy(update={"store": True}))
    assert seen == []


def test_preflight_lists_violations_without_raising() -> None:
    transport, _ = scripted((200, {}, {}))
    adapter, _ = make(transport)
    assert adapter.preflight({"model": MODEL, "messages": []}, Endpoint.CHAT_COMPLETIONS) == []
    problems = adapter.preflight({"model": MODEL, "n": 3}, Endpoint.CHAT_COMPLETIONS)
    assert len(problems) == 1 and "C4" in problems[0]


def test_logprobs_false_is_not_refused() -> None:
    # FC-GQ-007's reading of C2: False asks for nothing ([UNVERIFIED] until probed).
    transport, seen = scripted((200, OK_CHAT, {}))
    adapter, _ = make(transport)
    adapter.create_chat_completion(CHAT.model_copy(update={"extra_body": {"logprobs": False}}))
    assert len(seen) == 1


# --- Payloads ----------------------------------------------------------------------------------


def test_budget_above_the_model_maximum_is_clamped_with_a_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    transport, seen = scripted((200, OK_CHAT, {}))
    adapter, _ = make(transport)
    with caplog.at_level(logging.WARNING, logger="flightcheck"):
        adapter.create_chat_completion(CHAT.model_copy(update={"max_tokens": 70_000}))
    assert sent(seen[0])["max_completion_tokens"] == 65_536
    assert "clamped to 65536" in caplog.text
    qwen = adapter.chat_payload(
        ChatRequest(model="qwen/qwen3.8-27b", messages=[], max_tokens=20_000)
    )
    assert qwen["max_completion_tokens"] == 16_384
    unknown = adapter.chat_payload(ChatRequest(model="x/unknown", messages=[], max_tokens=70_000))
    assert unknown["max_completion_tokens"] == 70_000  # not in the catalogue: left alone
    extra = adapter.chat_payload(
        ChatRequest(model=MODEL, messages=[], extra_body={"max_tokens": 99_999})
    )
    assert extra["max_tokens"] == 65_536
    responses = adapter.responses_payload(REQ.model_copy(update={"max_output_tokens": 70_000}))
    assert responses["max_output_tokens"] == 65_536


def test_chat_payload_typed_fields_win_and_stream_is_controlled() -> None:
    transport, _ = scripted((200, OK_CHAT, {}))
    adapter, _ = make(transport)
    req = CHAT.model_copy(
        update={
            "reasoning_effort": "low",
            "extra_body": {
                "model": "other",
                "stream": True,
                "max_tokens": 5,
                "include_reasoning": False,
            },
        }
    )
    payload = adapter.chat_payload(req)
    assert payload["model"] == MODEL and "stream" not in payload and "max_tokens" not in payload
    assert payload["max_completion_tokens"] == 64 and payload["reasoning_effort"] == "low"
    assert payload["include_reasoning"] is False
    assert adapter.chat_payload(req, stream=True)["stream"] is True


def test_responses_payload_mapping() -> None:
    transport, _ = scripted((200, {}, {}))
    adapter, _ = make(transport)
    fmt = {"type": "json_schema", "name": "x", "schema": {"type": "object"}, "strict": True}
    req = ResponsesRequest(
        model=MODEL, input="hi", instructions="be brief", text_format=fmt, reasoning_effort="low"
    )
    payload = adapter.responses_payload(req, stream=True)
    assert payload["text"] == {"format": fmt} and payload["reasoning"] == {"effort": "low"}
    assert payload["instructions"] == "be brief" and payload["stream"] is True


def test_model_warnings(caplog: pytest.LogCaptureFixture) -> None:
    transport, _ = scripted((200, OK_CHAT, {}))
    adapter, _ = make(transport)
    with caplog.at_level(logging.INFO, logger="flightcheck"):
        for model in (
            "mixtral-8x7b-32768",
            "x/unknown",
            "qwen/qwen3.8-27b",
            "minimaxai/minimax-m2.7",
        ):
            adapter.preflight({"model": model, "messages": []}, Endpoint.CHAT_COMPLETIONS)
            adapter.preflight({"model": model, "messages": []}, Endpoint.CHAT_COMPLETIONS)
    text = caplog.text
    assert "decommissioned" in text and "M2" in text
    assert "not in FlightCheck's dated Groq catalogue" in text and "M6" in text
    assert "preview model" in text and "Enterprise only" in text
    assert text.count("decommissioned") == 1  # once per adapter and model


# --- raw_request (the live probe's door) -------------------------------------------------------


def test_raw_request_returns_errors_and_redacts() -> None:
    planted = "gsk_" + "PLANTEDRAWKEY0000002"
    transport, seen = scripted(
        (400, error(400, f"bad {planted}"), {"x-ratelimit-limit-requests": "1000"})
    )
    adapter, _ = make(transport)
    raw = adapter.raw_request(
        "POST",
        "chat/completions",
        {"model": MODEL, "logprobs": True, "messages": []},
        allow_contract_violation=True,
    )
    assert (
        raw.http_status == 400 and planted not in raw.text and planted not in json.dumps(raw.body)
    )
    assert raw.headers["x-ratelimit-limit-requests"] == "1000" and len(seen) == 1


def test_raw_request_refuses_contract_violations_unless_allowed() -> None:
    transport, seen = scripted((200, OK_CHAT, {}))
    adapter, _ = make(transport)
    with pytest.raises(ProviderError):
        adapter.raw_request("POST", "chat/completions", {"model": MODEL, "n": 2, "messages": []})
    assert seen == []


@pytest.mark.parametrize("path", ["https://evil.example/x", "//evil.example/x", "../x", "a\\b"])
def test_raw_request_stays_under_the_base_url(path: str) -> None:
    transport, seen = scripted((200, {}, {}))
    adapter, _ = make(transport)
    with pytest.raises(ProviderError):
        adapter.raw_request("GET", path)
    assert seen == []


def test_raw_request_key_override_and_get() -> None:
    transport, seen = scripted((401, error(401), {}))
    adapter, _ = make(transport)
    invalid = "fc-probe-" + "invalid-key"
    raw = adapter.raw_request("GET", "models", api_key_override=invalid)
    assert raw.http_status == 401 and seen[0].headers["authorization"] == f"Bearer {invalid}"
    assert seen[0].url.host == "api.groq.com" and seen[0].content == b""


# --- groq_chat_events (ST3) ------------------------------------------------------------------


def _messages(*chunks: Any) -> list[Any]:
    from flightcheck.providers.sse import parse_sse

    lines: list[str] = []
    for chunk in chunks:
        lines += [f"data: {chunk if isinstance(chunk, str) else json.dumps(chunk)}", ""]
    return list(parse_sse(lines))


def _delta(text: str, finish: str | None = None) -> dict[str, Any]:
    return {"choices": [{"index": 0, "delta": {"content": text}, "finish_reason": finish}]}


def test_groq_chat_events_error_wins_over_content_and_finish() -> None:
    from flightcheck.providers.sse import groq_chat_events

    both = {**_delta("x", "stop"), "x_groq": {"id": "req_1", "error": "stopped early"}}
    events = list(groq_chat_events(_messages(_delta("a"), both, "[DONE]")))
    assert [e.kind for e in events] == ["text_delta", "failed"]
    assert events[-1].data["reason"] == "x_groq_error"
    assert events[-1].data["x_groq"]["error"] == "stopped early"


def test_groq_chat_events_is_chat_events_without_an_error() -> None:
    from flightcheck.providers.sse import chat_events, groq_chat_events

    for chunks in (
        (_delta("a"), _delta("b", "stop")),
        (_delta("a"), "[DONE]"),
        (_delta("a"),),
        ({**_delta("a"), "x_groq": {"id": "req_1", "error": ""}}, _delta("", "length")),
        ({**_delta("a"), "x_groq": {"id": "req_1", "error": None}}, _delta("", "stop")),
    ):
        expected = [(e.kind, e.data.get("reason")) for e in chat_events(_messages(*chunks))]
        actual = [(e.kind, e.data.get("reason")) for e in groq_chat_events(_messages(*chunks))]
        assert actual == expected


def test_groq_chat_events_stops_at_finish_before_a_later_error() -> None:
    from flightcheck.providers.sse import groq_chat_events

    late = {"choices": [], "x_groq": {"error": "late"}}
    events = list(groq_chat_events(_messages(_delta("a", "stop"), late)))
    assert [e.kind for e in events] == ["text_delta", "completed"]


def test_stream_error_object_is_described() -> None:
    body = b'data: {"choices":[],"x_groq":{"id":"req_s","error":{"message":"capacity"}}}\n\n'
    transport, _ = scripted((200, body, {"content-type": "text/event-stream"}))
    adapter, _ = make(transport)
    with pytest.raises(ProviderError) as caught:
        list(adapter.stream_chat_completion(CHAT))
    assert "capacity" in caught.value.message and caught.value.request_id == "req_s"


def test_the_error_event_groq_sent_live_ends_the_stream() -> None:
    """ST3 as observed on 2026-12-25: ``event: error`` with an error object, no ``[DONE]``."""
    from flightcheck.providers.sse import groq_chat_events, parse_sse

    error = {
        "message": "Failed to generate JSON.",
        "type": "invalid_request_error",
        "code": "json_validate_failed",
        "failed_generation": "{",
        "status_code": 400,
    }
    chunk = {"choices": [{"index": 0, "delta": {"content": "{"}, "finish_reason": None}]}
    lines = [f"data: {json.dumps(chunk)}", "", "event: error"]
    lines += [f"data: {json.dumps({'error': error})}", ""]
    events = list(groq_chat_events(parse_sse(lines)))
    assert [e.kind for e in events] == ["text_delta", "failed"]
    assert events[-1].data["error"]["code"] == "json_validate_failed"


def test_the_budget_clamp_starts_right_above_the_maximum() -> None:
    from flightcheck.providers.groq import clamp_budget

    model = "openai/gpt-oss-20b"  # 65,536: the limit Groq named in its live 400
    assert clamp_budget(model, "max_completion_tokens", 65_536) == 65_536
    assert clamp_budget(model, "max_completion_tokens", 65_537) == 65_536
