import ast
from pathlib import Path

from flightcheck.core.models import Confidence
from flightcheck.scanner.detect import (
    Signal,
    combine,
    detect,
    detect_providers,
)
from flightcheck.scanner.parser import RepoIndex, build_index, parse_source

FIXTURES = Path(__file__).parent.parent / "fixtures" / "parse"


def index_of(src: str, path: str = "app.py") -> RepoIndex:
    return RepoIndex(root=Path("."), files=[parse_source(src, path)])


def only_binding(result):
    (detection,) = result.bindings.values()
    return detection


def test_groq_via_env_name_one_hop():
    src = (
        "import os, openai\n"
        "url = os.getenv('GROQ_BASE_URL') or 'http://localhost'\n"
        "c = openai.OpenAI(base_url=url)\n"
    )
    d = only_binding(detect(index_of(src)))
    assert (d.provider, d.confidence) == ("groq", Confidence.HIGH)


def test_openai_or_env_without_hints():
    src = "from openai import OpenAI\nc = OpenAI()\nc.responses.create(model='gpt-x')\n"
    result = detect(index_of(src))
    d = only_binding(result)
    assert (d.provider, d.confidence) == ("openai_or_env", Confidence.LOW)
    (call,) = result.call_sites.values()
    assert call.provider == "openai_or_env"
    assert result.repo.provider == "openai_or_env"


def test_other_base_url_is_openai_compatible_unknown():
    src = "from openai import OpenAI\nc = OpenAI(base_url='https://llm.example.net/v1')\n"
    d = only_binding(detect(index_of(src)))
    assert (d.provider, d.confidence) == ("openai_compatible_unknown", Confidence.MEDIUM)


def test_high_conflict_gives_unknown():
    signals = [
        Signal("groq", Confidence.HIGH, "a"),
        Signal("openai_compatible_unknown", Confidence.HIGH, "b"),
    ]
    assert combine(signals) == ("unknown", Confidence.LOW, True)


def test_highest_confidence_wins():
    signals = [
        Signal("openai_or_env", Confidence.LOW, "a"),
        Signal("groq", Confidence.MEDIUM, "b"),
    ]
    assert combine(signals) == ("groq", Confidence.MEDIUM, False)


def test_empty_repo_has_no_repo_detection():
    result = detect(index_of("x = 1\n"))
    assert result.repo is None
    assert result.as_list() == []


def test_fixture_directory_detection():
    detections = detect_providers(build_index(FIXTURES))
    repo = detections[-1]
    assert repo.location.path == "."
    assert (repo.provider, repo.confidence) == ("groq", Confidence.HIGH)
    by_line = {(d.location.path, d.location.line): d for d in detections}
    assert by_line[("inline_ctor.py", 5)].provider == "openai_or_env"
    assert by_line[("raw_http.py", 8)].provider == "groq"
    assert by_line[("nested.py", 10)].provider == "openai_compatible_unknown"


def test_scanner_imports_no_execution_modules():
    forbidden = {"subprocess", "importlib", "runpy", "flightcheck.providers", "flightcheck.runtime"}
    package = Path(__file__).parents[2] / "src" / "flightcheck" / "scanner"
    for path in package.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {"exec", "eval", "compile", "__import__"}, path
                continue
            else:
                continue
            for name in names:
                assert not any(name == f or name.startswith(f + ".") for f in forbidden), (
                    path,
                    name,
                )
