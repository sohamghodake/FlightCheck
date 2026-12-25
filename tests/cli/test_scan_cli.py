"""`flightcheck scan`: exit codes, JSON report, options and error messages."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from flightcheck.cli.app import app
from flightcheck.cli.render import FailOn, exceeds_fail_on
from flightcheck.core.errors import ConfigError
from flightcheck.core.models import FindingKind, Report, Severity
from flightcheck.reporting.json_report import REPORT_FILENAME, read_report, write_report

REPO_ROOT = Path(__file__).resolve().parents[2]
RULES = REPO_ROOT / "tests" / "fixtures" / "rules"
MANIFEST = json.loads((REPO_ROOT / "tests" / "fixtures" / "expected_findings.json").read_text())
runner = CliRunner()


def _scan(*args: str) -> tuple[int, str]:
    result = runner.invoke(app, ["scan", *args])
    return result.exit_code, result.output


def test_fixture_dir_json_report_matches_manifest(tmp_path: Path) -> None:
    code, out = _scan(str(RULES), "--format", "json", "--output", str(tmp_path))
    assert code == 1, out  # default --fail-on high and bad fixtures exist
    report = read_report(tmp_path / REPORT_FILENAME)
    got = sorted((f.location.path, f.location.line, f.rule_id) for f in report.findings)
    want = sorted(
        (path, item["line"], item["rule_id"])
        for path, items in MANIFEST["files"].items()
        for item in items
    )
    assert got == want
    assert report.metadata.command == "scan"
    assert report.repo is not None and report.repo.root_name == "rules"
    assert str(REPO_ROOT) not in (tmp_path / REPORT_FILENAME).read_text()


def test_fail_on_none_exits_zero(tmp_path: Path) -> None:
    code, out = _scan(str(RULES), "--fail-on", "none", "--output", str(tmp_path))
    assert code == 0, out
    assert "Exit 0 (--fail-on none)" in out


def test_bad_fixture_exits_one_with_terminal_output(tmp_path: Path) -> None:
    code, out = _scan(str(RULES / "FC-GQ-001"), "--rule", "FC-GQ-001", "--output", str(tmp_path))
    assert code == 1
    assert "FlightCheck 0.1.0 · scan" in out
    assert "Providers: groq (high" in out
    assert "FC-GQ-001" in out and "bad_store_true.py" in out and "L18" in out
    assert "static · high" in out
    assert "2 findings (2 high)" in out
    assert "Exit 1 (findings ≥ high)" in out


def test_good_fixture_exits_zero(tmp_path: Path) -> None:
    target = RULES / "FC-GQ-001" / "good_store_false.py"
    code, out = _scan(str(target), "--rule", "FC-GQ-001", "--output", str(tmp_path))
    assert code == 0, out
    assert "No findings" in out
    assert "1 file scanned" in out


def test_hypotheses_need_fail_on_hypotheses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No built-in rule reports a hypothesis since FC-BC-007 was retired (ADR-040); the kind and
    the option stay, so a scan result is changed into one here."""
    from flightcheck.orchestrator import run_scan

    def as_hypotheses(*args: Any, **kwargs: Any) -> Report:
        report = run_scan(*args, **kwargs)
        found = [f.model_copy(update={"kind": FindingKind.HYPOTHESIS}) for f in report.findings]
        return report.model_copy(update={"findings": found})

    monkeypatch.setattr("flightcheck.cli.app.run_scan", as_hypotheses)
    target = str(RULES / "FC-GQ-001")
    only = ("--rule", "FC-GQ-001")
    code, out = _scan(target, *only, "--fail-on", "low", "--output", str(tmp_path))
    assert code == 0
    assert "hypothesis · high" in out
    flags = ("--fail-on", "low", "--fail-on-hypotheses", "--output", str(tmp_path))
    code, _ = _scan(target, *only, *flags)
    assert code == 1


def test_missing_path_exits_two(tmp_path: Path) -> None:
    code, out = _scan(str(tmp_path / "nope"))
    assert code == 2
    assert "Path not found:" in out and "pass a directory containing your app" in out


