"""The OpenAI-shaped half of an adapter: raw HTTP over httpx2 (ADR-003), synchronous (ADR-016).

:class:`OpenAIShapedAdapter` holds what does not depend on the provider: sending and retrying,
normalising ``/responses`` and ``/chat/completions`` bodies, and driving SSE streams. A subclass
supplies the payloads, the pre-flight checks and the error mapping
(:class:`~flightcheck.providers.groq.GroqAdapter` is the only one, ADR-040).

- ``status: "incomplete"`` / ``finish_reason: "length"`` → ``TRUNCATED`` and tool calls marked
  incomplete;
- streams end only on a terminal event; ``response.failed`` and EOF without a terminal event
  are yielded as ``failed`` and then raised as ``ProviderError(STREAM_FAILED)``.

Every exception an operation raises is a :class:`ProviderError` with a redacted message.
Construction raises :class:`NetworkDisabledError` under ``FLIGHTCHECK_NO_NETWORK`` unless a
transport is injected, and :class:`ConfigError` when the API key is not set.
"""

from __future__ import annotations

import json
import time
from abc import abstractmethod
from collections.abc import Callable, Iterable, Iterator
from typing import Any

import httpx2
from pydantic import ValidationError

from flightcheck.core.capabilities import Capability, CapabilityProfile, SupportLevel
from flightcheck.core.config import ProviderConfig
from flightcheck.core.contract import Violation
from flightcheck.core.errors import ConfigError, ErrorKind, ProviderError
from flightcheck.core.models import Endpoint
from flightcheck.core.redact import redact_obj
from flightcheck.providers.base import (
    ChatRequest,
    FinishState,
    ModelInfo,
    NormalizedResponse,
    ProviderAdapter,
    ResponsesRequest,
    StreamEvent,
    ToolCall,
    Usage,
    chat_finish_state,
    responses_finish_state,
)
from flightcheck.providers.http import (
    HTTPX_ERRORS,
    build_client,
    error_from_transport,
    parse_json_body,
    request_id_of,
    send_with_retry,
)
from flightcheck.providers.sse import (
    DONE_WITHOUT_FINISH_REASON,
    EOF_REASON,
    ERROR_CHUNK_REASON,
    UNRECOGNISED_FINISH_REASON,
    SSEMessage,
    SSEProtocolError,
    iter_sse_lines,
    parse_sse,
    responses_events,
)

__all__ = ["OpenAIShapedAdapter", "capabilities_used", "safe_path"]

_EOF_MESSAGES = {
    EOF_REASON: "the stream ended without a terminal event",
    DONE_WITHOUT_FINISH_REASON: "the stream sent [DONE] without any finish_reason",
}
_NORMALISE_ERRORS = (KeyError, IndexError, TypeError, ValueError, AttributeError, ValidationError)
_Mapper = Callable[[Iterable[SSEMessage]], Iterator[StreamEvent]]


