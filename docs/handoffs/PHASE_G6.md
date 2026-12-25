# Phase G6 handoff — BharatCode removed, repo made interview ready

- Date / session: 2026-12-25, Claude Code chat 5 of the Groq split (G6 only).
- Status: done. Part A (removal) and part B (README, demo, metadata), one commit each; not pushed.
- What was built (files, public functions):
  - Removed: `scanner/rules/bharatcode.py`, `providers/bharatcode.py`, the BharatCode mock routes,
    profiles, constants and excerpts, FC-RT-001/003/004/005, 27 `FC-BC-*` rule fixtures,
    BharatCode.txt, docs/BHARATCODE_CONTRACT.md.
  - `providers/openai_shape.py`: `OpenAIShapedAdapter`, `capabilities_used`, `safe_path` (the code
    `GroqAdapter` used to inherit from the BharatCode adapter).
  - Generic runs (`RuntimeProvider = groq | openai_compatible`): neutral mock routes at `/v1`,
    `scenarios.check_ids_for`, neutral texts in `validators.meta_for`.
  - `core.config`: `REMOVED_PROVIDER`, `_reject_removed_provider`; `cli/render.py`: `parse_provider`,
    `parse_llm`; `diagnostics/context.py`: `is_legacy_report`, `LEGACY_NOTE`.
  - Part B: README.md rewritten; `examples/broken_app` and `examples/fixed_app` (one small Groq app,
    four mistakes: three that `scan` finds, one that only `test` finds); `scripts/make_demo.py`
    (`make_svg`, `make_html`, `check_public`) writes docs/assets/demo.svg and, with `--allow-exec`,
    docs/assets/sample-report.html; docs/DEMO.md; pyproject classifiers and URLs.
