"""Use cases: one function per command, request in, ``Report`` out. No output formatting here."""

from __future__ import annotations

import os
import platform
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from flightcheck import __version__
from flightcheck.core.config import FlightCheckConfig, RuntimeProvider, TestConfig
from flightcheck.core.errors import ConfigError
from flightcheck.core.logging import get_logger
from flightcheck.core.models import (
    AppRun,
    CheckResult,
    CheckStatus,
    Diagnostic,
    Location,
    RecordedExchange,
    RepoMetadata,
    Report,
    ReportMetadata,
    ScanRequest,
    ScenarioResult,
    Summary,
    TestRequest,
    worst_status,
)
from flightcheck.diagnostics.context import checked_provider
from flightcheck.diagnostics.service import (
    ConsentInfo,
    DiagnosticService,
    ExplainOptions,
    ExplainPlan,
)
from flightcheck.mock.server import MockServer
from flightcheck.runtime.harness import (
    AppLaunchError,
    build_child_env,
    ensure_consent,
    make_fake_key,
    resolve_cwd,
    run_app,
)
from flightcheck.runtime.scenarios import (
    KNOWN_SCENARIO_IDS,
    P1_SCENARIOS,
    SCENARIOS,
    Scenario,
)
from flightcheck.runtime.validators import (
    CHECKS,
    CheckConfig,
    by_seq,
    error_all,
    evaluate,
    meta_for,
    report_once,
    skip_all,
    to_finding,
)
from flightcheck.scanner.detect import DetectionResult, detect
from flightcheck.scanner.discovery import DiscoveryOptions
from flightcheck.scanner.engine import BharatCodeMode, GroqMode, RuleContext, run_rules
from flightcheck.scanner.parser import RepoIndex, build_index

PROVIDER_OVERRIDES = ("bharatcode", "groq", "openai_compatible")


def _provider_mode(
    request: ScanRequest, config: FlightCheckConfig
) -> tuple[BharatCodeMode, GroqMode, str | None]:
    """BharatCode rule mode, Groq rule mode and the ``declared_provider`` for detection.

    ``--provider X`` forces X's rule family on every call site and disables the other family;
    ``--provider openai_compatible`` disables both. ``[project] provider`` (a profile's kind)
    only declares the provider to detection and keeps both families in ``auto`` mode, except
    ``openai_compatible``, which disables both (ADR-025, ADR-036, ADR-037).
    """
    if request.provider_override is not None and request.provider_override not in (
        PROVIDER_OVERRIDES
    ):
        raise ConfigError(
            f"Unknown provider: {request.provider_override}",
            hint="Use --provider auto, bharatcode, groq or openai_compatible.",
        )
    name = request.provider_override or config.provider
    if name is None:
        return "auto", "auto", None
    profile = config.providers.get(name)
    kind = profile.kind if profile is not None else name
    forced = request.provider_override is not None
    if kind == "bharatcode":
        return ("forced", "disabled", "bharatcode") if forced else ("auto", "auto", "bharatcode")
    if kind == "groq":
        return ("disabled", "forced", "groq") if forced else ("auto", "auto", "groq")
    if kind == "openai_compatible":
        return "disabled", "disabled", None
    return "auto", "auto", None


def run_scan(request: ScanRequest, config: FlightCheckConfig) -> Report:
    """Discover → parse → index → detect → rules → ``Report``. Never executes repository code."""
    root = Path(request.root)
    if not root.exists():
        raise ConfigError(f"Path not found: {root} — pass a directory containing your app")
    mode, groq_mode, declared = _provider_mode(request, config)
    index = build_index(root, DiscoveryOptions.from_config(config.scan))
    detection = detect(index, declared_provider=declared)
    ctx = RuleContext(index=index, detection=detection, bharatcode_mode=mode, groq_mode=groq_mode)
    findings = run_rules(index, ctx, rule_ids=request.rule_ids, min_severity=request.min_severity)
    resolved = root.resolve()
    metadata = ReportMetadata(
        tool_version=__version__,
        generated_at=datetime.now(UTC),
        command="scan",
        options={
            "provider": request.provider_override or "auto",
            "rules": sorted(request.rule_ids) if request.rule_ids else None,
            "min_severity": request.min_severity.value,
        },
        python_version=platform.python_version(),
        platform=platform.system().lower() or "unknown",
        mock_fidelity="n/a",
    )
    repo = RepoMetadata(
        root_name=resolved.name,
        python_files_scanned=len(index.files),
        files_skipped=dict(index.skipped),
        total_bytes_scanned=index.total_bytes,
    )
    return Report(
        metadata=metadata,
        repo=repo,
        providers_detected=detection.as_list(),
        findings=findings,
        diagnostics=[*index.diagnostics, *detection.diagnostics, *ctx.diagnostics],
        summary=Summary.from_report_parts(findings),
    )