def _int_or_none(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _contains_type(value: Any, wanted: str, depth: int = 0) -> bool:
    if depth > 20:
        return False
    if isinstance(value, dict):
        if value.get("type") == wanted:
            return True
        return any(_contains_type(child, wanted, depth + 1) for child in value.values())
    if isinstance(value, list):
        return any(_contains_type(child, wanted, depth + 1) for child in value)
    return False


def _has_function_tools(tools: Any) -> bool:
    return isinstance(tools, list) and any(
        isinstance(tool, dict) and tool.get("type") == "function" for tool in tools
    )


def capabilities_used(payload: dict[str, Any], endpoint: Endpoint) -> list[Capability]:
    """The capabilities a request payload relies on (documented-unsupported features are
    covered by the contract checks instead)."""
    stream = payload.get("stream") is True
    used: list[Capability] = []
    if endpoint is Endpoint.RESPONSES:
        used.append(Capability.RESPONSES_API)
        if stream:
            used.append(Capability.STREAM_RESPONSES)
        text = payload.get("text")
        if isinstance(text, dict) and text.get("format") is not None:
            used.append(Capability.STRUCTURED_OUTPUT_TEXT_FORMAT)
        reasoning = payload.get("reasoning")
        if isinstance(reasoning, dict) and reasoning.get("effort") == "none":
            used.append(Capability.REASONING_EFFORT_NONE)
        if _contains_type(payload.get("input"), "input_image"):
            used.append(Capability.IMAGE_INPUT)
    else:
        used.append(Capability.CHAT_COMPLETIONS)
        if stream:
            used.append(Capability.STREAM_CHAT)
        if payload.get("response_format") is not None:
            used.append(Capability.STRUCTURED_OUTPUT_RESPONSE_FORMAT)
        if payload.get("reasoning_effort") == "none":
            used.append(Capability.REASONING_EFFORT_NONE)
    if _has_function_tools(payload.get("tools")):
        used.append(Capability.FUNCTION_TOOLS)
    return used


def safe_path(path: str) -> str:
    """A path relative to the base URL. Absolute URLs, ``//host`` and ``..`` are refused so the
    key can only ever go to the configured host."""
    relative = path.lstrip("/")
    first = relative.split("/")[0].split("?")[0]
    if (
        ":" in first  # a scheme ("https:", "mailto:") that httpx2 would silently drop
        or path.startswith("//")
        or "\\" in path
        or any(part == ".." for part in relative.split("?")[0].split("/"))
    ):
        raise ProviderError(
            ErrorKind.BAD_REQUEST, "raw_request needs a path relative to the provider base URL."
        )
    return relative


class OpenAIShapedAdapter(ProviderAdapter):
    """Synchronous client for an OpenAI-shaped API. ``transport`` and ``sleep`` are injected by
    tests (ADR-016); ``jitter`` returns the back-off multiplier (default uniform 0.8–1.2)."""

    def __init__(
        self,
        config: ProviderConfig,
        profile: CapabilityProfile,
        transport: httpx2.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        *,
        jitter: Callable[[], float] | None = None,
    ) -> None:
        self.config = config
        self.profile = profile
        self._sleep = sleep
        self._jitter = jitter
        self._client = build_client(config.base_url, config.api_key, config.timeout, transport)
        if config.api_key is None or not config.api_key.get_secret_value().strip():
            self._client.close()
            raise ConfigError(
                f"No API key for provider '{config.name}': {config.api_key_env} is not set.",
                hint=f"Export {config.api_key_env} in the environment (never in a file).",
            )

    def __repr__(self) -> str:
        config = self.config
        return f"{type(self).__name__}(name={config.name!r}, base_url={config.base_url!r})"

    def close(self) -> None:
        self._client.close()

    # --- What a subclass supplies --------------------------------------------------------------

    @abstractmethod
    def responses_payload(self, req: ResponsesRequest, *, stream: bool = False) -> dict[str, Any]:
        """The ``/responses`` JSON body."""

    @abstractmethod
    def chat_payload(self, req: ChatRequest, *, stream: bool = False) -> dict[str, Any]:
        """The ``/chat/completions`` JSON body."""

    @abstractmethod
    def _violations(self, payload: dict[str, Any], endpoint: Endpoint) -> list[Violation]:
        """Documented contract violations in ``payload``."""

    @abstractmethod
    def _warn_about_model(self, model: Any) -> None:
        """Log a warning (once per model) for a model outside the documented catalogue."""

    @abstractmethod
    def _enforce(self, payload: dict[str, Any], endpoint: Endpoint) -> None:
        """Refuse locally, before any network call, what the contract or profile rules out."""

    @abstractmethod
    def _error_for(self, status: int, headers: httpx2.Headers, body_text: str) -> ProviderError:
        """The :class:`ProviderError` for a non-2xx answer."""

    # --- Pre-flight -------------------------------------------------------------------------

    def preflight(self, payload: dict[str, Any], endpoint: Endpoint) -> list[str]:
        """Contract violations in ``payload``; empty = OK.
        Also logs a warning for a model outside the documented catalogue."""
        self._warn_about_model(payload.get("model"))
        return [violation.message for violation in self._violations(payload, endpoint)]

    def unverified_capabilities(
        self, payload: dict[str, Any], endpoint: Endpoint
    ) -> list[Capability]:
        """Capabilities the payload uses that are only ``unknown`` or user-``declared``."""
        unverified = {SupportLevel.UNKNOWN, SupportLevel.DECLARED}
        return [
            cap
            for cap in capabilities_used(payload, endpoint)
            if self.profile.level(cap) in unverified
        ]

    # --- HTTP -------------------------------------------------------------------------------

    @staticmethod
    def _encode(payload: dict[str, Any]) -> bytes:
        try:
            return json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise ProviderError(
                ErrorKind.BAD_REQUEST,
                f"The request payload is not JSON-serialisable ({type(exc).__name__}).",
            ) from None

    def _send(
        self,
        method: str,
        path: str,
        content: bytes | None,
        *,
        stream: bool = False,
    ) -> httpx2.Response:
        """One attempt: send, and raise :class:`ProviderError` for non-2xx answers."""
        headers = {"content-type": "application/json"} if content is not None else {}
        if stream:
            headers["accept"] = "text/event-stream"
        try:
            request = self._client.build_request(method, path, content=content, headers=headers)
            response = self._client.send(request, stream=stream)
        except HTTPX_ERRORS as exc:
            raise error_from_transport(exc, provider=self.name) from exc
        if 200 <= response.status_code < 300:
            return response
        try:
            text = response.read().decode("utf-8", errors="replace") if stream else response.text
        except HTTPX_ERRORS:
            text = ""
        finally:
            response.close()
        raise self._error_for(response.status_code, response.headers, text)

    def _request_json(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None,
        attempts: list[dict[str, Any]],
    ) -> tuple[dict[str, Any], httpx2.Response]:
        content = self._encode(payload) if payload is not None else None
        response = send_with_retry(
            lambda: self._send(method, path, content),
            self.config.retry,
            self._sleep,
            attempts=attempts,
            **({"jitter": self._jitter} if self._jitter else {}),
        )
        return parse_json_body(response, provider=self.name), response

    def _malformed(self, response: httpx2.Response, exc: Exception) -> ProviderError:
        request_id = request_id_of(response)
        detail = f"{type(exc).__name__}: {exc}"
        message = (
            f"{self.name} answered HTTP {response.status_code} with an unexpected body ({detail})"
        )
        if request_id:
            message += f" (x-request-id: {request_id})"
        return ProviderError(
            ErrorKind.MALFORMED_RESPONSE,
            message,
            http_status=response.status_code,
            request_id=request_id,
        )

    # --- Operations -------------------------------------------------------------------------

    def list_models(self) -> list[ModelInfo]:
        # OpenAI's list shape: {"data": [{"id": ...}]}.
        attempts: list[dict[str, Any]] = []
        body, response = self._request_json("GET", "models", None, attempts)
        try:
            data = body["data"]
            if not isinstance(data, list):
                raise TypeError("data is not a list")
            return [ModelInfo(id=item["id"], raw=redact_obj(item)) for item in data]
        except _NORMALISE_ERRORS as exc:
            raise self._malformed(response, exc) from None

    def create_response(self, req: ResponsesRequest) -> NormalizedResponse:
        payload = self.responses_payload(req)
        self._enforce(payload, Endpoint.RESPONSES)
        attempts: list[dict[str, Any]] = []
        body, response = self._request_json("POST", "responses", payload, attempts)
        try:
            return self._normalise_responses(body, response, payload, attempts)
        except _NORMALISE_ERRORS as exc:
            raise self._malformed(response, exc) from None

    def create_chat_completion(self, req: ChatRequest) -> NormalizedResponse:
        payload = self.chat_payload(req)
        self._enforce(payload, Endpoint.CHAT_COMPLETIONS)
        attempts: list[dict[str, Any]] = []
        body, response = self._request_json("POST", "chat/completions", payload, attempts)
        try:
            return self._normalise_chat(body, response, payload, attempts)
        except _NORMALISE_ERRORS as exc:
            raise self._malformed(response, exc) from None

    def stream_response(self, req: ResponsesRequest) -> Iterator[StreamEvent]:
        """Pre-flight runs now; the request is sent when iteration starts."""
        payload = self.responses_payload(req, stream=True)
        self._enforce(payload, Endpoint.RESPONSES)
        return self._stream("responses", payload, responses_events)

    # --- Normalisation ----------------------------------------------------------------------

    def _result(
        self,
        endpoint: Endpoint,
        body: dict[str, Any],
        response: httpx2.Response,
        payload: dict[str, Any],
        attempts: list[dict[str, Any]],
        **fields: Any,
    ) -> NormalizedResponse:
        model = body.get("model")
        raw = redact_obj(body)
        raw["_flightcheck_attempts"] = attempts
        return NormalizedResponse(
            provider=self.name,
            endpoint=endpoint,
            model=model if isinstance(model, str) else payload["model"],
            http_status=response.status_code,
            request_id=request_id_of(response),
            raw=raw,
            unverified_capabilities=self.unverified_capabilities(payload, endpoint),
            **fields,
        )

    def _normalise_responses(
        self,
        body: dict[str, Any],
        response: httpx2.Response,
        payload: dict[str, Any],
        attempts: list[dict[str, Any]],
    ) -> NormalizedResponse:
        output = body["output"]
        if not isinstance(output, list):
            raise TypeError("output is not a list")
        texts: list[str] = []
        calls: list[tuple[Any, Any, Any, Any]] = []
        for item in output:
            if not isinstance(item, dict):
                raise TypeError("an output item is not an object")
            if item.get("type") == "message":
                for part in item.get("content") or []:
                    if isinstance(part, dict) and part.get("type") == "output_text":
                        text = part["text"]
                        if not isinstance(text, str):
                            raise TypeError("output_text.text is not a string")
                        texts.append(text)
            elif item.get("type") == "function_call":
                calls.append((item["call_id"], item["name"], item["arguments"], item.get("status")))
        status = body.get("status")
        state = responses_finish_state(status, bool(calls))
        details = body.get("incomplete_details")
        reason = details.get("reason") if isinstance(details, dict) else None
        detail = reason if isinstance(reason, str) else status if isinstance(status, str) else None
        tool_calls = [
            ToolCall(
                call_id=call_id,
                name=name,
                arguments_raw=arguments,
                complete=state is FinishState.TOOL_CALLS and item_status in (None, "completed"),
            )
            for call_id, name, arguments, item_status in calls
        ]
        usage = body.get("usage")
        return self._result(
            Endpoint.RESPONSES,
            body,
            response,
            payload,
            attempts,
            text="".join(texts),
            tool_calls=tool_calls,
            finish_state=state,
            finish_detail=detail,
            usage=self._usage(usage, "input_tokens", "output_tokens", "output_tokens_details"),
        )

    def _normalise_chat(
        self,
        body: dict[str, Any],
        response: httpx2.Response,
        payload: dict[str, Any],
        attempts: list[dict[str, Any]],
    ) -> NormalizedResponse:
        choices = body["choices"]
        if not isinstance(choices, list) or not choices:
            raise ValueError("choices is empty or not a list")
        choice = choices[0]
        message = choice["message"]
        content = message.get("content")
        if content is not None and not isinstance(content, str):
            raise TypeError("message.content is not a string")
        raw_calls = message.get("tool_calls") or []
        if not isinstance(raw_calls, list):
            raise TypeError("message.tool_calls is not a list")
        finish = choice.get("finish_reason")
        state = chat_finish_state(finish, bool(raw_calls))
        tool_calls = [
            ToolCall(
                call_id=call["id"],
                name=call["function"]["name"],
                arguments_raw=call["function"]["arguments"],
                complete=state is FinishState.TOOL_CALLS,
            )
            for call in raw_calls
        ]
        return self._result(
            Endpoint.CHAT_COMPLETIONS,
            body,
            response,
            payload,
            attempts,
            text=content or "",
            tool_calls=tool_calls,
            finish_state=state,
            finish_detail=finish if isinstance(finish, str) else None,
            usage=self._usage(
                body.get("usage"), "prompt_tokens", "completion_tokens", "completion_tokens_details"
            ),
        )

    @staticmethod
    def _usage(usage: Any, input_key: str, output_key: str, details_key: str) -> Usage | None:
        # Missing or odd values become None rather than an error.
        if not isinstance(usage, dict):
            return None
        details = usage.get(details_key)
        reasoning = details.get("reasoning_tokens") if isinstance(details, dict) else None
        return Usage(
            input_tokens=_int_or_none(usage.get(input_key)),
            output_tokens=_int_or_none(usage.get(output_key)),
            reasoning_tokens=_int_or_none(reasoning),
        )

    # --- Streaming --------------------------------------------------------------------------

    def _open_stream(self, path: str, content: bytes) -> httpx2.Response:
        response = self._send("POST", path, content, stream=True)
        content_type = response.headers.get("content-type", "")
        if content_type.split(";")[0].strip().lower() == "application/json":
            # The server ignored stream:true. Only an explicit JSON answer is refused; any other
            # content type is read as SSE.
            request_id = request_id_of(response)
            response.close()
            raise ProviderError(
                ErrorKind.MALFORMED_RESPONSE,
                f"{self.name} answered a stream request with JSON instead of SSE"
                + (f" (x-request-id: {request_id})" if request_id else ""),
                http_status=response.status_code,
                request_id=request_id,
            )
        return response

    def _stream(self, path: str, payload: dict[str, Any], mapper: _Mapper) -> Iterator[StreamEvent]:
        """Retries happen only while opening the stream (before any byte of a 2xx answer);
        never once the stream has started (plan §14.5)."""
        content = self._encode(payload)
        response = send_with_retry(
            lambda: self._open_stream(path, content),
            self.config.retry,
            self._sleep,
            **({"jitter": self._jitter} if self._jitter else {}),
        )
        request_id = request_id_of(response)
        try:
            for event in mapper(parse_sse(iter_sse_lines(response.iter_text()))):
                yield event
                if event.kind == "failed":
                    raise self._stream_failed(event, response.status_code, request_id)
        except SSEProtocolError as exc:
            raise ProviderError(
                ErrorKind.MALFORMED_RESPONSE,
                self._suffix(f"{self.name} sent a malformed stream event: {exc}", request_id),
                http_status=response.status_code,
                request_id=request_id,
            ) from None
        except HTTPX_ERRORS as exc:
            cause = error_from_transport(exc, provider=self.name)
            raise ProviderError(
                cause.kind,
                self._suffix(f"The stream was interrupted: {cause.message}", request_id),
                http_status=response.status_code,
                request_id=request_id,
                hint=cause.hint,
            ) from exc
        finally:
            response.close()

    @staticmethod
    def _suffix(message: str, request_id: str | None) -> str:
        return f"{message} (x-request-id: {request_id})" if request_id else message

    def _stream_failed(
        self, event: StreamEvent, status: int, request_id: str | None
    ) -> ProviderError:
        data = event.data
        reason = data.get("reason")
        if event.raw_event == "response.failed":
            body = data.get("response")
            error = body.get("error") if isinstance(body, dict) else None
            error = error if isinstance(error, dict) else {}
            detail = error.get("message") if isinstance(error.get("message"), str) else "no details"
            code = error.get("code")
            what = f"response.failed: {detail}" + (f" [{code}]" if isinstance(code, str) else "")
        elif reason in _EOF_MESSAGES:
            what = f"{_EOF_MESSAGES[reason]} ({reason})"
        elif reason == UNRECOGNISED_FINISH_REASON:
            what = f"unrecognised finish_reason {data.get('finish_reason')!r}"
        elif reason == ERROR_CHUNK_REASON:
            error = data.get("error")
            detail = error.get("message") if isinstance(error, dict) else error
            what = f"error chunk: {detail}"
        else:
            what = "failed event"
        return ProviderError(
            ErrorKind.STREAM_FAILED,
            self._suffix(f"{self.name} stream failed ({what})", request_id),
            http_status=status,
            request_id=request_id,
        )