- Tests added (files, count) and gate results:
  - New: `tests/cli/test_removed_provider.py` (27: refusals, old reports), `tests/unit/test_terminal.py`
    (4), `tests/providers/test_openai_shape.py` (95, ported from `test_bharatcode_adapter.py`).
  - 1987 offline tests, was 2077 (−90). By category (net):
    - −36 rules and fixtures: `FC-BC-*` detection, their fixtures and mode gating
      (`test_rules_fixtures`, `test_fixture_suite`, `test_engine`); the 5 fixtures with neutral
      behaviour moved to `FC-GQ-*`.
    - −20 detection and gating: BharatCode signals, ties between BharatCode and Groq, and the
      BharatCode columns of the mode tables.
    - −31 providers: the BharatCode half of tests that ran once per provider (error mapping,
      capability profile, retry), its payloads and pre-flight. `test_bharatcode_adapter.py`
      (106 tests) became `test_openai_shape.py` (95).
    - −12 mock: BharatCode's 400s and its model list; +3 Groq tests replace what they covered
      (all violations recorded, a 400 does not consume the script, 400s come before a stream).
    - −17 runtime: the four retired checks and BharatCode's budget and catalogue variants.
    - −12 security: the leak matrix no longer has a BharatCode backend; its generic run and its Groq
      run both stay.
    - +38 new: CLI refusals and old reports (27, minus 3 CLI twins of existing Groq tests), config
      refusals, HTML notices, terminal labels; −1 import test of a deleted module.
  - Part A gates, Python 3.12 (macOS), all green: ruff check and format, 1987 tests, evaluation
    96/96 static and 348/348 runtime (was 159/159 and 393/393; both dropped only with the retired
    rules, checks and fixtures), dogfood scan, and `pip install .` in a fresh venv with
    `flightcheck --version` and a scan.
  - Part B: `tests/cli/test_examples.py` (10: exact findings, the runtime failures, the committed image
    against today's output, no key-shaped strings, no local paths) and one HTML report test; 1998 tests.
    All gates green again. Every README and DEMO command was run in a fresh venv on a clean clone.
- Decisions made (ADR ids): ADR-040 (removal; generic runs, approved by the developer on 2026-12-25;
  reports stay 1.x; `explain` defaults to none; `bc_live_` still masked; status of older ADRs).
  Part B, no ADR: classifier "3 - Alpha" instead of "2 - Pre-Alpha" (the four commands work and are
  tested, but there is no release and no accuracy measured on real projects); version stays 0.1.0; no
  licence, tag or release (developer's decision).
- Every changed expected result (scratch script comparing 261e89a's manifests with the new ones):
  - `expected_findings.json`: all 97 surviving rule fixtures identical. Apps: 16 of 18 identical (8 of
    them after a rename); the other two only swap retired FC-BC findings for Groq ones:

    | Old app | New app | Change |
    | ------- | ------- | ------ |
    | bc_bad_budget_model | groq_bad_budget_model | FC-BC-005/006 → FC-GQ-005 (L26), FC-GQ-006 (L23) |
    | bc_bad_stateful | groq_bad_previous_response | FC-BC-001/002 ×2 → FC-GQ-002 ×2 (`store=True` is covered by groq_bad_stateful) |
    | bc_bad_hosted_tools | deleted | twin: groq_bad_builtin_tools |

  - `expected_runtime.json`: the 6 original `groq_*` apps are identical. Every S02–S06 result of every
    converted app is identical too. In S01 the retired FC-RT-001/003/004/005 are gone; converted
    Groq apps gain FC-RT-009, FC-RT-015 and S11 (FC-RT-044). `groq_bad_tool_pairing` now uses Chat, so
    its Responses-only check FC-RT-002 is `skipped` instead of `passed`; on Responses a
    dict tool output is only `needs_review` for Groq, and the app exists to show a real failure.
  - Approved entries: `openai_plain` is a generic run (FC-RT-006/007 and the retired checks gone; S01
    failed → passed because FC-RT-007 judged an OpenAI model by BharatCode's list).
    `openai_good_chat_tools` (was bc_good_chat_stream) is the second generic app.
    `known_fp_helper_check` became a Groq app; its known false positive (FC-GEN-001, L31) is kept.
- Files that still mention BharatCode (`git ls-files | xargs grep -il bharatcode`), each on purpose:
  - History: docs/DECISIONS.md, docs/handoffs/*, docs/IMPLEMENTATION_STATUS.md, docs/GROQ_CONTRACT.md
    (intro and §4), docs/RULES.md (retired IDs, refusal, `bc_live_`), CLAUDE.md.
  - Legacy report value: `core/models.py`, docs/report.schema.json, `reporting/{terminal,html_report}.py`,
    `diagnostics/context.py`.
  - Refusal messages: `core/config.py`, `cli/render.py`.
  - Redaction and environment scrubbing: tests `test_redact`, `test_scan_redaction`, `test_leak_matrix`,
    `test_harness`, `test_scenarios_7a` (planted variables that must not leak).
  - Tests of the above: `test_removed_provider`, `test_config`, `test_context`, `test_html_report`,
    `test_terminal`, `test_groq_adapter`, `test_groq_runtime`, `test_rules_fixtures`, and
    `tests/fixtures/legacy_reports/`.
- Deviations from the plan and why:
  - The shared adapter code went into `openai_shape.py`, not into `groq.py` (ADR-040 item 3).
- Out-of-scope changes (file, reason, test):
  - Bug fixed: explanations written by Groq were labelled "BharatCode <model>" in the terminal and "no
    model (deterministic fallback)" in the HTML report. `reporting/{terminal,html_report}.py`;
    `tests/unit/test_terminal.py`, `tests/unit/test_html_report.py`.
  - The "By verification level" table spilled out of its card in the HTML report (seen in the sample
    report); wider cards in `report.html.j2`; `test_html_report.py`.
- Known issues / limitations:
  - `pip install "git+https://github.com/..."` can only be checked after the push; it was tested from a
    local clone.
  - GitHub shows docs/assets/sample-report.html as source, so the README says to download it.
  - `provider_conflict` can no longer happen with real code (only Groq gives `high` signals); kept as a
    safeguard, unit-tested.
  - No rule reports a `hypothesis` any more; the kind and `--fail-on-hypotheses` stay.
  - A generic run checks no contract at all, so it says nothing about, say, OpenAI's own limits.
- Exact next step for the next phase: none planned. Optional work is listed in
  docs/IMPLEMENTATION_STATUS.md.