# --- test -----------------------------------------------------------------------------------

_log = get_logger("orchestrator")
_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "0.0.0.0"})


def _is_non_local_url(text: str) -> bool:
    candidate = text.strip()
    if not candidate.lower().startswith(("http://", "https://")):
        return False
    try:
        host = urlsplit(candidate).hostname
    except ValueError:
        return False
    if not host:
        return False
    host = host.lower()
    local = host in _LOCAL_HOSTS or host.endswith(".localhost") or host.startswith("127.")
    return not local


def hardcoded_base_urls(index: RepoIndex) -> list[Location]:
    """Pre-flight (plan §17.2 step 3): where a non-local base URL is a literal in the source.

    A client whose ``base_url`` is read from an environment variable can be redirected (even
    with a literal default); a literal (or one-hop constant) cannot, and neither can a raw HTTP
    call to a literal absolute URL. Uses the scanner's index only; nothing is executed.
    """
    found: dict[tuple[str, int], Location] = {}
    for binding in index.clients:
        if "base_url" not in binding.kwargs or "base_url" in binding.env_kwargs:
            continue
        value = binding.kwargs["base_url"]
        text = value if isinstance(value, str) else "".join(binding.base_url_fragments)
        if _is_non_local_url(text):
            found.setdefault((binding.location.path, binding.location.line), binding.location)
    for call in index.call_sites:
        if call.url and _is_non_local_url(call.url):
            found.setdefault((call.location.path, call.location.line), call.location)
    return sorted(found.values(), key=lambda loc: (loc.path, loc.line))


def _preflight_reason(locations: Sequence[Location]) -> str:
    where = ", ".join(f"{loc.path}:{loc.line}" for loc in locations[:5])
    if len(locations) > 5:
        where += f" and {len(locations) - 5} more"
    return (
        f"base URL is hard-coded at {where} — FlightCheck cannot redirect traffic without "
        "changing your code; read it from an environment variable"
    )


def runtime_provider(detection: DetectionResult, declared: str | None) -> RuntimeProvider:
    """The provider a ``test`` run imitates (ADR-038): ``groq`` when ``[project] provider``
    declares Groq or the repository-level detection is ``groq``; otherwise ``bharatcode``, the
    behaviour every run had before G4. A Groq model ID alone never makes a run Groq: it is only
    a supporting signal in detection (ADR-036 item 1)."""
    repo = detection.repo
    if declared == "groq" or (repo is not None and repo.provider == "groq"):
        return "groq"
    return "bharatcode"


def _check_scenario_ids(ids: Sequence[str]) -> None:
    unknown = [sid for sid in ids if sid not in KNOWN_SCENARIO_IDS]
    if unknown:
        raise ConfigError(
            f"Unknown scenario ID(s): {', '.join(sorted(set(unknown)))}",
            hint=f"Use scenario IDs from: {', '.join(KNOWN_SCENARIO_IDS)}.",
        )


def _select_scenarios(
    ids: Sequence[str], provider: RuntimeProvider = "bharatcode"
) -> tuple[list[Scenario], list[Diagnostic]]:
    _check_scenario_ids(ids)
    selected: list[Scenario] = []
    notes: list[Diagnostic] = []
    for sid in dict.fromkeys(ids):
        if sid in SCENARIOS and provider not in SCENARIOS[sid].providers:
            notes.append(
                Diagnostic(
                    level="info",
                    code="scenario_not_applicable",
                    message=f"Scenario {sid} ({SCENARIOS[sid].name}) applies to "
                    f"{' and '.join(sorted(SCENARIOS[sid].providers))} runs only; this run "
                    f"imitates {provider}, so it was not run.",
                )
            )
        elif sid in SCENARIOS:
            selected.append(SCENARIOS[sid])
        else:
            notes.append(
                Diagnostic(
                    level="info",
                    code="scenario_not_implemented",
                    message=f"Scenario {sid} ({P1_SCENARIOS[sid]}) is planned (P1) and not "
                    "implemented yet; it was not run.",
                )
            )
    return selected, notes


