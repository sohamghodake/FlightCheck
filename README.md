# FlightCheck

[![CI](https://github.com/sohamghodake/FlightCheck/actions/workflows/ci.yml/badge.svg)](https://github.com/sohamghodake/FlightCheck/actions/workflows/ci.yml)

An app that calls an AI API can look fine in a quick try and still break later: the model gets
switched off, an answer is cut in half and treated as complete, a tool result goes to the wrong call.

FlightCheck is a command-line tool that finds such mistakes in Python apps that use
[Groq](https://console.groq.com/docs), by reading the code and by running the app against a local fake
Groq. It works offline and needs no API key.

![flightcheck scan finds three mistakes in the broken example app and none in the fixed one](docs/assets/demo.svg)

This is real output for [examples/broken_app](examples/broken_app/main.py) and
[examples/fixed_app](examples/fixed_app/main.py). There is also a
[sample HTML report](docs/assets/sample-report.html) (download it and open it in a browser) and a
[60-second demo script](docs/DEMO.md).

## Quick start

You need Python 3.11 or newer. A virtual environment is a good idea.

```bash
git clone https://github.com/sohamghodake/FlightCheck && cd FlightCheck
pip install .
flightcheck scan examples/broken_app
```

To use it on your own app, install it straight from GitHub (it is not on PyPI) and point it at your
code:

```bash
pip install "git+https://github.com/sohamghodake/FlightCheck"
flightcheck scan path/to/your/app
```

## One mistake, before and after

When a model asks for a tool, the app must send the result back with the ID of that call. The example
app sends the tool's name instead:

```python
"tool_call_id": call.function.name,
```

Nothing in the code looks wrong, so `scan` cannot see it. `test` runs the app and reads what it really
sends (the example app needs the `openai` package):

```bash
pip install openai
flightcheck test examples/broken_app --allow-exec --no-scan --scenario S04
```

Part of the output:

```text
 FAILED       HIGH     FC-RT-012 [S04] The tool result's call_id ("get_order") does not match the
issued call_id (call_fc_S04_1); Groq requires a tool message's tool_call_id to match the call's id
(contract T5).
      expected: call_fc_S04_1 · observed: "get_order"
      traffic #1: POST /openai/v1/chat/completions → 200 issued call_ids=call_fc_S04_1
      traffic #2: POST /openai/v1/chat/completions → 200 tool result call_id="get_order"
```

The fix:

```python
"tool_call_id": call.id,
```

## How it works

```mermaid
flowchart LR
  code[Your app's code] --> scan["<b>scan</b><br/>reads the code,<br/>never runs it"]
  code --> test["<b>test</b><br/>runs the app against<br/>a local fake Groq"]
  scan --> json[(JSON report)]
  test --> json
  json --> explain["<b>explain</b><br/>optional: explains findings,<br/>with Groq if you agree"]
  json --> report["<b>report</b><br/>HTML or terminal"]
```

| Command | What it does | Runs your code | Uses the network |
| ------- | ------------ | -------------- | ---------------- |
| `flightcheck scan PATH` | Checks the source against Groq's documented rules | no | no |
| `flightcheck test PATH --allow-exec` | Runs the app through failure scenarios: a busy server, a rate limit, a cut-off answer, a broken stream, a tool call | yes, only with `--allow-exec` | only your own machine |
| `flightcheck explain REPORT` | Explains a report's findings, from built-in texts or with Groq | no | only with `--llm groq` and your consent |
| `flightcheck report REPORT` | Turns a saved report into HTML | no | no |

They are separate because they ask for different amounts of trust. Reading code is always safe, running
it is not, and sending parts of it to an outside service is a third decision. You choose each one.

For `test`, a small `flightcheck.toml` says how to start your app:
[example](examples/broken_app/flightcheck.toml). To run FlightCheck in CI, see [docs/CI.md](docs/CI.md).

## Design choices

- **A scan never runs your code.** It only parses it. A test plants code that would leave a trace if it
  ever ran, and another test keeps the scanner from importing anything that could run it.
- **Three kinds of evidence stay apart**: seen in the source, seen against the local mock, seen live.
  A passed mock check is never presented as "works on Groq".
- **AI never changes a result.** Findings come from fixed rules. An AI explanation is labelled, checked
  against a schema, kept in its own section, and cannot add, remove or re-rate a finding.
- **Nothing is sent without consent.** `explain` is offline by default, even when `GROQ_API_KEY` is set.
  With `--llm groq` it shows where the data goes and asks first; `--dry-run` prints the exact request.
  Known key formats and secret-looking values are masked in every output.
- **Facts carry a date.** Every Groq rule points to a row in [the contract](docs/GROQ_CONTRACT.md), which
  says when it was read. Behaviour seen in only one live answer says "observed once".

## Limits

- Python only. For apps that use another OpenAI-compatible API, only the general checks run.
- It reads literal values and simple constants. A model name from a config file, an environment variable
  or `self.model` gets no model check.
- It sees direct calls only: the `groq` or `openai` package, or an HTTP request whose URL is visible at
  the call. An app that uses Groq through LangChain, or through its own request helper, is not really
  checked, even if the scan says "No findings".
- It looks at one function at a time. If you handle errors in the calling function, or check for a
  cut-off answer in a helper function, FlightCheck reports it as missing. The second case is kept as a
  test case.
- The Groq contract is a snapshot of the documentation of 18 November 2026. Groq's models and limits
  change often.
- The live facts come from one run on 25 December 2026, on one free-tier account, and most were seen
  only once.
- The fake Groq follows the documentation. It is not Groq, and passing `test` does not prove that your
  app works in production.
- `test` limits what the app can reach, but it is not a sandbox. Only run code you trust.

## Tests and evaluation

- 2,041 tests run offline on Python 3.11, 3.12 and 3.13. They include one that plants fake secrets
  everywhere and checks that none reaches any output.
- [The evaluation](docs/EVALUATION.md) finds 99 of 99 expected findings and matches 348 of 348 expected
  runtime results, on 18 small apps and a set of rule examples.

That 100 % is measured on FlightCheck's own examples, written together with the rules. It shows that
nothing broke. It says nothing about accuracy on real projects.

### On real apps

On 25 December 2026, `scan` ran on five public apps built mainly on Groq: the most-starred ones in a
GitHub search, picked before any was scanned. Every finding was then checked against the source:

| App | Findings | Right | Wrong or not useful |
| --- | -------- | ----- | ------------------- |
| [g1](https://github.com/build-with-groq/g1) | 22 | 19 | 3 |
| [infinite-bookshelf](https://github.com/Bklieger/infinite-bookshelf) | 14 | 10 | 4 |
| [Discord-AI-Chatbot](https://github.com/mishl-dev/Discord-AI-Chatbot) | 8 | 6 | 2 |
| [AutoGroq](https://github.com/jgravelle/AutoGroq) | 2 | 0 | 2 |
| [groq-moa](https://github.com/skapadia3214/groq-moa) | 1 | 1 | 0 |
| **Total** | **47** | **36 (77 %)** | **11** |

- All 16 findings from the Groq rules were right, including models that Groq has switched off.
- One of the four high-severity findings was wrong: a token *limit* was taken for a secret. That is fixed
  since; the table shows the results before the fix.
- It also missed things. Four of the apps use a switched-off model, and the scan found it in two. The
  others keep it in a config file or use LangChain.

Five apps, last changed in 2024 or 2025, are a small sample. [ADR-042](docs/DECISIONS.md) has the versions and how each
finding was judged.

To run the checks yourself:

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check . && pytest -m "not live" -q
python scripts/eval_fixtures.py --check --runtime
```

## Read more

- [Architecture](docs/ARCHITECTURE.md): the parts and what each may import
- [Decisions](docs/DECISIONS.md): what was decided, why, and what was rejected
- [Rules](docs/RULES.md): every rule and runtime check, with its limits
- [Groq contract](docs/GROQ_CONTRACT.md): the documented facts behind the rules
