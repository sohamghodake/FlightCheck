"""Groq adapter (GROQ_CONTRACT.md §3, §4.8): raw HTTP over httpx2 (ADR-003, ADR-004),
synchronous (ADR-016). Phase G5, ADR-039.

It reuses the OpenAI-shaped request, normalisation and SSE machinery of
:class:`~flightcheck.providers.bharatcode.BharatCodeAdapter` (G6 folds that machinery into this
module when the BharatCode adapter is removed) and replaces everything provider-specific:

- **Pre-flight** (before any network call): ``model`` is required (C1), and
  ``core.contract.groq_chat_contract_violations`` / ``groq_responses_contract_violations`` are
  refused locally, the same checks the mock enforces (ADR-028 item 3, ADR-038 item 2).
- **Payloads**: Chat sends ``max_completion_tokens`` (``max_tokens`` is deprecated, C6);
  budgets above a catalogue model's documented maximum are clamped with a warning (§1.8, §2);
  ``store`` is omitted on ``/responses`` unless the caller set it (R5: default ``false``).
- **Errors**: status first, then the body's ``type``/``message`` (E1; no ``code`` is
  documented, though Groq sends some, §2). Retried: 429 (waiting at least ``retry-after``; a
  ``retry-after`` above the policy's 30 s cap stops the retries instead), 500, 502, 503 and
  connection failures, with exponential back-off and jitter from 1 s (§3, E3, E5, E9). Never
  other 4xx, never a timeout, never a started stream (ADR-016 item 4).
- **Request ID**: ``x_groq.id`` from the body (C13, E10); the ``x-request-id`` header only
  when Groq sends one.
- **Streams**: a Chat chunk carrying ``x_groq.error`` ends the stream as ``STREAM_FAILED``
  (ST3).

Every exception an operation raises is a :class:`ProviderError` with a redacted message.
Construction raises :class:`NetworkDisabledError` under ``FLIGHTCHECK_NO_NETWORK`` unless a
transport is injected, and :class:`ConfigError` when ``GROQ_API_KEY`` is not set.
"""

from __future__ import annotations

import copy
import json
import time
from collections.abc import Callable, Iterator
from typing import Any

import httpx2

from flightcheck.core.capabilities import UNSUPPORTED_LEVELS
from flightcheck.core.config import (
    GROQ_DECOMMISSIONED_MODELS,
    GROQ_MODELS,
    ProviderConfig,
)
from flightcheck.core.contract import (
    Violation,
    groq_chat_contract_violations,
    groq_responses_contract_violations,
)
from flightcheck.core.errors import ConfigError, ErrorKind, ProviderError
from flightcheck.core.logging import get_logger
from flightcheck.core.models import Endpoint
from flightcheck.core.redact import redact, redact_obj
from flightcheck.providers.base import (
    ChatRequest,
    NormalizedResponse,
    RawResponse,
    ResponsesRequest,
    StreamEvent,
)
from flightcheck.providers.bharatcode import BharatCodeAdapter, _safe_path, capabilities_used
from flightcheck.providers.capabilities import groq_profile
from flightcheck.providers.http import (
    HTTPX_ERRORS,
    REQUEST_ID_HEADER,
    build_client,
    error_from_transport,
    kind_for_status,
    parse_retry_after,
)
from flightcheck.providers.sse import GROQ_ERROR_REASON, groq_chat_events

__all__ = [
    "GROQ_RETRY_STATUSES",
    "GroqAdapter",
    "clamp_budget",
    "groq_error_from_response",
    "groq_request_id",
]

_log = get_logger("providers.groq")

# Statuses the adapter retries (§3 from E3, E5, E9). 498 (flex capacity) and every other 4xx
# are never retried: FlightCheck does not use the flex tier and a 4xx is the caller's problem.
GROQ_RETRY_STATUSES = frozenset({429, 500, 502, 503})
_BODY_PREVIEW = 500
_SHORT = 80
_STATUS_HINTS = {
    401: "Check that GROQ_API_KEY holds a valid key (keys are created at console.groq.com/keys).",
    403: "The model may be restricted for your organisation or project (contract A7).",
    404: "Check the model ID: GET /models lists the models your key can use (contract M6).",
    413: "The request body is too large (contract E2): send less context.",
    429: "Rate limited (contract E5): wait for retry-after; limits are per organisation (E4).",
    498: "The flex tier is at capacity (contract E2): retry later or use on_demand.",
}
_PATHS = {Endpoint.RESPONSES: "responses", Endpoint.CHAT_COMPLETIONS: "chat/completions"}


