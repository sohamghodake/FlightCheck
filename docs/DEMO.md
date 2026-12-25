# A 60-second demo

Everything here runs offline: no API key, no network, nothing sent anywhere.

## Before you start

```bash
git clone https://github.com/sohamghodake/FlightCheck
cd FlightCheck
python -m venv .venv && source .venv/bin/activate
pip install . openai
clear
```

`openai` is only there because the example app uses it. Use a terminal of at least 100 columns and 54 rows.

## The script

| Time | Type | Say |
| ---- | ---- | --- |
| 0:00 | `sed -n 47,70p examples/broken_app/main.py` | "A small Groq app that looks up an order. It looks fine, but it has four mistakes." |
| 0:10 | `flightcheck scan examples/broken_app` | "Scan reads the code without running it. It finds three: a model Groq has switched off, a cut-off answer nobody checks for, and a tool result that isn't a string." |
| 0:25 | `flightcheck test examples/broken_app --allow-exec --no-scan --scenario S04` | "The fourth only shows when the app runs. Test starts it against a local fake Groq and reads the traffic: the tool result answers the wrong call ID." |
| 0:40 | `flightcheck explain examples/broken_app/.flightcheck/flightcheck-report.json --llm groq --dry-run \| head -3` | "Groq can explain the findings, but only if I ask. A dry run prints the exact request, here its first lines, and sends nothing." |
| 0:50 | `flightcheck scan examples/fixed_app` | "And the fixed version is clean." |

## Record it

```bash
asciinema rec --window-size 100x54 demo.cast
```

Run the commands above, then press Ctrl-D. Watch it with `asciinema play demo.cast` before you share
it. The recording is yours to publish or not; nothing in this repository needs it.

## Regenerate the files in docs/assets

```bash
pip install -e ".[dev]"
python scripts/make_demo.py --allow-exec
```

This rewrites [the terminal image](assets/demo.svg) and [the sample HTML report](assets/sample-report.html)
from the example apps. `tests/cli/test_examples.py` fails when the image no longer matches what
FlightCheck prints.
