"""scripts/groq_probe.py, offline (phase G5): the request plan, its limits and what the results
may hold. Every request goes to an injected transport; nothing sleeps."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import httpx2
import pytest

from flightcheck.core.config import load_config
from flightcheck.providers.groq import GroqAdapter

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "groq_probe.py"
KEY = "gsk_" + "PROBEplanted0123456789"
MODEL_TEXT = "the model said something private"


@pytest.fixture(scope="module")
def probe() -> ModuleType:
    spec = importlib.util.spec_from_file_location("groq_probe", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["groq_probe"] = module  # dataclasses look their module up
    spec.loader.exec_module(module)
    return module


class Groq:
    """A scripted Groq: ``answers`` maps a request number to ``(status, headers, body)``."""

    def __init__(self, answers: dict[int, tuple[int, dict[str, str], Any]] | None = None) -> None:
        self.answers = answers or {}
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        number = len(self.requests)
        if number in self.answers:
            status, headers, body = self.answers[number]
            return httpx2.Response(status, headers=headers, json=body)
        if request.headers["authorization"] != f"Bearer {KEY}":
            return httpx2.Response(401, json=error("Invalid API Key"))
        message = {"role": "assistant", "content": MODEL_TEXT}
        return httpx2.Response(
            200,
            headers={"x-ratelimit-limit-tokens": "8000", "x-request-id": "req_abcdef123456"},
            json={
                "id": "chatcmpl-secretid",
                "object": "chat.completion",
                "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
                "x_groq": {"id": "req_abcdef123456"},
            },
        )


def error(message: str, kind: str = "invalid_request_error") -> dict[str, Any]:
    return {"error": {"message": message, "type": kind}}


def adapter(tmp_path: Path, groq: Groq) -> GroqAdapter:
    config = load_config(tmp_path, environ={"GROQ_API_KEY": KEY}).providers["groq"]
    return GroqAdapter(config, transport=httpx2.MockTransport(groq))


def run(
    probe: ModuleType, tmp_path: Path, groq: Groq, plan: Any = None
) -> tuple[list[Any], int, str | None, list[float]]:
    waits: list[float] = []
    records, sent, stopped = probe.run(
        adapter(tmp_path, groq), plan or probe.build_plan(), sleep=waits.append, say=lambda _: None
    )
    return records, sent, stopped, waits


# --- The plan -----------------------------------------------------------------------------------


def test_the_plan_stays_inside_the_budget(probe: ModuleType) -> None:
    plan = probe.build_plan()
    names = [p.name for p in plan]
    assert len(names) == len(set(names)) and len(plan) <= probe.MAX_REQUESTS <= 50
    assert probe.MIN_INTERVAL_S >= 2
    over = {p.name for p in plan if p.max_tokens > 256}
    assert over == {"explain_schema", "budget_over_maximum"}  # the rows that need more
    assert [p.name for p in plan if p.invalid_key] == ["invalid_key"] == names[-1:]


def test_declared_limits_match_the_bodies(probe: ModuleType) -> None:
    for p in probe.build_plan():
        body = p.body({}) or {}
        limit = body.get("max_completion_tokens", body.get("max_output_tokens", 0))
        assert limit == p.max_tokens, p.name
        assert body.get("model", "-") == p.model, p.name


def test_every_contract_section_2_topic_has_a_request(probe: ModuleType) -> None:
    rows = " ".join(p.rows for p in probe.build_plan())
    for row in ("R4", "R5", "R7", "R8", "R9", "R13", "R15", "C3", "C5", "S5", "S7", "ST3", "ST4",
                "T6", "T10", "A6", "E1", "E8", "E10"):  # fmt: skip
        assert row in rows, row


def test_without_go_live_nothing_is_sent(
    probe: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def refuse(*_a: Any, **_k: Any) -> None:
        raise AssertionError("no adapter may be built")

    monkeypatch.setattr(probe, "GroqAdapter", refuse)
    assert probe.main([]) == 0
    out = capsys.readouterr().out
    assert "Nothing was sent" in out and "43 requests" in out


def test_go_live_is_refused_without_a_key_or_with_another_host(
    probe: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("FLIGHTCHECK_NO_NETWORK", raising=False)
    monkeypatch.setattr(probe, "run", lambda *_a, **_k: pytest.fail("nothing may be sent"))
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert probe.main(["--go-live"]) == 2
    assert "GROQ_API_KEY is not set" in capsys.readouterr().err
    monkeypatch.setenv("GROQ_API_KEY", KEY)
    (tmp_path / "flightcheck.toml").write_text(
        '[providers.groq]\nbase_url = "https://elsewhere.example/v1"\n', encoding="utf-8"
    )
    monkeypatch.setattr(probe, "REPO_ROOT", tmp_path)
    assert probe.main(["--go-live"]) == 2
    captured = capsys.readouterr()
    assert "nothing sent" in captured.err and KEY not in captured.out + captured.err


# --- Running ------------------------------------------------------------------------------------


def test_a_full_run_spaces_requests_and_ends_with_the_invalid_key(
    probe: ModuleType, tmp_path: Path
) -> None:
    groq = Groq()
    records, sent, stopped, waits = run(probe, tmp_path, groq)
    assert stopped is None and sent == len(records) == len(groq.requests) == 43
    assert waits == [probe.MIN_INTERVAL_S] * 42
    assert {r.url.host for r in groq.requests} == {"api.groq.com"}
    keys = [r.headers["authorization"] for r in groq.requests]
    assert set(keys[:-1]) == {f"Bearer {KEY}"} and KEY not in keys[-1]
    assert records[-1].status == 401


@pytest.mark.parametrize("status", [401, 403])
def test_the_first_401_or_403_ends_the_run(probe: ModuleType, tmp_path: Path, status: int) -> None:
    groq = Groq({3: (status, {}, error("no"))})
    records, sent, stopped, _ = run(probe, tmp_path, groq)
    assert sent == 3 == len(groq.requests) and records[-1].status == status
    assert stopped == f"HTTP {status} on chat_stream"


def test_a_429_is_recorded_waited_for_and_repeated_once(probe: ModuleType, tmp_path: Path) -> None:
    limited = (429, {"retry-after": "7"}, error("Rate limit reached", "tokens"))
    groq = Groq({2: limited, 3: limited})
    records, sent, stopped, waits = run(probe, tmp_path, groq, probe.build_plan()[:3])
    assert (sent, stopped) == (4, None)
    assert [r.status for r in records] == [200, 429, 429, 200]
    assert waits == [3.0, 8.0, 8.0]
    assert "repeated once" in records[1].notes[0]


def test_the_hard_cap_holds_when_everything_is_rate_limited(
    probe: ModuleType, tmp_path: Path
) -> None:
    limited = (429, {}, error("Rate limit reached", "tokens"))
    groq = Groq(dict.fromkeys(range(1, 200), limited))
    _, sent, stopped, _ = run(probe, tmp_path, groq)
    assert sent == len(groq.requests) == probe.MAX_REQUESTS
    assert stopped is not None and "budget" in stopped


def test_a_low_token_budget_waits_for_the_reset(probe: ModuleType, tmp_path: Path) -> None:
    low = {"x-ratelimit-remaining-tokens": "900", "x-ratelimit-reset-tokens": "12.5s"}
    groq = Groq({1: (200, low, {})})
    _, _, _, waits = run(probe, tmp_path, groq, probe.build_plan()[:2])
    assert waits == [12.5]


@pytest.mark.parametrize(
    ("text", "expected"),
    [("7", 7), ("7.66s", 7.66), ("2m59.56s", 179.56), ("120ms", 0.12), ("1h2m3s", 3723),
     ("", 0), (None, 0), ("soon", 0)],
)  # fmt: skip
def test_durations(probe: ModuleType, text: str | None, expected: float) -> None:
    assert probe.seconds(text) == pytest.approx(expected)


def test_the_tool_continuation_replays_groqs_own_call(probe: ModuleType, tmp_path: Path) -> None:
    call = {"type": "function_call", "id": "fc_1", "call_id": "call_xyz", "name": "get_weather",
            "arguments": "{}", "status": "completed"}  # fmt: skip
    plan = [p for p in probe.build_plan() if p.name in ("tool_call", "tool_continuation")]
    groq = Groq({1: (200, {}, {"output": [{"type": "reasoning"}, call]})})
    run(probe, tmp_path, groq, plan)
    items = json.loads(groq.requests[1].content)["input"]
    assert items[1]["call_id"] == items[2]["call_id"] == "call_xyz"
    assert items[2]["type"] == "function_call_output"


# --- What the results may hold --------------------------------------------------------------------


def test_results_hold_shapes_and_never_content_keys_or_ids(
    probe: ModuleType, tmp_path: Path
) -> None:
    leaky = f"Bad key {KEY} in organization org_01abcdefgh (req_01abcdefgh)" + " pad" * 200
    groq = Groq({7: (400, {}, error(leaky))})
    records, sent, stopped, _ = run(probe, tmp_path, groq)
    when = datetime(2026, 12, 25, 10, 0, tzinfo=UTC)
    text = probe.results_markdown(records, sent, stopped, when)
    for secret in (KEY, KEY[4:], MODEL_TEXT, "secretid", "abcdef123456", "01abcdefgh"):
        assert secret not in text
    assert "2026-12-25 10:00 UTC, 43 requests" in text and "observed once" in text
    assert "= invalid_request_error" in text and "org_…" in text
    assert '"finish_reason": "= stop"' in text and '"content": "string"' in text
    assert "`x-ratelimit-limit-tokens` = 8000" in text


def test_stream_answers_are_reduced_to_events_shapes_and_errors(probe: ModuleType) -> None:
    text = "\n\n".join(
        [
            ": keepalive",
            'event: response.created\ndata: {"type": "response.created"}',
            'data: {"choices": [{"delta": {"content": "private words"}}]}',
            'data: {"choices": [{"delta": {"content": "more private words"}}]}',
            'data: {"x_groq": {"error": "cut off for req_01abcdefgh"}}',
            'data: {"error": {"message": "failed", "type": "server_error"}}',
            'data: {"type": "response.failed", "response": {"error": {"message": "broke"}}}',
            "data: [DONE]",
        ]
    )
    seen = probe.describe_stream(text)
    assert seen["events"] == {"response.created": 1}
    assert seen["data_types"] == {"response.created": 1, "response.failed": 1}
    assert (seen["comment_lines"], seen["done_lines"]) == (1, 1)
    assert seen["errors"] == [
        "cut off for req_…",
        {"message": "failed", "type": "= server_error"},
        {"message": "broke"},
    ]
    assert len(seen["chunk_shapes"]) == 5  # the two content chunks share one shape
    assert "private" not in json.dumps(seen)


def test_no_answer_is_recorded_and_three_in_all_end_the_run(
    probe: ModuleType, tmp_path: Path
) -> None:
    class Dead(Groq):
        def __call__(self, request: httpx2.Request) -> httpx2.Response:
            self.requests.append(request)
            raise httpx2.ConnectError("down", request=request)

    records, sent, stopped, _ = run(probe, tmp_path, Dead())
    assert sent == len(records) == 3 and stopped == "three requests got no answer"
    assert all(r.status is None and "no answer" in r.notes[0] for r in records)
