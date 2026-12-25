# Phase G5 handoff — Groq adapter, `explain --llm groq`, live verification

- Date / session: 2026-12-25, Claude Code chat 4 of the Groq split (G5 only; started 2026-11-18).
- Status: done (P0). P1 not built (see "Deviations").
- What was built (files, public functions):
  - `providers/groq.py`: `GroqAdapter`, `groq_error_from_response`, `groq_request_id`,
    `clamp_budget`, `raw_request` (for the probe). `providers/sse.py`: `groq_chat_events`.
    `providers/registry.py` builds it; `core/config.py` retry policy and `GROQ_LIVE_DATE`.
  - `diagnostics/`: backend `groq` (`build_groq_request`, `preview_chat_payload`,
    `response_format`), excerpts per contract (`GROQ_ROWS`, `GROQ_RULE_ROWS`, `excerpts_for`),
    `checked_provider`, `Group.contract`. `orchestrator.check_catalogue(provider)`.
  - CLI: `--llm groq`; the consent panel and dry run name the provider and host.
  - `scripts/groq_probe.py` (43 planned requests; sends nothing without `--go-live`) and
    `tests/live/test_groq_live.py` (needs `FLIGHTCHECK_LIVE=1` and the key).
  - Live results applied: docs/GROQ_CONTRACT.md rows and §2, FC-GQ-001/002/003/004/005/009/011/014
    texts, FC-RT-002/006/009/012/014/015/030 texts, `core.contract` and the mock (see ADR-039).
- Tests added (files, count) and gate results:
  - New: `tests/providers/test_groq_adapter.py`, `tests/providers/test_groq_probe.py`,
    `tests/diagnostics/test_groq_explain.py`, `tests/live/test_groq_live.py`. Extended: the leak
    matrix (Groq answers, a Groq error, the Groq dry run), `test_explain_cli.py`, `test_groq_mock.py`,
    `test_groq_rules.py`, `test_groq_contract.py`, `test_groq_runtime.py`.
  - Changed assertions, each because a live answer replaced an [UNVERIFIED] claim: the texts now
    say "observed once"; `safety_identifier` and `prompt_cache_key` moved from "rejected" to
    "accepted" (mock and contract tests); `status_unverified` became `status_observed_once`.
  - 2077 tests (+170) on Python 3.12 (macOS). `ruff check .`, `ruff format --check .`,
    `pytest -m "not live"`, `python scripts/eval_fixtures.py --check --runtime` (159/159, runtime
    393/393) and the dogfood scan are green. Two expected_findings.json
    severities changed with the developer's approval (FC-GQ-009 `bad_penalty_and_metadata` low →
    medium, FC-GQ-011 `bad_schema_with_stream` medium → low); no expected_runtime.json entry did.
    docs/EVALUATION.md needed no regeneration.
  - Mutation spot-checks: 6 of 7 killed at first; the budget-boundary one survived and now has a
    test.
- Live runs: the probe ran once, 2026-12-25 07:23 UTC, 49 requests (six repeats after a 429), by the
  developer in their own terminal. The live tests ran three
  times the same day: chat, chat stream and /responses passed; `explain` failed each time (a schema
  break in an unrecorded place; a patch without a snippet; seven `fix_steps`). Fixed as ADR-039
  item 5 says; the fourth run passed
  (one valid explanation, observed once). About 57 of the 60 budgeted requests were used.
- Decisions made (ADR ids): ADR-039 (adapter, meaning of `llm = None`, consent, excerpts, live
  evidence wording, FC-GQ-016 retired, mock stream failure kept).
- Deviations from the plan and why:
  - The uncommitted work of 2026-11-18 was lost when the folder was cloned again; it was restored
    from the session log and re-verified.
  - P1 not built: golden response shapes for the mock, and FC-RT-045 (no tool call with invalid
    arguments could be provoked, so its pass criterion is still not crisp).
- Out-of-scope changes (file, reason, test):
  - `providers/http.py`: the timeout hint named BharatCode's queue; Groq gets its own text
    (`test_groq_adapter.py`). `docs/QUALITY_GATES.md`: the live-test rule named BharatCode.
- Known issues / limitations:
  - The mock ends a broken Chat stream with the documented `x_groq.error` chunk; Groq sent an SSE
    `error` event. The mock also omits `code` and `x-request-id`, which Groq sends undocumented.
  - Groq answered 400 to file and audio input on /responses; no rule reports it yet.
  - Every live fact was seen on one free-tier account, once unless stated.
- Exact next step for the next phase: G6 (new chat) — remove the BharatCode family (rules, checks,
  adapter, mock routes, fixtures, docs), fold the shared HTTP code into `providers/groq.py`,
  rewrite README and CLI help for Groq, and decide ADR-035 item 4 (report schema).