def _short(value: Any) -> str | None:
    """A short identifier from an error body (``type``/``code``), redacted; None otherwise."""
    if not isinstance(value, str) or not value.strip():
        return None
    return redact(value.strip())[:_SHORT]


def _groq_error_details(body_text: str) -> tuple[str | None, str | None, str | None, bool]:
    """``(message, type, code, has_failed_generation)`` from Groq's error body
    ``{"error": {"message", "type"}}`` (E1). ``code`` is not documented (§2) and is shown only
    when present; ``failed_generation`` marks a tool-call validation error (T6)."""
    try:
        body = json.loads(body_text)
    except ValueError:
        return None, None, None, False
    if not isinstance(body, dict):
        return None, None, None, False
    error = body.get("error")
    if isinstance(error, str):
        return error, None, None, False
    if not isinstance(error, dict):
        return None, None, None, False
    message = error.get("message")
    return (
        message if isinstance(message, str) else None,
        _short(error.get("type")),
        _short(error.get("code")),
        error.get("failed_generation") is not None,
    )


def groq_error_from_response(status: int, headers: httpx2.Headers, body_text: str) -> ProviderError:
    """Map a Groq HTTP error to :class:`ProviderError`: the kind comes from the status (E2);
    the body's ``type`` (and an undocumented ``code``, if any) only label the message. Retryable
    exactly for :data:`GROQ_RETRY_STATUSES`; ``retry-after`` is attached (E5)."""
    request_id = headers.get(REQUEST_ID_HEADER)
    request_id = redact(request_id) if request_id else None
    kind = kind_for_status(status)
    message, error_type, code, failed_generation = _groq_error_details(body_text)
    if message is None:
        message = body_text.strip()[:_BODY_PREVIEW] or "(empty body)"
    label = f"groq answered HTTP {status} ({kind.value})"
    tags = [tag for tag in (error_type, code) if tag]
    if tags:
        label += f" [{', '.join(tags)}]"
    if failed_generation:
        label += " (tool call validation failed; see error.failed_generation, contract T6)"
    text = f"{label}: {message}"
    if request_id:
        text += f" (x-request-id: {request_id})"
    error = ProviderError(
        kind,
        text,
        http_status=status,
        request_id=request_id,
        retryable=status in GROQ_RETRY_STATUSES,
        hint=_STATUS_HINTS.get(status),
    )
    error.retry_after_s = parse_retry_after(headers.get("retry-after"))  # type: ignore[attr-defined]
    return error


def groq_request_id(body: Any, headers: httpx2.Headers | None = None) -> str | None:
    """``x_groq.id`` from a body (C13, E10), else the ``x-request-id`` header if Groq sent
    one; redacted."""
    if isinstance(body, dict):
        x_groq = body.get("x_groq")
        value = x_groq.get("id") if isinstance(x_groq, dict) else None
        if isinstance(value, str) and value.strip():
            return redact(value.strip())[:_SHORT]
    header = headers.get(REQUEST_ID_HEADER) if headers is not None else None
    return redact(header)[:_SHORT] if header else None


def clamp_budget(model: Any, field: str, value: Any) -> Any:
    """Clamp a budget to the catalogue model's documented maximum (§1.8). Groq answers a larger
    value with HTTP 400 (observed once, §2), so the adapter never sends one. Models outside the
    catalogue and non-integer values are left alone. ``explain --dry-run`` uses it too."""
    facts = GROQ_MODELS.get(model) if isinstance(model, str) else None
    limit = facts.max_completion_tokens if facts else None
    if limit is None or not isinstance(value, int) or isinstance(value, bool):
        return value
    if value > limit:
        _log.warning(
            "%s=%d exceeds %s's documented maximum; clamped to %d.", field, value, model, limit
        )
        return limit
    return value


