"""The demo (README, docs/DEMO.md) cannot go stale: the example apps give exactly the findings the
documents describe, and the files in docs/assets match what the current code prints."""

from __future__ import annotations

import html
import importlib.util
import re
from pathlib import Path
from types import ModuleType

import pytest

from flightcheck.core.config import FlightCheckConfig, load_config
from flightcheck.core.models import CheckStatus, ScanRequest, TestRequest
from flightcheck.orchestrator import run_scan, run_test
from flightcheck.scanner.ast_utils import prefixed_secrets

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "examples"
ASSETS = ROOT / "docs" / "assets"
BROKEN_FINDINGS = [
    ("FC-GEN-001", 51, "medium"),
    ("FC-GQ-006", 51, "high"),
    ("FC-GEN-007", 68, "high"),
]


def _scan(name: str) -> list[tuple[str, int, str]]:
    report = run_scan(ScanRequest(root=EXAMPLES / name), FlightCheckConfig())
    return [(f.rule_id, f.location.line, f.severity.value) for f in report.findings if f.location]


def test_scan_finds_three_mistakes_in_the_broken_app_and_none_in_the_fixed_one() -> None:
    assert _scan("broken_app") == BROKEN_FINDINGS
    assert _scan("fixed_app") == []


@pytest.mark.slow
@pytest.mark.parametrize(
    ("name", "failed"),
    [
        # FC-RT-012 (wrong tool_call_id) is the fourth mistake: only running the app shows it.
        ("broken_app", {"FC-RT-007", "FC-RT-012", "FC-RT-013", "FC-RT-020"}),
        ("fixed_app", set()),
    ],
)
def test_running_the_examples_on_the_mock(name: str, failed: set[str]) -> None:
    root = EXAMPLES / name
    report = run_test(TestRequest(root=root, allow_exec=True), load_config(root, environ={}))
    checks = [check for scenario in report.scenarios for check in scenario.checks]
    assert {c.check_id for c in checks if c.status is CheckStatus.FAILED} == failed
    assert not [c for c in checks if c.status is CheckStatus.ERROR]
    assert report.metadata.options["mock_provider"] == "groq"


def test_the_examples_hold_no_key_shaped_string() -> None:
    files = [p for p in EXAMPLES.rglob("*") if p.is_file() and ".flightcheck" not in p.parts]
    assert {p.name for p in files} >= {"main.py", "flightcheck.toml"}
    for path in files:
        if path.suffix in {".py", ".toml"}:
            assert not prefixed_secrets(path.read_text(encoding="utf-8")), path


def _make_demo() -> ModuleType:
    spec = importlib.util.spec_from_file_location("make_demo", ROOT / "scripts" / "make_demo.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _svg_text(svg: str) -> str:
    """The text of the image without its styling, which may differ between Rich versions."""
    texts = re.findall(r"<text[^>]*>(.*?)</text>", svg, flags=re.DOTALL)
    return " ".join(html.unescape(" ".join(texts)).split())


@pytest.mark.parametrize("term", ["xterm-256color", "dumb"])
def test_the_demo_image_is_what_scan_prints_today(
    term: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TERM", term)
    monkeypatch.chdir(ROOT)
    committed = _svg_text((ASSETS / "demo.svg").read_text(encoding="utf-8"))
    assert "FC-GQ-006" in committed and "No findings" in committed
    assert committed == _svg_text(_make_demo().make_svg()), "run python scripts/make_demo.py"


def test_the_sample_report_shows_the_same_mistakes() -> None:
    sample = (ASSETS / "sample-report.html").read_text(encoding="utf-8")
    for rule_id, _line, _severity in BROKEN_FINDINGS:
        assert rule_id in sample
    assert "FC-RT-012" in sample and "broken_app" in sample


@pytest.mark.parametrize("name", ["demo.svg", "sample-report.html"])
def test_published_files_hold_no_local_path_and_load_nothing(name: str) -> None:
    text = (ASSETS / name).read_text(encoding="utf-8")
    assert not re.search(r"/Users/|/home/|/private/|/var/folders/|[A-Z]:\\\\?Users", text)
    assert "@font-face" not in text and "<script" not in text


def test_make_demo_refuses_to_publish_a_local_path() -> None:
    with pytest.raises(SystemExit, match="private path"):
        _make_demo().check_public("x.svg", f"report: {ROOT}/examples")
