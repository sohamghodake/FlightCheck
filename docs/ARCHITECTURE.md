# FlightCheck architecture

This is the living description of how FlightCheck is structured. Together with
[DECISIONS.md](DECISIONS.md) it is the source of truth: if the two disagree, the newer ADR wins and
this file is corrected in the same commit.

**Current state (phase G6):** everything below exists unless it is marked P1. The four commands
(`scan`, `test`, `explain`, `report`) are complete. Groq is the only provider contract
(docs/GROQ_CONTRACT.md); an app that uses another OpenAI-compatible API is still scanned with the
provider-neutral rules and tested against a neutral mock (ADR-040).

- `core`: models, config, errors, logging, redaction, paths, and the facts shared by scanner, mock
  and adapter (`core.config`, `core.contract`, `core.capabilities`; ADR-023, ADR-027, ADR-028).
- `scanner`: AST only, never imports or runs the code it reads (ADR-011, ADR-024, ADR-036).
- `mock` + `runtime`: a recording server on 127.0.0.1 and a consented child process with a scrubbed
  environment and a best-effort egress guard, which is not a sandbox (ADR-017, ADR-018, ADR-029,
  ADR-030, ADR-038). `runtime/harness.py` is the only module that imports `subprocess`.
- `providers`: raw httpx2 with an injected transport and sleep (ADR-016). `openai_shape.py` holds
  what every OpenAI-shaped API shares, `groq.py` what is Groq's own (ADR-039, ADR-040).
- `diagnostics`: `explain` with the backends `none` (default), `fake` and `groq`; consent,
  sanitising, validation of the answer, deterministic fallback (ADR-019, ADR-020, ADR-031, ADR-039).
- `reporting`: JSON (schema-versioned), terminal (Rich), HTML (Jinja2 with autoescape, one file, no
  JavaScript; ADR-021, ADR-032).

Not built (P1): the `ci`, `probe`, `init`, `providers` and `mock-server` commands, Markdown output,
the generic OpenAI-compatible adapter and the tool-using diagnostic agent. There are no placeholder
modules.

## 1. Shape of the system

A **modular monolith**: one installable package, one process. Only during `test` are there extra
moving parts: one mock-server thread and one consented child process running the user's app.

```mermaid
flowchart TB
  subgraph CLI["CLI layer (Typer + Rich)"]
    scan[scan] --- test[test] --- explain[explain] --- report[report]
  end
  CLI --> ORCH["Orchestrator (use-case functions)"]
  ORCH --> SCN["Scanner: discovery → AST index → provider detection → rule engine"]
  ORCH --> RT["Runtime: harness → mock provider (FastAPI thread) → traffic validators"]
  ORCH --> DIAG["Diagnostics: consent → sanitise → prompt → provider adapter → validate"]
  ORCH --> REP["Reporting: JSON / HTML / terminal"]
  DIAG --> PROV["Providers: adapter interface, Groq, capability registry"]
  RT --> MOCK["Mock provider: contract-aware FastAPI app + fault scenarios + recorder"]
  SCN & RT & DIAG & REP & PROV & MOCK --> CORE["Core: models, config, redaction, logging, errors, safe paths"]
  RT -. "--allow-exec only" .-> APP["User's app (child process)\nBASE_URL → 127.0.0.1 mock\nAPI key → fake"]
  APP -. HTTP .-> MOCK
  PROV -. "explain --llm groq only, with consent + key" .-> GQ[("Groq API")]
```

## 2. Data flow per command

| Command                            | Flow                                                                                                                                                 | Network                      | Executes repo code    |
| ---------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------- | --------------------- |
| `scan PATH`                        | discover → parse → index → detect → rules → `Report(kind=scan)` → terminal + optional JSON/HTML                                                      | none                         | no                    |
| `test PATH --allow-exec`           | load `flightcheck.toml` → per scenario: start mock with scenario script → run app command → collect traffic → validators → `Report(kind=test)`       | localhost only               | **yes, with consent** |
| `explain REPORT.json`              | load report → select findings → consent summary → sanitise → call Groq (or `none` / `fake`: no network) → validate → attach `ai_suggestions` → new report | Groq, only with `--llm groq` and consent | no                    |
| `report REPORT.json --format html` | load → render                                                                                                                                        | none                         | no                    |
| `probe` (P1)                       | adapter → documented probes → `runtime-live` checks → sanitised golden transcripts                                                                   | Groq                         | no                    |