def _path_aliases(root: Path) -> dict[str, str]:
    """Absolute paths shown in child output → short names (no user directory layout in
    reports, like ``RepoMetadata.root_name``)."""
    aliases = {str(root.resolve()): f"<{root.resolve().name}>"}
    try:
        aliases.setdefault(str(Path.home()), "~")
    except RuntimeError:
        pass
    return aliases


def _run_scenario(
    scenario: Scenario,
    test: TestConfig,
    cwd: Path,
    parent_env: Mapping[str, str],
    path_aliases: Mapping[str, str],
    provider: RuntimeProvider = "bharatcode",
) -> tuple[AppRun | None, list[RecordedExchange], list[CheckResult]]:
    """Fresh mock + fresh child for one scenario. ``MockServerError`` propagates (exit 3).

    The mock serves both route families; ``provider`` picks the URL the child gets: BharatCode
    runs ``<mock>/api/model/v1``, Groq runs ``<mock>/openai/v1`` (and the mock root in
    ``GROQ_BASE_URL``, contract K4)."""
    fake_key = make_fake_key()
    server = MockServer(
        scenario.script_factory(), fake_key=fake_key, max_requests=test.max_requests
    )
    recorder = server.recorder
    fired: list[bool] = []

    def over_limit() -> bool:
        if len(recorder) > test.max_requests:
            fired.append(True)
            return True
        return False

    app_run: AppRun | None = None
    launch_error: AppLaunchError | None = None
    server.start()
    try:
        mock_url = server.groq_base_url if provider == "groq" else server.base_url
        env = build_child_env(parent_env, test, mock_url, fake_key, mock_root=server.origin)
        try:
            app_run = run_app(
                test.command,
                cwd,
                env,
                test.stdin,
                test.timeout_s,
                abort_when=over_limit,
                path_aliases=path_aliases,
            )
        except AppLaunchError as exc:
            launch_error = exc
    finally:
        server.stop()  # waits for in-flight requests: read the recorder only after this
    exchanges = by_seq(recorder.list())
    if launch_error is not None:
        return (
            None,
            exchanges,
            error_all(scenario, f"{launch_error.message} Hint: {launch_error.hint}.", provider),
        )
    config = CheckConfig(
        test=test,
        recording_complete=recorder.complete,
        missing_records=recorder.dropped + recorder.record_failures,
        aborted_for_limit=bool(fired),
        provider=provider,
    )
    assert app_run is not None
    _log.info(
        "scenario %s: exit=%s timed_out=%s requests=%d",
        scenario.id,
        app_run.exit_code,
        app_run.timed_out,
        len(exchanges),
    )
    return app_run, exchanges, evaluate(scenario, exchanges, app_run, config)


_ENTRY_CANDIDATES = ("app.py", "main.py")


def ready_test_section(root: Path) -> str:
    """A ready-to-paste ``[test]`` block for ``flightcheck.toml`` (§23.2).

    The variable lists are comments: their defaults depend on the run's provider (ADR-038),
    and a pasted explicit list would override the Groq defaults in a Groq project."""
    entry = next((name for name in _ENTRY_CANDIDATES if (root / name).is_file()), "app.py")
    return (
        "[test]\n"
        f'command = ["python", "{entry}", "What is the weather in Delhi?"]\n'
        'cwd = "."\n'
        "timeout_s = 60\n"
        "# base_url_env / api_key_env default to the provider's variables (set them only to\n"
        "# override): BHARATCODE_BASE_URL, OPENAI_BASE_URL / BHARATCODE_API_KEY, OPENAI_API_KEY;\n"
        "# on Groq runs GROQ_BASE_URL, OPENAI_BASE_URL / GROQ_API_KEY, OPENAI_API_KEY."
    )


