"""Opt-in tests against the real Groq API (phase G5, ADR-039): FlightCheck's own adapter and
``explain --llm groq``, end to end.

They run only with ``FLIGHTCHECK_LIVE=1`` and ``GROQ_API_KEY`` set, one attempt per request, at
least 3 s apart; at most 5 requests (``explain`` repeats once in prompt-only mode if Groq refuses
the strict schema). ``pytest -m "not live"`` never collects them into a run.
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from flightcheck.core.config import GROQ_BASE_URL, FlightCheckConfig, load_config
from flightcheck.core.models import ScanRequest
from flightcheck.orchestrator import ExplainOptions, run_explain, run_scan
from flightcheck.providers.base import ChatRequest, ResponsesRequest
from flightcheck.providers.groq import GroqAdapter

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.environ.get("FLIGHTCHECK_LIVE") != "1" or not os.environ.get("GROQ_API_KEY"),
        reason="live Groq tests need FLIGHTCHECK_LIVE=1 and GROQ_API_KEY",
    ),
]

MODEL = "openai/gpt-oss-20b"
ASK = [{"role": "user", "content": "Reply with the single word OK."}]


@pytest.fixture
def config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[FlightCheckConfig]:
    monkeypatch.delenv("FLIGHTCHECK_NO_NETWORK")  # set for every test by tests/conftest.py
    loaded = load_config(tmp_path, {"explain": {"llm": "groq"}})
    groq = loaded.providers["groq"]
    assert groq.base_url == GROQ_BASE_URL
    groq.retry.max_attempts = 1
    yield loaded
    time.sleep(3)


def test_chat(config: FlightCheckConfig) -> None:
    adapter = GroqAdapter(config.providers["groq"])
    answer = adapter.create_chat_completion(
        ChatRequest(model=MODEL, messages=ASK, max_tokens=64, reasoning_effort="low")
    )
    assert answer.http_status == 200 and answer.request_id  # x_groq.id (E10)


def test_chat_stream(config: FlightCheckConfig) -> None:
    adapter = GroqAdapter(config.providers["groq"])
    request = ChatRequest(model=MODEL, messages=ASK, max_tokens=64, reasoning_effort="low")
    kinds = [event.kind for event in adapter.stream_chat_completion(request)]
    assert kinds[-1] == "completed" and "failed" not in kinds


def test_responses(config: FlightCheckConfig) -> None:
    adapter = GroqAdapter(config.providers["groq"])
    answer = adapter.create_response(
        ResponsesRequest(model=MODEL, input="Reply with the single word OK.",
                         max_output_tokens=64, reasoning_effort="low")
    )  # fmt: skip
    assert answer.http_status == 200


def test_explain(config: FlightCheckConfig, tmp_path: Path) -> None:
    app = tmp_path / "app"
    app.mkdir()
    (app / "main.py").write_text(
        "from groq import Groq\n\nclient = Groq(timeout=10)\n"
        f'client.chat.completions.create(model="{MODEL}", messages=[], n=2)\n',
        encoding="utf-8",
    )
    report = run_scan(ScanRequest(root=app), config)
    report.findings = [f for f in report.findings if f.rule_id == "FC-GQ-008"]
    assert len(report.findings) == 1
    asked = []
    result = run_explain(
        report, config, ExplainOptions(repo=app, consent=lambda info: not asked.append(info))
    )
    assert [info.host for info in asked] == ["api.groq.com"]
    (suggestion,) = result.ai_suggestions
    assert suggestion.backend == "groq" and suggestion.explanation is not None, (
        suggestion.fallback_reason,
        suggestion.rejected_reason,
    )
    assert result.findings == report.findings  # AI output never changes a status (ADR-019)
