"""BharatCode support was removed in phase G6 (ADR-040): asking for it is refused with a clear
message, and reports made before that stay readable.

``tests/fixtures/legacy_reports/`` holds two real reports written by the last version that had
BharatCode (commit 261e89a) for an app that sent ``store=True`` and ``previous_response_id``.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import httpx2
import pytest
from typer.testing import CliRunner

from flightcheck import orchestrator
from flightcheck.cli.app import app
from flightcheck.core.models import CheckStatus, Report
from flightcheck.diagnostics.context import RETIRED_CHECK_REMEDIATION
from flightcheck.mock.server import MockServer
from flightcheck.reporting.json_report import read_report
from flightcheck.runtime import harness

REPO_ROOT = Path(__file__).resolve().parents[2]
LEGACY = REPO_ROOT / "tests" / "fixtures" / "legacy_reports"
REMOVED = "BharatCode support was removed from FlightCheck"
NAMES = ["bharatcode_scan", "bharatcode_test"]
runner = CliRunner()


@pytest.fixture(autouse=True)
def nothing_runs_or_sends(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("must not run, start or send anything")

    monkeypatch.setattr(MockServer, "start", boom)
    monkeypatch.setattr(harness.subprocess, "Popen", boom)
    monkeypatch.setattr(orchestrator, "run_app", boom)
    monkeypatch.setattr(httpx2.Client, "send", boom)


def _run(*args: str, **env: str) -> Any:
    return runner.invoke(app, [*args, "--no-color"], env={"COLUMNS": "200", **env})


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    (root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    return root


@pytest.fixture(params=NAMES)
def legacy(request: pytest.FixtureRequest, tmp_path: Path) -> Path:
    return Path(shutil.copy(LEGACY / f"{request.param}.json", tmp_path / "old.json"))


# --- refusals (exit 2, and what to use instead) -------------------------------------------------


def _refused(result: Any, instead: str = "use 'groq'") -> None:
    assert result.exit_code == 2, result.output
    text = " ".join(result.stderr.replace("│", " ").split())
    assert REMOVED in text and instead in text
    assert "Traceback" not in result.output


def test_scan_provider_bharatcode_is_refused(project: Path, tmp_path: Path) -> None:
    _refused(_run("scan", str(project), "--provider", "bharatcode", "--output", str(tmp_path)))
    assert not list(tmp_path.glob("*.json"))


def test_explain_llm_bharatcode_is_refused(legacy: Path) -> None:
    _refused(_run("explain", str(legacy), "--llm", "bharatcode"))
    assert not legacy.with_name("old.explained.json").exists()


@pytest.mark.parametrize(
    ("toml", "instead"),
    [
        ('[project]\nprovider = "bharatcode"\n', 'use provider = "groq"'),
        ('[explain]\nprovider = "bharatcode"\n', 'use "groq"'),
        ('[explain]\nllm = "bharatcode"\n', 'use "groq", or "none"'),
        (
            '[providers.mine]\nkind = "bharatcode"\nbase_url = "https://x.test/v1"\n',
            "use [providers.groq]",
        ),
        (
            '[providers.bharatcode]\napi_key_env = "BHARATCODE_API_KEY"\n',
            "use [providers.groq]",
        ),
    ],
)
def test_a_config_file_naming_bharatcode_is_refused(
    project: Path, legacy: Path, toml: str, instead: str
) -> None:
    (project / "flightcheck.toml").write_text(
        toml + '\n[test]\ncommand = ["python", "main.py"]\n', encoding="utf-8"
    )
    for args in (
        ["scan", str(project), "--output", str(project / "out")],
        ["test", str(project), "--allow-exec", "--output", str(project / "out")],
        ["explain", str(legacy), "--repo", str(project)],
    ):
        _refused(_run(*args), instead)


def test_an_unknown_provider_is_a_usage_error_without_the_removal_message(project: Path) -> None:
    result = _run("scan", str(project), "--provider", "nope")
    assert result.exit_code == 2 and REMOVED not in result.stderr


# --- old reports (ADR-035 item 4, option a) -----------------------------------------------------


@pytest.mark.parametrize("name", NAMES)
def test_an_old_report_still_validates_and_round_trips(name: str) -> None:
    path = LEGACY / f"{name}.json"
    report = read_report(path)
    assert report.metadata.schema_version == "1.0"
    assert "bharatcode" in {d.provider for d in report.providers_detected}
    assert {f.rule_id for f in report.findings} >= {"FC-BC-001", "FC-BC-002"}
    again = Report.model_validate_json(report.model_dump_json())
    assert again == report


def test_report_renders_an_old_report_as_html_and_terminal(legacy: Path) -> None:
    before = legacy.read_bytes()
    result = _run("report", str(legacy))
    assert result.exit_code == 0, result.output
    html = legacy.with_suffix(".html").read_text(encoding="utf-8")
    assert "FC-BC-001" in html and "bharatcode" in html
    if json.loads(before)["metadata"]["command"] == "test":
        assert "FC-RT-001" in html and "BharatCode" in html  # the mock it was run against
    result = _run("report", str(legacy), "--format", "terminal")
    assert result.exit_code == 0, result.output
    assert "Providers: bharatcode" in result.stdout and "FC-BC-001" in result.stdout
    assert legacy.read_bytes() == before


def _explained(legacy: Path) -> Report:
    return read_report(legacy.with_name("old.explained.json"))


@pytest.mark.parametrize("backend", [None, "none", "fake"])
def test_explain_on_an_old_report_says_what_it_is(legacy: Path, backend: str | None) -> None:
    args = ["--llm", backend] if backend else []
    result = _run("explain", str(legacy), *args, GROQ_API_KEY="fc-exported-for-the-app")
    assert result.exit_code == 0, result.output
    assert REMOVED in " ".join(result.output.split())
    old, new = read_report(legacy), _explained(legacy)
    assert (new.findings, new.scenarios, new.metadata) == (
        old.findings,
        old.scenarios,
        old.metadata,
    )
    by_rule = {s.rule_id: s for s in new.ai_suggestions}
    assert "FC-BC-001" in by_rule and by_rule["FC-BC-001"].remediation
    if backend == "fake":
        assert all(s.explanation for s in new.ai_suggestions)
    else:
        assert {s.fallback_reason for s in new.ai_suggestions} == {"llm_none"}


def test_dry_run_on_an_old_report_sends_no_groq_contract_for_it(legacy: Path) -> None:
    result = _run("explain", str(legacy), "--llm", "groq", "--dry-run", GROQ_API_KEY="")
    assert result.exit_code == 0, result.output
    assert "No provider contract is provided" in result.stdout
    assert "Groq contract excerpts" not in result.stdout


def test_a_retired_check_that_needs_review_still_gets_a_remediation(tmp_path: Path) -> None:
    """FC-RT-001 needed review when ``store`` was missing; it is no longer in the catalogue."""
    data = json.loads((LEGACY / "bharatcode_test.json").read_text(encoding="utf-8"))
    data["findings"] = []
    for scenario in data["scenarios"]:
        for check in scenario["checks"]:
            retired = check["check_id"] == "FC-RT-001"
            check["status"] = CheckStatus.NEEDS_REVIEW if retired else CheckStatus.SKIPPED
    path = tmp_path / "old.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    result = _run("explain", str(path), "--llm", "fake")
    assert result.exit_code == 0, result.output
    (suggestion,) = _explained(path).ai_suggestions
    assert suggestion.rule_id == "FC-RT-001"
    assert suggestion.remediation == RETIRED_CHECK_REMEDIATION
