# Implementation status — updated 2026-12-25 (Phase G6)

| Phase | Title                                                                     | Status      | Date       | Commit                                         | Notes                                                    |
| ----- | ------------------------------------------------------------------------- | ----------- | ---------- | ---------------------------------------------- | -------------------------------------------------------- |
| 0     | Scope freeze, repository bootstrap, continuity docs                       | done        | 2026-11-06 | `chore: bootstrap repository (phase 0)`        | Gates green on 3.11 and 3.12 locally; see PHASE_00.md     |
| 1     | Core foundation: models, config, errors, logging, redaction, paths        | done        | 2026-11-06 | `feat(core): models, config, redaction, logging, paths (phase 1)` | 99 tests; ADR-010, ADR-023; see PHASE_01.md |
| 2     | Discovery, AST index, provider detection                                  | done        | 2026-11-06 | `feat(scanner): discovery, AST index, provider detection (phase 2)` | 213 tests; ADR-011, ADR-024; see PHASE_02.md |
| 3     | Rule engine, BharatCode contract rules, `scan`, JSON + terminal output    | done        | 2026-11-07 | `feat: scan command with BharatCode contract rules (phase 3)` | 305 tests; ADR-012, ADR-025; see PHASE_03.md |
| 4     | Robustness and security rules, fixture suite, evaluation script           | done        | 2026-11-07 | `feat(rules): robustness and security rules, fixture suite, eval (phase 4)` | 412 tests; ADR-013, ADR-026; see PHASE_04.md |
| 5A    | Mock provider: payloads, faults, recorder, non-streaming endpoints        | done        | 2026-11-07 | `feat(mock): contract-aware mock, non-streaming (phase 5A)` | 544 tests; ADR-014, ADR-027; see PHASE_05A.md |
| 5B    | Mock provider: streaming, server thread, OpenAI-SDK compatibility         | done        | 2026-11-07 | `feat(mock): streaming, server runner, SDK compatibility (phase 5B)` | 625 tests; ADR-015; see PHASE_05B.md |
| 6     | Provider adapters and capability registry                                 | done        | 2026-11-07 | `feat(providers): BharatCode adapter and capability registry (phase 6)` | 982 tests; ADR-016, ADR-028; generic adapter (P1) not built; see PHASE_06.md |
| 7A    | Runtime harness, validators, scenarios S01/S02/S04                        | done        | 2026-11-07 | `feat(runtime): harness, validators, scenarios S01 S02 S04 (phase 7A)` | 1118 tests; ADR-017, ADR-018, ADR-029; `run_test` internal only; see PHASE_07A.md |
| 7B    | Scenarios S03/S05/S06, `test` command, runtime expectations               | done        | 2026-11-09 | `feat: test command with truncation, tool and stream-failure scenarios (phase 7B)` | 1188 tests; ADR-030; `--config` deferred (P1); see PHASE_07B.md |
| 8     | AI diagnostics and `explain`                                              | done        | 2026-11-09 | `feat(diagnostics): explain command with BharatCode backend (phase 8)` | 1282 tests; ADR-019, ADR-020, ADR-031; agent loop (P1) not built; no live run (no key); see PHASE_08.md |
| 9     | HTML report, `report` command, CI workflows                               | done        | 2026-11-09 | `feat(report): HTML report and CI integration (phase 9)` | 1322 tests; ADR-021, ADR-032; dogfood fix in the parser; `ci` command and Markdown (P1) not built; see PHASE_09.md |
| 10    | Live BharatCode probe and golden transcripts                              | dropped     | 2026-11-18 |                                                | Dropped (BharatCode abandoned, 2026-11-18); ADR-035; ADR-022 void |
| 11    | Security hardening, architecture tests, QA pass                           | done        | 2026-11-09 | `test: security and architecture hardening (phase 11)` | 1445 tests; ADR-033, ADR-034; 0 leaks; redact fix (JSON-escaped values); see PHASE_11.md |
| 12    | Documentation, demo, `BharatCode.txt`, submission                         | dropped     | 2026-11-18 |                                                | Dropped (BharatCode abandoned, 2026-11-18); ADR-035      |
| G1    | Groq contract and migration decision                                      | done        | 2026-11-18 | `docs: Groq contract and migration plan (phase G1)` | Docs only; docs/GROQ_CONTRACT.md; ADR-035, ADR-022 void; see PHASE_G1.md |
| G2    | Groq detection, provider profile, constants, redaction                    | done        | 2026-11-18 | `feat: Groq provider profile and detection (phase G2)` | 1520 tests; ADR-036; same chat as G1; see PHASE_G2.md |
| G3    | Groq static rules (`FC-GQ-*`), GEN/SEC adaptations                        | done        | 2026-11-18 | `feat(rules): Groq contract rules (phase G3)`  | 1691 tests; ADR-037; FC-GQ-016 held (G5), FC-GQ-020 reserved; see PHASE_G3.md |
| G4    | Groq mock, scenarios and runtime checks                                   | done        | 2026-11-18 | `feat(runtime): Groq mock, scenarios and runtime checks (phase G4)` | 1907 tests; ADR-038; FC-RT-045 (P1) deferred; see PHASE_G4.md |
| G5    | Groq adapter, `explain --llm groq`, live verification                     | done        | 2026-12-25 | `feat: Groq adapter, explain --llm groq and live verification (phase G5)` | 2077 tests; ADR-039; live probe ran 2026-12-25; FC-GQ-016 retired; see PHASE_G5.md |
| G6    | BharatCode removal (A), README and demo (B)                               | done        | 2026-12-25 | `feat!: remove BharatCode, Groq is the only provider (phase G6)`, `docs: Groq README, reproducible demo and project cleanup (phase G6)` | 1998 tests; ADR-040; see PHASE_G6.md |

