"""`explain` with the Groq backend (phase G5, ADR-039): backend choice, request shape, consent,
retries and fallbacks, provider-aware excerpts and catalogue. No real network: the in-process
mock's Groq routes behind a ``MockTransport``, or scripted transports.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx2
import pytest
from diag_support import (
    FAKE_KEY,
    FIXED_NOW,
    Sleeps,
    batch_json,
    check,
    deterministic_part,
    explanation,
    finding,
    mock_transport,
    ok_text,
    report,
    scenario,
    service,
    steps,
)

from flightcheck.core.config import FlightCheckConfig, load_config
from flightcheck.core.models import Report
from flightcheck.diagnostics import contract_excerpts as ce
from flightcheck.diagnostics.prompt import (
    GROQ_LIMITS,
    GROQ_NO_PATCH,
    INSTRUCTIONS,
    preview_chat_payload,
)
from flightcheck.diagnostics.schema import explanation_json_schema
from flightcheck.diagnostics.service import ConsentInfo, ExplainOptions, _parse_batch
from flightcheck.mock.faults import MockAction as A
from flightcheck.orchestrator import check_catalogue
from flightcheck.providers.base import ChatRequest
from flightcheck.providers.groq import GroqAdapter
from flightcheck.runtime.validators import meta_for

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def cfg(
    root: Path, *, groq: str | None = FAKE_KEY, bc: str | None = None, **explain: Any
) -> FlightCheckConfig:
    environ = {}
    if groq:
        environ["GROQ_API_KEY"] = groq
    if bc:
        environ["BHARATCODE_API_KEY"] = bc
    return load_config(root, {"explain": explain} if explain else None, environ=environ)


def yes(_info: ConsentInfo) -> bool:
    return True


def gq_report() -> Report:
    gq = finding("FC-GQ-007", message="logprobs=True on Groq chat")
    gq.provider = "groq"
    return report([gq])


def explain(rep: Report, config: FlightCheckConfig, transport: Any = None, **kw: Any) -> Report:
    consent = kw.pop("consent", yes)
    return service(config, transport, report=rep, **kw).explain(
        rep, ExplainOptions(consent=consent)
    )


# --- Backend choice (ADR-039) ------------------------------------------------------------------


def test_default_is_not_groq_even_with_a_groq_key(tmp_path: Path) -> None:
    plan = service(cfg(tmp_path)).prepare(gq_report(), ExplainOptions())
    assert (plan.backend, plan.reason, plan.needs_consent) == ("none", "no_key", False)
    assert plan.target == "bharatcode"


def test_default_with_a_bharatcode_key_is_unchanged(tmp_path: Path) -> None:
    plan = service(cfg(tmp_path, bc=FAKE_KEY)).prepare(gq_report(), ExplainOptions())
    assert plan.backend == "bharatcode" and plan.destination.endswith("/responses")


def test_groq_without_a_key_falls_back_without_asking(tmp_path: Path) -> None:
    def never(_info: ConsentInfo) -> bool:
        raise AssertionError("consent must not be asked")

    rep = gq_report()
    out = service(cfg(tmp_path, groq=None, llm="groq"), report=rep).explain(
        rep, ExplainOptions(consent=never)
    )
    suggestion = out.ai_suggestions[0]
    assert suggestion.backend == "groq" and suggestion.fallback_reason == "no_key"
    assert suggestion.model is None


def test_groq_plan_names_groq_and_its_host(tmp_path: Path) -> None:
    plan = service(cfg(tmp_path, llm="groq")).prepare(gq_report(), ExplainOptions())
    assert plan.backend == "groq" and plan.target == "groq" and plan.needs_consent
    assert plan.destination == GROQ_URL and plan.host == "api.groq.com"
    info = plan.consent_info()
    assert (info.provider, info.host) == ("Groq", "api.groq.com")
    assert info.model == "openai/gpt-oss-20b"
    assert info.characters == plan.calls[0].characters > len(plan.calls[0].input_text)


def test_a_custom_groq_provider_is_used(tmp_path: Path) -> None:
    (tmp_path / "flightcheck.toml").write_text(
        '[providers.mygroq]\nkind = "groq"\nbase_url = "https://groq.example.test/openai/v1"\n'
        'api_key_env = "GROQ_API_KEY"\ndefault_model = "openai/gpt-oss-120b"\n'
        '[explain]\nprovider = "mygroq"\n',
        encoding="utf-8",
    )
    plan = service(cfg(tmp_path, llm="groq")).prepare(gq_report(), ExplainOptions())
    assert plan.destination == "https://groq.example.test/openai/v1/chat/completions"
    assert plan.model == "openai/gpt-oss-120b"


# --- Request shape (contract §3) ---------------------------------------------------------------


def test_request_follows_contract_section_3(tmp_path: Path) -> None:
    plan = service(cfg(tmp_path, llm="groq")).prepare(gq_report(), ExplainOptions())
    request = plan.calls[0].request
    assert isinstance(request, ChatRequest)
    payload = plan.payloads()[0]
    assert payload["model"] == "openai/gpt-oss-20b"
    assert [m["role"] for m in payload["messages"]] == ["system", "user"]
    assert payload["max_completion_tokens"] == 4000 and "max_tokens" not in payload
    assert payload["reasoning_effort"] == "low" and payload["include_reasoning"] is False
    assert "stream" not in payload and "tools" not in payload  # S5, T9
    fmt = payload["response_format"]
    assert fmt["type"] == "json_schema" and fmt["json_schema"]["strict"] is True
    schema = fmt["json_schema"]["schema"]
    assert schema["additionalProperties"] is False and schema["required"] == ["explanations"]
    item = schema["properties"]["explanations"]["items"]
    assert item["additionalProperties"] is False
    assert set(item["required"]) == set(item["properties"])
    assert "Groq contract excerpts" in payload["messages"][0]["content"]


def test_preview_matches_the_adapter_payload(tmp_path: Path) -> None:
    config = cfg(tmp_path, llm="groq")
    plan = service(config).prepare(gq_report(), ExplainOptions())
    transport = httpx2.MockTransport(lambda r: httpx2.Response(500))
    adapter = GroqAdapter(config.providers["groq"], transport=transport)
    for call in plan.calls:
        assert isinstance(call.request, ChatRequest)
        assert preview_chat_payload(call.request) == adapter.chat_payload(call.request)
    big = ChatRequest(model="openai/gpt-oss-20b", messages=[], max_tokens=99_999)
    assert preview_chat_payload(big) == adapter.chat_payload(big)


def test_no_reasoning_fields_for_a_model_without_documented_efforts(tmp_path: Path) -> None:
    plan = service(cfg(tmp_path, llm="groq", model="llama-3.3-70b-versatile")).prepare(
        gq_report(), ExplainOptions()
    )
    payload = plan.payloads()[0]
    assert "reasoning_effort" not in payload and "include_reasoning" not in payload


def test_reasoning_none_false_sends_no_reasoning(tmp_path: Path) -> None:
    config = cfg(tmp_path, llm="groq")
    config.explain.reasoning_none = False
    payload = service(config).prepare(gq_report(), ExplainOptions()).payloads()[0]
    assert "reasoning_effort" not in payload and "include_reasoning" not in payload


# --- Through the mock's Groq routes ------------------------------------------------------------


def _valid(rep: Report) -> str:
    group = rep.findings[0]
    return batch_json(explanation(group.rule_id, [group.id]))


def test_explained_through_the_mock_without_touching_statuses(tmp_path: Path) -> None:
    rep = gq_report()
    bridge = mock_transport(steps(ok_text(_valid(rep))))
    out = explain(rep, cfg(tmp_path, llm="groq"), bridge.transport)
    assert bridge.requests[0].url.path == "/openai/v1/chat/completions"
    suggestion = out.ai_suggestions[0]
    assert suggestion.explanation is not None and suggestion.fallback_reason is None
    assert suggestion.backend == "groq" and suggestion.structured_output == "json_schema"
    assert suggestion.request_id and suggestion.request_id.startswith("req_fc_mock_")
    assert suggestion.generated_at == FIXED_NOW
    assert deterministic_part(out) == deterministic_part(rep)  # ADR-019
    assert out.summary.ai_suggestions == 1


def test_consent_declined_sends_nothing(tmp_path: Path) -> None:
    rep = gq_report()
    bridge = mock_transport()
    out = explain(rep, cfg(tmp_path, llm="groq"), bridge.transport, consent=lambda _i: False)
    assert bridge.requests == [] and out.ai_suggestions[0].fallback_reason == "consent_declined"


def test_network_disabled_after_consent(tmp_path: Path) -> None:
    rep = gq_report()
    asked: list[ConsentInfo] = []
    out = service(cfg(tmp_path, llm="groq"), report=rep).explain(
        rep, ExplainOptions(consent=lambda info: asked.append(info) or True)
    )
    assert asked and out.ai_suggestions[0].fallback_reason == "network_disabled"


def test_schema_400_retries_once_in_prompt_only_mode(tmp_path: Path) -> None:
    rep = gq_report()
    bridge = mock_transport(steps((A.HTTP_ERROR, {"status": 400}), ok_text(_valid(rep))))
    out = explain(rep, cfg(tmp_path, llm="groq"), bridge.transport)
    first, second = bridge.bodies()
    assert "response_format" in first and "response_format" not in second
    assert "Respond with one JSON object" in second["messages"][0]["content"]
    assert out.ai_suggestions[0].structured_output == "prompt_only"
    assert out.ai_suggestions[0].explanation is not None


def test_without_a_snippet_the_request_leaves_no_room_for_a_patch(tmp_path: Path) -> None:
    """Live, 2026-12-25: Groq proposed a patch in metadata mode, so the answer was rejected."""
    payload = service(cfg(tmp_path, llm="groq")).prepare(gq_report(), ExplainOptions()).payloads()
    item = payload[0]["response_format"]["json_schema"]["schema"]["properties"]["explanations"]
    assert "patch" not in item["items"]["properties"] and "patch" not in item["items"]["required"]
    assert "do not propose a code patch" in payload[0]["messages"][0]["content"]

    rep = gq_report()
    answer = json.loads(_valid(rep))
    answer["explanations"][0].pop("patch", None)
    bridge = mock_transport(steps(ok_text(json.dumps(answer))))
    out = explain(rep, cfg(tmp_path, llm="groq"), bridge.transport)
    assert out.ai_suggestions[0].explanation is not None
    sent = bridge.bodies()[0]  # what is sent is what --dry-run showed
    assert {key: sent[key] for key in payload[0]} == payload[0]


def test_snippets_mode_without_a_readable_file_offers_no_patch(tmp_path: Path) -> None:
    plan = service(cfg(tmp_path, llm="groq", context="snippets")).prepare(
        gq_report(), ExplainOptions(repo=tmp_path)
    )
    assert "do not propose a code patch" in plan.payloads()[0]["messages"][0]["content"]


def test_with_a_snippet_a_patch_may_be_proposed(tmp_path: Path) -> None:
    rep = gq_report()
    path = rep.findings[0].location.path
    (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / path).write_text("x = 1\n" * 40, encoding="utf-8")
    plan = service(cfg(tmp_path, llm="groq", context="snippets")).prepare(
        rep, ExplainOptions(repo=tmp_path)
    )
    payload = plan.payloads()[0]
    item = payload["response_format"]["json_schema"]["schema"]["properties"]["explanations"]
    assert "patch" in item["items"]["properties"] and "patch" in item["items"]["required"]
    assert "do not propose" not in payload["messages"][0]["content"]


def test_the_stated_limits_are_the_validated_ones() -> None:
    fields = explanation_json_schema()["properties"]["explanations"]["items"]["properties"]
    for name, key, text in (
        ("summary", "maxLength", "summary {} characters"),
        ("root_cause", "maxLength", "root_cause {},"),
        ("impact", "maxLength", "impact {};"),
        ("fix_steps", "maxItems", "at most {} fix_steps"),
        ("caveats", "maxItems", "and {} caveats"),
    ):
        assert text.format(fields[name][key]) in GROQ_LIMITS


def test_an_over_long_answer_is_fitted_without_losing_a_step(tmp_path: Path) -> None:
    """Live, 2026-12-25: seven fix_steps came back although the strict schema allows six."""
    rep = gq_report()
    secret = "gsk_" + "a1B2" * 10
    answer = json.loads(_valid(rep))
    item = answer["explanations"][0]
    item["fix_steps"] = [f"Step {n}." for n in range(1, 9)]
    item["summary"] = "x" * 590 + " " + secret  # the cut at 600 falls inside the key
    item["caveats"] = ["c"] * 5  # at the limit: unchanged
    bridge = mock_transport(steps(ok_text(json.dumps(answer))))
    out = explain(rep, cfg(tmp_path, llm="groq"), bridge.transport)
    got = out.ai_suggestions[0].explanation
    assert got is not None and len(bridge.requests) == 1
    assert got.fix_steps == [*(f"Step {n}." for n in range(1, 6)), "Step 6. Step 7. Step 8."]
    assert len(got.summary) <= 600 and got.summary.endswith("…")
    assert "a1B2" not in got.summary and got.caveats == ["c"] * 5


def test_a_long_text_is_redacted_before_it_is_cut() -> None:
    """The adapter redacts answers already; this layer must hold on its own too."""
    item = explanation("FC-GQ-007", ["f-1"])
    item["summary"] = "x" * 590 + " " + "gsk_" + "a1B2" * 10
    batch = _parse_batch(batch_json(item), fit=True)
    assert "a1B2" not in batch.explanations[0].summary


def test_an_over_long_answer_with_another_fault_is_not_fitted(tmp_path: Path) -> None:
    rep = gq_report()
    answer = json.loads(_valid(rep))
    answer["explanations"][0] |= {"fix_steps": ["a"] * 7, "extra_field": 1}
    bridge = mock_transport(steps(*[ok_text(json.dumps(answer))] * 2))
    out = explain(rep, cfg(tmp_path, llm="groq"), bridge.transport)
    assert out.ai_suggestions[0].fallback_reason == "invalid_output"


def test_an_invalid_answer_is_retried_once(tmp_path: Path) -> None:
    rep = gq_report()
    bad = json.loads(_valid(rep))
    bad["explanations"][0]["model_stated_confidence"] = "certain"
    bridge = mock_transport(steps(ok_text(json.dumps(bad)), ok_text(_valid(rep))))
    out = explain(rep, cfg(tmp_path, llm="groq"), bridge.transport)
    assert len(bridge.requests) == 2 and out.ai_suggestions[0].explanation is not None

    bridge = mock_transport(steps(*[ok_text(json.dumps(bad))] * 3))
    out = explain(rep, cfg(tmp_path, llm="groq"), bridge.transport)
    assert len(bridge.requests) == 2  # never a third
    assert out.ai_suggestions[0].fallback_reason == "invalid_output"


def test_truncation_doubles_max_completion_tokens_once(tmp_path: Path) -> None:
    rep = gq_report()
    bridge = mock_transport(steps(A.TRUNCATE, A.TRUNCATE))
    out = explain(rep, cfg(tmp_path, llm="groq"), bridge.transport)
    assert [b["max_completion_tokens"] for b in bridge.bodies()] == [4000, 8000]
    suggestion = out.ai_suggestions[0]
    assert suggestion.fallback_reason == "truncated"
    assert "max_completion_tokens=8000" in (suggestion.rejected_reason or "")


@pytest.mark.parametrize(
    ("status", "reason", "requests"),
    [(401, "auth_or_plan", 1), (403, "auth_or_plan", 1), (429, "provider_busy", 3),
     (503, "provider_busy", 3), (500, "provider_error", 3), (404, "provider_error", 1)],
)  # fmt: skip
def test_http_errors_become_fallbacks(
    tmp_path: Path, status: int, reason: str, requests: int
) -> None:
    rep = gq_report()
    bridge = mock_transport(steps(*[(A.HTTP_ERROR, {"status": status})] * 3))
    sleeps = Sleeps()
    out = explain(rep, cfg(tmp_path, llm="groq"), bridge.transport, sleep=sleeps)
    suggestion = out.ai_suggestions[0]
    assert suggestion.fallback_reason == reason and len(bridge.requests) == requests
    assert len(sleeps) == requests - 1
    assert deterministic_part(out) == deterministic_part(rep)


# --- Contract excerpts and catalogue -----------------------------------------------------------


def test_groq_groups_get_groq_rows_and_bharatcode_reports_are_unchanged(tmp_path: Path) -> None:
    plan = service(cfg(tmp_path, llm="groq")).prepare(gq_report(), ExplainOptions())
    document = json.loads(plan.calls[0].input_text)
    assert document["provider"] == "groq"
    assert document["contract_excerpts"]["FC-GQ-007"].startswith("[VERIFIED")
    assert "Groq C2:" in document["contract_excerpts"]["FC-GQ-007"]

    bc_plan = service(cfg(tmp_path, bc=FAKE_KEY)).prepare(report([finding()]), ExplainOptions())
    bc_doc = json.loads(bc_plan.calls[0].input_text)
    assert bc_doc["provider"] == "bharatcode"
    assert bc_doc["contract_excerpts"] == ce.excerpts_for(["FC-BC-001"])
    assert bc_plan.calls[0].request.instructions == INSTRUCTIONS


def test_a_bharatcode_report_explained_by_groq_keeps_bharatcode_excerpts(tmp_path: Path) -> None:
    plan = service(cfg(tmp_path, llm="groq")).prepare(report([finding()]), ExplainOptions())
    document = json.loads(plan.calls[0].input_text)
    assert document["provider"] == "bharatcode"
    system = plan.payloads()[0]["messages"][0]["content"]
    assert system == INSTRUCTIONS + GROQ_LIMITS + GROQ_NO_PATCH


def test_mixed_groups_name_both_contracts(tmp_path: Path) -> None:
    gq = gq_report().findings[0]
    plan = service(cfg(tmp_path, llm="groq")).prepare(report([gq, finding()]), ExplainOptions())
    document = json.loads(plan.calls[0].input_text)
    assert document["provider"] == "mixed"
    assert "Groq C2" in document["contract_excerpts"]["FC-GQ-007"]
    assert "[VERIFIED] Responses" in document["contract_excerpts"]["FC-BC-001"]
    assert "each names its contract" in plan.payloads()[0]["messages"][0]["content"]


def _groq_test_report() -> Report:
    rep = report(scenarios=[scenario("S02", [check("FC-RT-041", "S02")])], command="test")
    rep.metadata.options["mock_provider"] = "groq"
    return rep


def test_needs_review_checks_on_a_groq_run_use_groq_texts_and_rows(tmp_path: Path) -> None:
    rep = _groq_test_report()
    plan = service(cfg(tmp_path, llm="groq"), report=rep).prepare(rep, ExplainOptions())
    group = plan.selection.groups[0]
    title, remediation, _ = meta_for("FC-RT-041", "groq")
    assert (group.title, group.remediation, group.contract) == (title, remediation, "groq")
    document = json.loads(plan.calls[0].input_text)
    assert "Groq E9:" in document["contract_excerpts"]["FC-RT-041"]
    assert "BharatCode" not in group.remediation


def test_check_catalogue_is_provider_aware() -> None:
    bharatcode, groq = check_catalogue(), check_catalogue("groq")
    assert bharatcode.keys() == groq.keys()
    assert bharatcode["FC-RT-040"] == meta_for("FC-RT-040", "bharatcode")[:2]
    assert groq["FC-RT-040"] == meta_for("FC-RT-040", "groq")[:2]
    assert groq["FC-RT-040"] != bharatcode["FC-RT-040"]
    assert check_catalogue("bharatcode") == bharatcode


def test_scan_provider_groq_marks_neutral_findings_groq(tmp_path: Path) -> None:
    sec = finding("FC-SEC-002")
    sec.provider = None
    rep = report([sec])
    rep.metadata.options["provider"] = "groq"
    plan = service(cfg(tmp_path, llm="groq")).prepare(rep, ExplainOptions())
    assert plan.selection.groups[0].contract == "groq"
    rep.metadata.options["provider"] = "auto"
    plan = service(cfg(tmp_path, llm="groq")).prepare(rep, ExplainOptions())
    assert plan.selection.groups[0].contract == "bharatcode"


GROQ_CONTRACT = Path(__file__).resolve().parents[2] / "docs" / "GROQ_CONTRACT.md"


def test_every_groq_excerpt_matches_its_contract_row_verbatim() -> None:
    lines = GROQ_CONTRACT.read_text(encoding="utf-8").splitlines()
    for row, (tag, fact) in ce.GROQ_ROWS.items():
        (line,) = [text for text in lines if text.startswith(f"| {row} ")]
        cells = [cell.strip() for cell in line.strip().strip("|").split(" | ")]
        assert (cells[1], cells[-1]) == (fact, tag), f"contract drift: {row}"


def test_every_groq_rule_and_check_has_rows() -> None:
    from flightcheck.runtime.validators import CHECKS
    from flightcheck.scanner.engine import load_builtin_rules

    rows = {row for used in ce.GROQ_RULE_ROWS.values() for row in used}
    assert rows <= set(ce.GROQ_ROWS)
    rules = {rid for rid, (meta, _fn) in load_builtin_rules().items() if "groq" in meta.providers}
    assert rules and rules <= set(ce.GROQ_RULE_ROWS)
    checks = {check_id for check_id, meta in CHECKS.items() if "groq" in meta.providers}
    # Baseline exit, FlightCheck's own truncation advice, request limit: no Groq row.
    assert checks - set(ce.GROQ_RULE_ROWS) == {"FC-RT-008", "FC-RT-023", "FC-RT-060"}