@dataclass(frozen=True)
class TestPlan:
    """What ``run_test`` will run, validated before anything starts (shown in the CLI's
    execution warning panel, after the pre-flight: §23.2 order)."""

    __test__ = False  # not a pytest test class

    root: Path
    test: TestConfig
    scenarios: list[Scenario]
    notes: list[Diagnostic]
    cwd: Path
    index: RepoIndex
    preflight_refusal: str | None  # set when a hard-coded base URL means nothing will run
    preflight_path: str | None = None
    provider: RuntimeProvider = "bharatcode"  # the provider the mock imitates (ADR-038)


def require_consent(allow_exec: bool, target: str) -> None:
    """``ConsentRequiredError`` (exit 2) unless ``allow_exec``: the CLI calls this before it
    even loads the configuration. ``plan_test``/``run_test`` check again."""
    ensure_consent(allow_exec, target=target)


def plan_test(request: TestRequest, config: FlightCheckConfig) -> TestPlan:
    """Consent → path → ``[test]`` → scenarios → cwd → pre-flight. Starts nothing: the
    pre-flight only parses the code (scanner index) to find hard-coded base URLs."""
    root = Path(request.root)
    ensure_consent(request.allow_exec, target=str(root))
    if not root.is_dir():
        raise ConfigError(f"Path not found: {root} — pass the directory containing your app")
    test = config.test
    if test is None:
        raise ConfigError(
            "No [test] section in flightcheck.toml: FlightCheck does not know how to run the app.",
            hint="Add this to flightcheck.toml (adjust the command):\n" + ready_test_section(root),
        )
    if request.scenarios is not None:
        _check_scenario_ids(request.scenarios)
    else:
        _check_scenario_ids(test.scenarios)
    cwd = resolve_cwd(root, test.cwd)
    if not cwd.is_dir():
        raise ConfigError(f"[test].cwd is not a directory: {test.cwd}")
    index = build_index(root, DiscoveryOptions.from_config(config.scan))
    _, _, declared = _provider_mode(ScanRequest(root=root), config)
    provider = runtime_provider(detect(index, declared_provider=declared), declared)
    test = test.for_provider(provider)
    selected, notes = _select_scenarios(
        request.scenarios if request.scenarios is not None else test.scenarios, provider
    )
    hardcoded = hardcoded_base_urls(index)
    return TestPlan(
        root=root,
        test=test,
        scenarios=selected,
        notes=notes,
        cwd=cwd,
        index=index,
        preflight_refusal=_preflight_reason(hardcoded) if hardcoded else None,
        preflight_path=hardcoded[0].path if hardcoded else None,
        provider=provider,
    )