## 3. Import boundaries

Enforced by `tests/architecture/test_imports.py` (Phase 11, ADR-034).

```text
core          → (stdlib, pydantic only)
scanner       → core
mock          → core
runtime       → core, mock
providers     → core
diagnostics   → core, providers
reporting     → core
orchestrator  → core, scanner, runtime, diagnostics, reporting, providers, mock (ADR-034)
cli           → orchestrator, reporting, core
```

No module may import `cli` except the entry point `flightcheck/__main__.py`. Any layer may
import the root package (`flightcheck.__version__`). `scanner` must never import `providers`,
`runtime`, `mock` or `diagnostics`, nor `subprocess`, `importlib`, `runpy`, `socket`, `http` or
`urllib`: `scan` stays network-free and execution-free by construction. Third-party imports
per layer follow §5 (pydantic everywhere; ADR-034 item 4).

## 4. Components

| #   | Component                  | Module(s)                                         | Responsibility                                                                    | Public interface (MVP)                                         | P   |
| --- | -------------------------- | ------------------------------------------------- | --------------------------------------------------------------------------------- | -------------------------------------------------------------- | --- |
| 1   | CLI layer                  | `cli/app.py`, `cli/render.py`                     | Parse args, call orchestrator, render, map exceptions to exit codes. No logic.    | `main()`, Typer `app`                                          | P0  |
| 2   | Orchestrator               | `orchestrator.py`                                 | One function per use case; wires components; no I/O formatting.                   | `run_scan`, `run_test`, `run_explain` (request → `Report`)     | P0  |
| 3   | Repository discovery       | `scanner/discovery.py`                            | Safe file walk, exclusions, limits, repo metadata.                                | `discover(root, options) -> DiscoveryResult`                   | P0  |
| 4   | Provider detection         | `scanner/detect.py`                               | Classify client constructions and call sites.                                     | `detect_providers(index) -> list[ProviderDetection]`           | P0  |
| 5   | Provider adapter interface | `providers/base.py`                               | Abstract base + normalised types.                                                 | `ProviderAdapter`                                              | P0  |
| 6   | Shared OpenAI-shaped base  | `providers/openai_shape.py`                       | HTTP calls, normalisation, retries and streams common to OpenAI-shaped APIs.      | `OpenAIShapedAdapter`                                          | P0  |
| 6b  | Groq adapter               | `providers/groq.py`                               | Groq's settings, local refusals, `x_groq.id`, errors, `retry-after` (ADR-039).    | `GroqAdapter`                                                  | P0  |
| 7   | OpenAI-compatible adapter  | `providers/openai_compat.py`                      | Conservative pass-through; capabilities `unknown` unless probed or declared.      | `OpenAICompatibleAdapter`                                      | P1  |
| 8   | Capability registry        | `providers/capabilities.py`                       | Profiles: capability → support level + source.                                    | `get_profile(provider) -> CapabilityProfile`                   | P0  |
| 9   | Static rule engine         | `scanner/engine.py`, `scanner/rules/*.py`         | Rule registry, execution, ordering, filtering.                                    | `@rule(...)`, `run_rules(index, config) -> list[Finding]`      | P0  |
| 10  | Workflow validator         | `runtime/validators.py`                           | Assertions over recorded traffic.                                                 | `validate_traffic(traffic, scenario) -> list[CheckResult]`     | P0  |
| 11  | Mock provider              | `mock/app.py`, `payloads.py`, `recorder.py`, `server.py` | Fake Groq API under `/openai/v1`, neutral OpenAI-shaped routes under `/v1` (ADR-038, ADR-040); recording; thread runner. | `create_mock_app(script, recorder)`, `MockServer`              | P0  |
| 12  | Failure simulation         | `mock/faults.py`, `runtime/scenarios.py`          | Scripted per-request behaviours; scenario catalogue + expectations.               | `FaultScript`, `SCENARIOS`                                     | P0  |
| 13  | AI diagnostic service      | `diagnostics/*.py`                                | Consent, sanitisation, prompting, validation, fallback.                           | `DiagnosticService.explain(report, options)`                   | P0  |
| 14  | Report generation          | `reporting/*.py`                                  | JSON (schema-versioned), HTML, terminal.                                          | `write_json`, `render_html`, `render_terminal`                 | P0  |
| 15  | Configuration              | `core/config.py`                                  | Merge defaults ← `flightcheck.toml` ← env ← CLI flags; secrets never in `repr`.   | `load_config(root, overrides) -> FlightCheckConfig`            | P0  |
| 16  | Logging & errors           | `core/logging.py`, `core/errors.py`               | Redacting log filter; exception hierarchy with user-facing hints.                 | `get_logger`, `FlightCheckError` subclasses                    | P0  |
| 17  | CI integration             | `.github/workflows/*.yml`, `docs/CI.md`           | Gate builds on findings.                                                          | exit codes 0/1/2/3                                             | P0  |
| 18  | Live probe                 | `probe/live.py`                                   | Documented-behaviour probes (today: `scripts/groq_probe.py`).                     | `run_probes(adapter) -> list[CheckResult]`                     | P1  |
| 19  | Runtime harness            | `runtime/harness.py`                              | Consent-gated subprocess runner with scrubbed env and timeouts.                   | `run_app(command, env, timeout) -> AppRun`                     | P0  |