The commit column names the phase commit by its message; find its hash with
`git log --oneline --grep "phase <N>"`.

Rows up to phase 12 describe the project when BharatCode was its provider; that path was removed in
G6 (ADR-040).

## Current state

- **Commands**: `scan`, `test`, `explain`, `report` (docs/CI.md has the exit codes). `scan` runs
  FC-GQ-001…015/017…019, FC-GEN-001…007 and FC-SEC-001…002. `test` needs `--allow-exec`; scenarios
  S01–S06, plus S11 on Groq runs. `explain` uses `--llm none` (default), `fake` or `groq`.
- **Provider**: Groq is the only contract (docs/GROQ_CONTRACT.md, read 18 Nov 2026, checked live once
  on 25 Dec 2026: docs/GROQ_LIVE_RESULTS.md). An app that is not a Groq app gets the neutral rules
  and a generic mock run (ADR-040). `bharatcode` is refused with exit 2; old reports stay readable.
- **Structure**: docs/ARCHITECTURE.md. Rules, checks, gating and limits: docs/RULES.md. Report
  schema 1.0: docs/report.schema.json (drift-checked).
- **Tests**: 2041 offline, plus 4 opt-in live tests in `tests/live`. `FLIGHTCHECK_NO_NETWORK=1` is set
  for every test. 18 fixture apps in `tests/fixtures/apps`; exact expectations in
  `expected_findings.json` and `expected_runtime.json`; two real pre-G6 reports in
  `tests/fixtures/legacy_reports`.
- **Evaluation**: `python scripts/eval_fixtures.py --check --runtime` (docs/EVALUATION.md).
- **CI**: `.github/workflows/ci.yml` runs lint, format, tests, both evaluation gates and the dogfood
  scan on Python 3.11/3.12/3.13. G5 (261e89a) is pushed and its CI is green on all three (confirmed
  by the developer, 2026-12-25).
- **Demo**: `examples/{broken_app,fixed_app}`, `scripts/make_demo.py` → `docs/assets/`, docs/DEMO.md.
  `tests/cli/test_examples.py` fails when the committed image no longer matches the output.
- G6 (09ab2a2) and the demo recording (ebaaffd) are pushed; CI is green for both (2026-12-25).
- **After G6** (ADR-041, 2026-12-25): FC-GEN-007 on a name or call is `low`/`low` instead of
  `high`/`low`; model checks follow `model=MODEL` to a string constant in the same file.
- **Real apps** (ADR-042, 2026-12-25): 36 of 47 findings right on five public apps; the false HIGH on
  token-count names (FC-SEC-002) is fixed; "only direct calls are seen" is a stated limit.
- **Known broken**: nothing.
- **Live probe**: `scripts/groq_probe.py`. Re-run it only with the developer's key and consent; the
  account allowed 10 requests per minute and 100 per day. Never paste a key.
- **Plan**: `docs/FLIGHTCHECK_IMPLEMENTATION_PHASE_PLAN.md`, local-only and git-ignored (ADR-000);
  BharatCode-era reference.

## What remains

- No phase is planned after G6. Everything that remains is optional (P1): the `ci` command,
  Markdown output, the tool-using
  diagnostic agent, FC-GEN-008/009, FC-SEC-003, FC-GQ-020, FC-RT-010/031/042/043/045, scenarios
  S02b/S07–S10, `use_current_python`, `--force-exec`, `flightcheck test --config FILE`, the generic
  OpenAI-compatible adapter and the `providers` command, the live `error`-event form as a mock
  fault, a rule for file/audio input on /responses (R13), golden response shapes for the mock.

## Dropped / deferred (per plan §7.3)

- Dropped (developer, 2026-11-18): BharatCode as the target provider; phases 10 (live probe)
  and 12 (`BharatCode.txt`, Build League submission) are dropped. Groq replaces BharatCode
  (ADR-035); the Build League overlap check (ADR-009) no longer applies.
- Dropped (developer, 2026-11-09): the plan's 21:00 IST code freeze on 10 Nov (§27 Phase 12
  item 24, §4 budget). There is no code freeze; this overrides the plan.
- Deferred from Phase 0: a committed lock file (`uv.lock` or `requirements-lock.txt`); see
  ADR-008.