def test_unknown_rule_exits_two_with_valid_ids(tmp_path: Path) -> None:
    code, out = _scan(str(RULES), "--rule", "FC-GQ-999", "--output", str(tmp_path))
    assert code == 2
    assert "FC-GQ-999" in out and "FC-GQ-001" in out and "FC-GQ-008" in out


def test_html_format_writes_json_and_html_and_prints_paths(tmp_path: Path) -> None:
    """Phase 9 (ADR-032): ``html`` = JSON + HTML, both paths printed, no tables."""
    code, out = _scan(str(RULES), "--format", "html", "--output", str(tmp_path))
    assert code == 1, out  # exit codes do not depend on the format
    lines = out.splitlines()
    assert lines[0] == f"Report written: {tmp_path / REPORT_FILENAME}"
    assert lines[1] == f"HTML report written: {tmp_path / 'flightcheck-report.html'}"
    assert len(lines) == 2 and "FC-GQ-001" not in out
    html = (tmp_path / "flightcheck-report.html").read_text(encoding="utf-8")
    assert html.startswith("<!doctype html>") and "FC-GQ-001" in html
    assert str(REPO_ROOT) not in html


def test_all_format_prints_tables_and_writes_both(tmp_path: Path) -> None:
    code, out = _scan(str(RULES / "FC-GQ-001"), "--format", "all", "--output", str(tmp_path))
    assert code == 1, out
    assert "FlightCheck 0.1.0 · scan" in out and "FC-GQ-001" in out
    assert f"HTML report written: {tmp_path / 'flightcheck-report.html'}" in out
    assert out.rstrip().splitlines()[-1].startswith("Exit 1 (findings ≥ high).")
    assert (tmp_path / REPORT_FILENAME).is_file()
    assert (tmp_path / "flightcheck-report.html").is_file()


def test_terminal_format_writes_no_html(tmp_path: Path) -> None:
    _scan(str(RULES / "FC-GQ-001"), "--output", str(tmp_path))
    assert not (tmp_path / "flightcheck-report.html").exists()


def test_exit_line_names_explain_only_when_there_is_something_to_explain(
    tmp_path: Path,
) -> None:
    """ADR-025 item 5 / ADR-032: the explain hint names the written report."""
    target = RULES / "FC-GQ-001"
    code, out = _scan(str(target), "--fail-on", "none", "--output", str(tmp_path))
    report_path = tmp_path / REPORT_FILENAME
    assert (
        f"Exit 0 (--fail-on none). Next: flightcheck test {target} --allow-exec · "
        f"flightcheck explain {report_path}"
    ) in out
    good = RULES / "FC-GQ-001" / "good_store_false.py"
    code, out = _scan(str(good), "--rule", "FC-GQ-001", "--output", str(tmp_path / "g"))
    assert code == 0 and "No findings" in out
    assert "flightcheck explain" not in out
    assert f"Next: flightcheck test {good} --allow-exec" in out


def test_empty_directory_exits_zero_with_notice(tmp_path: Path) -> None:
    code, out = _scan(str(tmp_path))
    assert code == 0, out
    assert "No Python files found" in out
    assert (tmp_path / ".flightcheck" / REPORT_FILENAME).is_file()
    assert (tmp_path / ".flightcheck" / ".gitignore").read_text() == "*\n"


def test_rule_filter_and_min_severity(tmp_path: Path) -> None:
    out_dir = tmp_path / "o"
    code, _ = _scan(str(RULES), "--rule", "fc-gq-005", "--format", "json", "--output", str(out_dir))
    report = read_report(out_dir / REPORT_FILENAME)
    assert code == 0  # FC-GQ-005 findings are medium
    assert {f.rule_id for f in report.findings} == {"FC-GQ-005"}
    _scan(str(RULES), "--min-severity", "high", "--format", "json", "--output", str(out_dir))
    report = read_report(out_dir / REPORT_FILENAME)
    assert report.findings and all(f.severity.rank >= Severity.HIGH.rank for f in report.findings)
    assert {f.severity.value for f in report.findings} == {"high", "critical"}