## 5. Packages and layers

| Package           | Layer              | Responsibility                                    | Depends on                    |
| ----------------- | ------------------ | ------------------------------------------------- | ----------------------------- |
| `cli`             | CLI                | Argument parsing, rendering, exit codes           | orchestrator, reporting, core |
| `orchestrator.py` | application        | Use-case wiring (starts the mock for `test`)      | all below                     |
| `core`            | core/configuration | Models, config, errors, logging, redaction, paths | stdlib, pydantic              |
| `scanner`         | scanner            | Discovery, AST index, detection, rules            | core                          |
| `providers`       | provider           | Adapters, capabilities, HTTP, SSE                 | core, httpx2                  |
| `mock`            | testing            | Contract mock, faults, recording                  | core, fastapi, uvicorn        |
| `runtime`         | testing            | Harness, scenarios, validators                    | core, mock                    |
| `diagnostics`     | provider/AI        | Explain pipeline                                  | core, providers               |
| `probe`           | provider           | Live probes                                       | core, providers               |
| `reporting`       | reporting          | JSON/HTML/terminal                                | core, jinja2, rich            |

## 6. Repository layout (condensed)

```text
README.md  CLAUDE.md  pyproject.toml  .gitignore
.github/workflows/ci.yml               ruff + pytest + eval (static, runtime) + dogfood scan on 3.11/3.12/3.13
.github/workflows/flightcheck-example.yml  manual-only example for users (docs/CI.md)
docs/                                  ARCHITECTURE, DECISIONS, IMPLEMENTATION_STATUS, QUALITY_GATES,
                                       GROQ_CONTRACT, GROQ_LIVE_RESULTS, RULES, CI, EVALUATION, report.schema.json,
                                       DEMO, assets/, handoffs/PHASE_XX.md
scripts/                               eval_fixtures.py, groq_probe.py, make_demo.py
examples/{broken_app,fixed_app}/       the demo: one small Groq app, with and without four mistakes
src/flightcheck/
  __init__.py  __main__.py  orchestrator.py
  cli/         app.py, render.py
  core/        models, config, errors, logging, redact, paths
  scanner/     discovery, parser, ast_utils, detect, engine, rules/{groq,robustness,security}
  providers/   base, capabilities, http (all httpx2 client creation), sse, openai_shape,
               groq, registry
  mock/        faults, payloads, recorder, app, server
  runtime/     harness, scenarios, validators
  diagnostics/ schema, sanitize, context, prompt, fake_llm, service
  reporting/   json_report, terminal, html_report, templates/report.html.j2
tests/         unit, scanner, providers, mock, runtime, diagnostics, cli, security, live,
               architecture, fixtures/ (rule fixtures, fixture apps, expected results, golden)
```

## 7. CLI surface

Commands: `scan PATH`, `test PATH --allow-exec`, `explain REPORT.json`, `report REPORT.json`.
Not built (P1): `ci`, `probe`, `init`, `providers`, `mock-server`. `flightcheck --version` shows the
version; every command has `--help`.