def run_test(
    request: TestRequest,
    config: FlightCheckConfig,
    *,
    environ: Mapping[str, str] | None = None,
    plan: TestPlan | None = None,
) -> Report:
    """Consent → pre-flight → for each selected scenario: fresh mock + fresh child → checks.

    ``environ`` is the parent environment the child's scrubbed environment is built from
    (default ``os.environ``). ``plan`` is ``plan_test(request, config)`` when the caller
    already made it (the CLI, to show the warning panel); consent is checked again either way.
    Runs nothing without ``request.allow_exec`` and nothing when the pre-flight finds a
    hard-coded non-local base URL.
    """
    ensure_consent(request.allow_exec, target=str(request.root))
    if plan is None:
        plan = plan_test(request, config)
    root, test, selected, cwd = plan.root, plan.test, plan.scenarios, plan.cwd
    provider = plan.provider
    notes = list(plan.notes)
    index = plan.index

    mode, groq_mode, declared = _provider_mode(ScanRequest(root=root), config)
    detection = detect(index, declared_provider=declared)
    static_findings = []
    scan_diagnostics: list[Diagnostic] = []
    if request.include_scan:
        ctx = RuleContext(
            index=index, detection=detection, bharatcode_mode=mode, groq_mode=groq_mode
        )
        static_findings = run_rules(index, ctx)
        scan_diagnostics = ctx.diagnostics

    reason = plan.preflight_refusal
    if reason is not None:
        notes.append(
            Diagnostic(
                level="warning",
                code="test_preflight_refused",
                message=reason,
                path=plan.preflight_path,
            )
        )
    parent_env = os.environ if environ is None else environ
    aliases = _path_aliases(root)
    runs: list[tuple[Scenario, AppRun | None, list[RecordedExchange], list[CheckResult]]] = []
    for scenario in selected:
        if reason is not None:
            runs.append((scenario, None, [], skip_all(scenario, reason, provider)))
            continue
        runs.append((scenario, *_run_scenario(scenario, test, cwd, parent_env, aliases, provider)))

    checks_once = report_once([(exchanges, checks) for _, _, exchanges, checks in runs])
    scenarios: list[ScenarioResult] = []
    for (scenario, app_run, exchanges, _), checks in zip(runs, checks_once, strict=True):
        status = worst_status(check.status for check in checks)
        assert status is not None  # every scenario has its own checks
        scenarios.append(
            ScenarioResult(
                scenario_id=scenario.id,
                name=scenario.name,
                status=status,
                app_run=app_run,
                exchanges=exchanges,
                checks=checks,
            )
        )
    runtime_findings = [
        to_finding(check, provider)
        for result in scenarios
        for check in result.checks
        if check.status is CheckStatus.FAILED
    ]
    findings = [*static_findings, *runtime_findings]
    resolved = root.resolve()
    metadata = ReportMetadata(
        tool_version=__version__,
        generated_at=datetime.now(UTC),
        command="test",
        options={
            "scenarios": [s.id for s in selected],
            "include_scan": request.include_scan,
            "timeout_s": test.timeout_s,
            "max_requests": test.max_requests,
            "mock_provider": provider,
        },
        python_version=platform.python_version(),
        platform=platform.system().lower() or "unknown",
        mock_fidelity="documentation_model",
    )
    repo = RepoMetadata(
        root_name=resolved.name,
        python_files_scanned=len(index.files),
        files_skipped=dict(index.skipped),
        total_bytes_scanned=index.total_bytes,
    )
    return Report(
        metadata=metadata,
        repo=repo,
        providers_detected=detection.as_list(),
        findings=findings,
        scenarios=scenarios,
        diagnostics=[*index.diagnostics, *detection.diagnostics, *scan_diagnostics, *notes],
        summary=Summary.from_report_parts(findings, scenarios),
    )


# --- explain (Phase 8) ----------------------------------------------------------------------


def check_catalogue(provider: RuntimeProvider = "bharatcode") -> dict[str, tuple[str, str]]:
    """Runtime check ID → (title, remediation) as a run of ``provider`` words them
    (``validators.meta_for``, ADR-038 item 9). Diagnostics may not import the runtime, so the
    orchestrator hands it the catalogue for ``needs_review`` checks (ADR-031, ADR-039)."""
    catalogue: dict[str, tuple[str, str]] = {}
    for check_id in CHECKS:
        title, remediation, _ = meta_for(check_id, provider)
        catalogue[check_id] = (title, remediation)
    return catalogue


def explain_service(
    config: FlightCheckConfig, *, report: Report | None = None, **kwargs: object
) -> DiagnosticService:
    """The diagnostic service, with the check catalogue of the provider ``report`` was run
    against (``metadata.options.mock_provider``; BharatCode without a report). ``kwargs`` are
    test injections (``transport``, ``sleep``, ``now``, ``clock``)."""
    provider = checked_provider(report) if report is not None else "bharatcode"
    return DiagnosticService(config, catalogue=check_catalogue(provider), **kwargs)  # type: ignore[arg-type]


def plan_explain(
    report: Report, config: FlightCheckConfig, options: ExplainOptions, **kwargs: object
) -> ExplainPlan:
    """Select context and build the requests; no network, no consent (also ``--dry-run``)."""
    return explain_service(config, report=report, **kwargs).prepare(report, options)


def run_explain(
    report: Report,
    config: FlightCheckConfig,
    options: ExplainOptions,
    *,
    plan: ExplainPlan | None = None,
    **kwargs: object,
) -> Report:
    """A copy of ``report`` with ``ai_suggestions``; nothing else changes (ADR-019)."""
    return explain_service(config, report=report, **kwargs).explain(report, options, plan=plan)


__all__ = [
    "ConsentInfo",
    "ExplainOptions",
    "ExplainPlan",
    "TestPlan",
    "check_catalogue",
    "explain_service",
    "plan_explain",
    "run_explain",
    "hardcoded_base_urls",
    "plan_test",
    "require_consent",
    "run_scan",
    "runtime_provider",
    "run_test",
    "ready_test_section",
]