def test_provider_openai_compatible_disables_groq_rules(tmp_path: Path) -> None:
    code, out = _scan(
        str(RULES / "FC-GQ-001"), "--provider", "openai_compatible", "--output", str(tmp_path)
    )
    report = read_report(tmp_path / REPORT_FILENAME)
    assert code == 1, out  # FC-SEC-001 (high) on good_other_provider.py still counts
    assert not [f for f in report.findings if f.rule_id.startswith("FC-GQ-")]
    # provider-independent rules (FC-GEN/FC-SEC) are not disabled by the override
    assert {f.rule_id for f in report.findings} >= {"FC-GEN-004", "FC-GEN-005"}


def test_output_path_that_is_a_file_exits_two(tmp_path: Path) -> None:
    blocker = tmp_path / "file.txt"
    blocker.write_text("x")
    code, out = _scan(str(RULES / "FC-GQ-001"), "--output", str(blocker))
    assert code == 2
    assert "not a directory" in out


def test_internal_error_exits_three(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args: object, **kwargs: object) -> Report:
        raise RuntimeError("unexpected")

    monkeypatch.setattr("flightcheck.cli.app.run_scan", boom)
    code, out = _scan(str(tmp_path))
    assert code == 3
    assert "re-run with -v" in out


def test_exceeds_fail_on_thresholds(tmp_path: Path) -> None:
    _scan(str(RULES), "--format", "json", "--output", str(tmp_path))
    report = read_report(tmp_path / REPORT_FILENAME)
    assert exceeds_fail_on(report, FailOn.HIGH, include_hypotheses=False)
    assert exceeds_fail_on(report, FailOn.CRITICAL, include_hypotheses=False)  # FC-SEC-001
    gq_only = report.model_copy(
        update={"findings": [f for f in report.findings if f.rule_id.startswith("FC-GQ-")]}
    )
    assert not exceeds_fail_on(gq_only, FailOn.CRITICAL, include_hypotheses=False)
    assert not exceeds_fail_on(report, FailOn.NONE, include_hypotheses=True)
    only_hypotheses = report.model_copy(
        update={
            "findings": [
                f.model_copy(update={"kind": FindingKind.HYPOTHESIS}) for f in report.findings
            ]
        }
    )
    assert not exceeds_fail_on(only_hypotheses, FailOn.LOW, include_hypotheses=False)
    assert exceeds_fail_on(only_hypotheses, FailOn.LOW, include_hypotheses=True)


# --- json_report reader/writer --------------------------------------------------------------


def test_read_report_rejects_unknown_major(tmp_path: Path) -> None:
    _scan(str(RULES / "FC-GQ-001"), "--format", "json", "--output", str(tmp_path))
    path = tmp_path / REPORT_FILENAME
    data = json.loads(path.read_text())
    data["metadata"]["schema_version"] = "2.0"
    path.write_text(json.dumps(data))
    with pytest.raises(ConfigError, match="Unsupported report schema version") as info:
        read_report(path)
    assert info.value.exit_code == 2


@pytest.mark.parametrize("content", ["not json", "[]", '{"metadata": {}}'])
def test_read_report_rejects_garbage(tmp_path: Path, content: str) -> None:
    path = tmp_path / "r.json"
    path.write_text(content)
    with pytest.raises(ConfigError):
        read_report(path)


def test_write_report_redacts_and_round_trips(tmp_path: Path) -> None:
    _scan(str(RULES / "FC-GQ-001"), "--format", "json", "--output", str(tmp_path))
    report = read_report(tmp_path / REPORT_FILENAME)
    secret = "sk-" + "Z9y8X7w6V5u4T3s2R1q0"
    dirty = report.model_copy(
        update={"findings": [report.findings[0].model_copy(update={"message": secret})]}
    )
    path = write_report(dirty, tmp_path / "again")
    assert secret not in path.read_text()
    assert read_report(path).findings[0].rule_id == "FC-GQ-001"