Exit codes: `0` completed with nothing at or above `--fail-on`; `1` completed with at least one
finding or failed check at or above `--fail-on`; `2` usage, configuration or consent error; `3`
internal or infrastructure error.

## 8. Mock payload fields the OpenAI SDK requires

Fields the official OpenAI Python SDK (3.46) marks as required, read from its pydantic models;
the mock sends all of them (`mock/payloads.py`), on Groq routes together with Groq's own documented
fields (ADR-015, ADR-027, ADR-038). When an SDK upgrade rejects a payload,
read the failing type's `model_fields` and update this list with the payload.

| Payload                                | Required fields                                                                                                                                         |
| -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Response`                             | `id`, `object`, `created_at`, `model`, `output`, `parallel_tool_calls`, `tool_choice`, `tools`                                                          |
| `ResponseUsage`                        | `input_tokens`, `input_tokens_details.{cached_tokens,cache_write_tokens}`, `output_tokens`, `output_tokens_details.reasoning_tokens`, `total_tokens` |
| output `message` / `output_text`       | `id`, `type`, `role`, `status`, `content`; `type`, `text`, `annotations`                                                                                |
| output `function_call`                 | `type`, `call_id`, `name`, `arguments`                                                                                                                  |
| `response.error` (failed)              | `code` (an SDK enum: the mock sends `server_error`), `message`                                                                                          |
| every Responses stream event           | `type`, `sequence_number`                                                                                                                               |
| `response.created` … `.failed`         | `response`                                                                                                                                              |
| `response.output_item.added` / `.done` | `output_index`, `item`                                                                                                                                  |
| `response.content_part.added` / `.done` | `item_id`, `output_index`, `content_index`, `part`                                                                                                      |
| `response.output_text.delta` / `.done` | `item_id`, `output_index`, `content_index`, `logprobs`, plus `delta` / `text`                                                                           |
| `response.function_call_arguments.*`   | `item_id`, `output_index`, plus `delta` / `arguments`                                                                                                   |
| `ChatCompletion`                       | `id`, `object`, `created`, `model`, `choices[].{index,message.role,finish_reason}`; usage `prompt_tokens`, `completion_tokens`, `total_tokens`           |
| `ChatCompletionChunk`                  | `id`, `object`, `created`, `model`, `choices[].{index,delta}`; `delta.tool_calls[].index`                                                               |
| `Model` (`GET /models`)                | `id`, `object`, `created`, `owned_by`                                                                                                                   |

The SDK's `responses.stream()` helper also needs `response.output_item.added` and
`response.content_part.added` before the first delta, so the mock sends them.

**Groq routes** (`/openai/v1/...`, phase G4, ADR-038) use the same builders plus Groq's
documented fields (docs/GROQ_CONTRACT.md; the SDK accepts them as extra fields):

| Payload (Groq route)                 | Added or changed                                                                                                   | Contract |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------------------ | -------- |
| `ChatCompletion`                     | `x_groq.id` (`req_fc_mock_<seq>`), `usage.{queue_time,prompt_time,completion_time,total_time}`, `system_fingerprint`, `service_tier: "on_demand"` | C13, C14 |
| `ChatCompletionChunk` (first, final) | `x_groq.id`; the final chunk also `x_groq.usage`, and top-level `usage` with `stream_options.include_usage`        | ST2      |
| Chat stream failure                  | after `n` content chunks, a chunk with `choices: []` and `x_groq.error`, then the body ends without `[DONE]`      | ST3 (live: an SSE `error` event instead) |
| error body                           | `{"error": {"message", "type"}}`, no `code`; tool validation adds `failed_generation` (a string) | E1, T6 (live: some errors carry `code`) |
| response headers                     | no `x-request-id`; `HTTP_ERROR` may add `retry-after` (429 only) and `x-ratelimit-*`                                 | E5, E6, E10 (live: `x-request-id` sent) |
| `Response` and its stream events     | unchanged OpenAI shapes                                                                                            | R15 (seen live, text stream) |
| `Model` (`GET /openai/v1/models`)    | the dated catalogue's IDs, `owned_by: "groq"`                                                                      | §1.8, A6 (live: extra fields) |