class GroqAdapter(BharatCodeAdapter):
    """Synchronous Groq client. ``transport`` and ``sleep`` are injected by tests (ADR-016);
    ``jitter`` returns the back-off multiplier (default uniform 0.8–1.2)."""

    name = "groq"

    def __init__(
        self,
        config: ProviderConfig,
        transport: httpx2.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        *,
        jitter: Callable[[], float] | None = None,
    ) -> None:
        # Not super().__init__: the profile and the error texts are Groq's.
        self.config = config
        self.profile = groq_profile(config.base_url, config.declared_capabilities)
        self._sleep = sleep
        self._jitter = jitter
        self._warned_models: set[str] = set()
        self._client = build_client(config.base_url, config.api_key, config.timeout, transport)
        if config.api_key is None or not config.api_key.get_secret_value().strip():
            self._client.close()
            raise ConfigError(
                f"No API key for provider '{config.name}': {config.api_key_env} is not set.",
                hint=f"Export {config.api_key_env} in the environment (never in a file).",
            )

    def __repr__(self) -> str:
        return f"GroqAdapter(name={self.config.name!r}, base_url={self.config.base_url!r})"

    # --- Payloads ---------------------------------------------------------------------------

    def responses_payload(self, req: ResponsesRequest, *, stream: bool = False) -> dict[str, Any]:
        """The ``/responses`` JSON body. Typed fields win over ``extra_body``; ``store`` is sent
        only when the caller set it to true (which pre-flight refuses, R5)."""
        payload = copy.deepcopy(req.extra_body)
        payload["model"] = req.model
        payload["input"] = copy.deepcopy(req.input)
        if req.instructions is not None:
            payload["instructions"] = req.instructions
        if req.tools is not None:
            payload["tools"] = copy.deepcopy(req.tools)
        if req.tool_choice is not None:
            payload["tool_choice"] = copy.deepcopy(req.tool_choice)
        if req.text_format is not None:
            text = payload.get("text") if isinstance(payload.get("text"), dict) else {}
            payload["text"] = {**text, "format": copy.deepcopy(req.text_format)}
        if req.max_output_tokens is not None:
            payload["max_output_tokens"] = req.max_output_tokens
        if "max_output_tokens" in payload:
            payload["max_output_tokens"] = clamp_budget(
                req.model, "max_output_tokens", payload["max_output_tokens"]
            )
        if req.reasoning_effort is not None:
            payload["reasoning"] = {"effort": req.reasoning_effort}
        if req.store:
            payload["store"] = True
        if stream:
            payload["stream"] = True
        else:
            payload.pop("stream", None)
        return payload

    def chat_payload(self, req: ChatRequest, *, stream: bool = False) -> dict[str, Any]:
        """The ``/chat/completions`` JSON body. Typed fields win over ``extra_body``;
        ``req.max_tokens`` is sent as ``max_completion_tokens`` (C6)."""
        payload = copy.deepcopy(req.extra_body)
        payload["model"] = req.model
        payload["messages"] = copy.deepcopy(req.messages)
        if req.tools is not None:
            payload["tools"] = copy.deepcopy(req.tools)
        if req.tool_choice is not None:
            payload["tool_choice"] = copy.deepcopy(req.tool_choice)
        if req.max_tokens is not None:
            payload.pop("max_tokens", None)
            payload["max_completion_tokens"] = req.max_tokens
        for field in ("max_completion_tokens", "max_tokens"):
            if field in payload:
                payload[field] = clamp_budget(req.model, field, payload[field])
        if req.reasoning_effort is not None:
            payload["reasoning_effort"] = req.reasoning_effort
        if stream:
            payload["stream"] = True
        else:
            payload.pop("stream", None)
        return payload

    # --- Pre-flight -------------------------------------------------------------------------

    def _violations(self, payload: dict[str, Any], endpoint: Endpoint) -> list[Violation]:
        found: list[Violation] = []
        model = payload.get("model")
        if not isinstance(model, str) or not model.strip():
            found.append(Violation("model", "model_required", "model is required (contract C1)."))
        if endpoint is Endpoint.RESPONSES:
            found.extend(groq_responses_contract_violations(payload))
        elif endpoint is Endpoint.CHAT_COMPLETIONS:
            found.extend(groq_chat_contract_violations(payload))
        return found

    def _warn_about_model(self, model: Any) -> None:
        if not isinstance(model, str) or model in self._warned_models:
            return
        self._warned_models.add(model)
        shown = redact(model)[:_SHORT]
        if model in GROQ_DECOMMISSIONED_MODELS:
            _log.warning(
                "Model %r is decommissioned on Groq: requests to it return errors (contract M2).",
                shown,
            )
            return
        facts = GROQ_MODELS.get(model)
        if facts is None:
            _log.warning(
                "Model %r is not in FlightCheck's dated Groq catalogue; GET /models lists the "
                "models your key can use (contract M6).",
                shown,
            )
        elif facts.enterprise_only:
            _log.info("Model %r is documented as Enterprise only (contract §1.8, M2).", shown)
        elif facts.tier == "preview":
            _log.info("Model %r is a preview model: evaluation only (contract M1).", shown)

    def _enforce(self, payload: dict[str, Any], endpoint: Endpoint) -> None:
        """Refuse locally, before any network call, what the contract or profile rules out."""
        self._warn_about_model(payload.get("model"))
        violations = self._violations(payload, endpoint)
        refused = [
            cap
            for cap in capabilities_used(payload, endpoint)
            if self.profile.level(cap) in UNSUPPORTED_LEVELS
        ]
        if not violations and not refused:
            return
        problems = [violation.message for violation in violations]
        problems += [
            f"{cap.value} is marked {self.profile.level(cap).value} for this provider "
            f"({self.profile.entry(cap).source})."
            for cap in refused
        ]
        unsupported = refused or any(v.code.startswith("unsupported") for v in violations)
        raise ProviderError(
            ErrorKind.UNSUPPORTED_CAPABILITY if unsupported else ErrorKind.BAD_REQUEST,
            "Not sent to Groq (refused locally, documented contract): " + " ".join(problems),
            hint="See docs/GROQ_CONTRACT.md.",
        )

    # --- HTTP -------------------------------------------------------------------------------

    def _error_for(self, status: int, headers: httpx2.Headers, body_text: str) -> ProviderError:
        return groq_error_from_response(status, headers, body_text)

    def _result(
        self,
        endpoint: Endpoint,
        body: dict[str, Any],
        response: httpx2.Response,
        payload: dict[str, Any],
        attempts: list[dict[str, Any]],
        **fields: Any,
    ) -> NormalizedResponse:
        result = super()._result(endpoint, body, response, payload, attempts, **fields)
        return result.model_copy(update={"request_id": groq_request_id(body, response.headers)})

    def stream_chat_completion(self, req: ChatRequest) -> Iterator[StreamEvent]:
        """Pre-flight runs now; the request is sent when iteration starts. A chunk carrying
        ``x_groq.error`` ends the stream with ``ProviderError(STREAM_FAILED)`` (ST3)."""
        payload = self.chat_payload(req, stream=True)
        self._enforce(payload, Endpoint.CHAT_COMPLETIONS)
        return self._stream("chat/completions", payload, groq_chat_events)

    def _stream_failed(
        self, event: StreamEvent, status: int, request_id: str | None
    ) -> ProviderError:
        if event.data.get("reason") != GROQ_ERROR_REASON:
            return super()._stream_failed(event, status, request_id)
        x_groq = event.data.get("x_groq")
        error = x_groq.get("error") if isinstance(x_groq, dict) else None
        if isinstance(error, dict):
            detail = error.get("message") if isinstance(error.get("message"), str) else "no details"
        else:
            detail = str(error)
        stream_id = groq_request_id(event.data) or request_id
        message = f"groq stream failed (x_groq.error: {detail})"
        if stream_id:
            message += f" (x_groq.id: {stream_id})"
        return ProviderError(
            ErrorKind.STREAM_FAILED, message, http_status=status, request_id=stream_id
        )

    def raw_request(
        self,
        method: str,
        path: str,
        json_body: dict[str, Any] | None = None,
        *,
        allow_contract_violation: bool = False,
        api_key_override: str | None = None,
    ) -> RawResponse:
        """Send one request exactly as given, for the live probe (scripts/groq_probe.py).

        No rewriting, clamping or retries; HTTP errors are returned, not raised; a stream
        answer is read whole into ``text``. Pre-flight still refuses documented contract
        violations on ``responses`` and ``chat/completions`` unless
        ``allow_contract_violation``. ``api_key_override`` replaces the ``Authorization`` value
        for this one request (the probe's deliberate invalid-key request); like the
        configured key it goes only to the configured host.
        """
        relative = _safe_path(path)  # the same path rules as raw_post
        endpoint = {v: k for k, v in _PATHS.items()}.get(relative.split("?")[0].rstrip("/"))
        if json_body is not None and endpoint is not None and not allow_contract_violation:
            self._enforce(json_body, endpoint)
        content = self._encode(json_body) if json_body is not None else None
        headers = {"content-type": "application/json"} if content is not None else {}
        if api_key_override is not None:
            headers["authorization"] = f"Bearer {api_key_override}"
        try:
            request = self._client.build_request(method, relative, content=content, headers=headers)
            if not str(request.url).startswith(str(self._client.base_url)):
                raise ProviderError(
                    ErrorKind.BAD_REQUEST, "raw_request must stay under the provider base URL."
                )
            response = self._client.send(request)
        except HTTPX_ERRORS as exc:
            raise error_from_transport(exc, provider=self.name) from exc
        text = redact(response.text)
        try:
            body = redact_obj(response.json())
        except ValueError:
            body = None
        return RawResponse(
            http_status=response.status_code,
            request_id=groq_request_id(body, response.headers),
            headers={name.lower(): redact(value) for name, value in response.headers.items()},
            body=body,
            text=text,
        )
