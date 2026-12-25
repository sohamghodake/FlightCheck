"""Regenerate the demo files in docs/assets/ from examples/.

    python scripts/make_demo.py                 # docs/assets/demo.svg (scan only)
    python scripts/make_demo.py --allow-exec    # also docs/assets/sample-report.html

The SVG is the real output of ``flightcheck scan`` on both example apps, recorded with Rich. The
HTML report comes from ``flightcheck test``, which runs the example app against the local mock, so
it needs ``--allow-exec`` like the command itself (and the ``openai`` package from the ``dev``
extra). No API key and no network are needed for either.
"""

from __future__ import annotations

import argparse
import io
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.terminal_theme import MONOKAI
from rich.text import Text

from flightcheck.cli import app as cli

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "docs" / "assets"
EXAMPLES = ("examples/broken_app", "examples/fixed_app")
WIDTH = 100


class WrappingConsole(Console):
    """Wraps the lines that FlightCheck leaves to the terminal (``soft_wrap``), which an image
    would otherwise cut off."""

    def print(self, *objects: Any, soft_wrap: bool | None = None, **kwargs: Any) -> None:
        super().print(*objects, **kwargs)


def flightcheck(console: Console, *args: str) -> int:
    """Run the real CLI in this process, printing to ``console``; returns the exit code."""
    original = cli.make_console
    cli.make_console = lambda **_kwargs: console
    try:
        return cli.app(list(args), standalone_mode=False) or 0
    finally:
        cli.make_console = original


def make_svg() -> str:
    console = WrappingConsole(
        record=True,
        width=WIDTH,
        height=50,  # without it Rich ignores the width when TERM is "dumb"
        file=io.StringIO(),
        force_terminal=True,
        color_system="truecolor",
        highlight=False,
        emoji=False,
        legacy_windows=False,
    )
    for example in EXAMPLES:
        console.print(Text(f"$ flightcheck scan {example}", style="bold green"))
        flightcheck(console, "scan", example)
        console.print()
    svg = console.export_svg(title="flightcheck scan", theme=MONOKAI, unique_id="flightcheck")
    # Rich links web fonts; without them the file needs no network (monospace is the fallback).
    svg = re.sub(r"@font-face\s*\{.*?\}\s*", "", svg, flags=re.DOTALL)
    return re.sub(r"[ \t]+$", "", svg, flags=re.MULTILINE)


def make_html() -> str:
    quiet = Console(file=io.StringIO(), width=WIDTH)
    with tempfile.TemporaryDirectory() as tmp:
        flightcheck(quiet, "test", EXAMPLES[0], "--allow-exec", "--format", "html", "--output", tmp)
        return (Path(tmp) / cli.HTML_FILENAME).read_text(encoding="utf-8")


def check_public(name: str, text: str) -> None:
    """These files are published: refuse this checkout's path, the home or the
    temporary directory."""
    for private in (str(ROOT), str(Path.home()), tempfile.gettempdir()):
        if private in text:
            raise SystemExit(f"{name} contains a private path; not written.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--allow-exec",
        action="store_true",
        help="also run examples/broken_app against the local mock for the sample HTML report",
    )
    args = parser.parse_args()
    os.chdir(ROOT)
    files = {"demo.svg": make_svg()}
    if args.allow_exec:
        if shutil.which("python") is None:
            raise SystemExit("`python` is not on PATH: activate the virtual environment first.")
        files["sample-report.html"] = make_html()
    ASSETS.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        check_public(name, text)
    for name, text in files.items():
        (ASSETS / name).write_text(text, encoding="utf-8")
        print(f"Wrote docs/assets/{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
