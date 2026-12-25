from pathlib import Path

import pytest

from flightcheck.core.config import (
    GROQ_BASE_URL,
    REMOVED_PROVIDER_MESSAGE,
    FlightCheckConfig,
    RetryPolicy,
    load_config,
)
from flightcheck.core.errors import ConfigError, ErrorKind
from flightcheck.core.redact import clear_registered_secrets, redact

NO_ENV: dict[str, str] = {}


@pytest.fixture(autouse=True)
def _clean_registry():
    clear_registered_secrets()
    yield
    clear_registered_secrets()


def write_config(root: Path, text: str) -> None:
    (root / "flightcheck.toml").write_text(text, encoding="utf-8")


def test_missing_file_gives_documented_defaults(tmp_path: Path) -> None:
    config = load_config(tmp_path, environ=NO_ENV)
    assert list(config.providers) == ["groq"]  # its values: test_groq_config.py
    assert config.provider is None  # detected per project
    assert (config.explain.llm, config.explain.provider) == (None, "groq")
    assert config.test is None
    assert config.explain.max_output_tokens == 4000
    assert config.scan.max_files == 5000


def test_precedence_default_file_env_override(tmp_path: Path) -> None:
    write_config(
        tmp_path,
        '[explain]\nmodel = "file-model"\nllm = "fake"\ncontext = "snippets"\n',
    )
    env = {"FLIGHTCHECK_MODEL": "env-model", "FLIGHTCHECK_LLM": "none"}
    config = load_config(tmp_path, {"explain": {"model": "cli-model"}}, environ=env)
    assert config.explain.model == "cli-model"  # override beats env and file
    assert config.explain.llm == "none"  # env beats file
    assert config.explain.context == "snippets"  # file beats default
    assert config.explain.max_groups == 5  # default


def test_none_overrides_are_ignored(tmp_path: Path) -> None:
    write_config(tmp_path, '[explain]\nmodel = "file-model"\n')
    config = load_config(tmp_path, {"explain": {"model": None}}, environ=NO_ENV)
    assert config.explain.model == "file-model"


def test_project_provider_and_partial_provider_override(tmp_path: Path) -> None:
    write_config(
        tmp_path,
        '[project]\nprovider = "groq"\n\n[providers.groq.timeout]\nread_s = 120\n',
    )
    config = load_config(tmp_path, environ=NO_ENV)
    assert config.provider == "groq"
    assert config.providers["groq"].timeout.read_s == 120
    assert config.providers["groq"].timeout.connect_s == 10
    assert config.providers["groq"].base_url == GROQ_BASE_URL


@pytest.mark.parametrize(
    "toml_text",
    [
        'api_key = "gsk_abcdef123456"\n',
        '[providers.groq]\napi_key = "gsk_abcdef123456"\n',
        '[explain]\ntoken = "abcdefgh"\n',
        '[test]\ncommand = ["python", "app.py"]\nsecret = "x"\n',
    ],
)
def test_rejects_secret_looking_keys_with_values(tmp_path: Path, toml_text: str) -> None:
    write_config(tmp_path, toml_text)
    with pytest.raises(ConfigError) as info:
        load_config(tmp_path, environ=NO_ENV)
    assert info.value.exit_code == 2
    assert "must not contain secrets" in info.value.message
    assert "gsk_abcdef123456" not in info.value.message
    assert info.value.hint and "GROQ_API_KEY" in info.value.hint


def test_env_name_keys_and_token_limits_are_not_secrets(tmp_path: Path) -> None:
    write_config(
        tmp_path,
        '[providers.groq]\napi_key_env = "MY_LLM_KEY"\n\n'
        "[explain]\nmax_output_tokens = 8000\n\n"
        '[test]\ncommand = ["python", "app.py"]\napi_key_env = ["MY_LLM_KEY"]\n',
    )
    config = load_config(tmp_path, environ=NO_ENV)
    assert config.providers["groq"].api_key_env == "MY_LLM_KEY"
    assert config.explain.max_output_tokens == 8000
    assert config.test is not None and config.test.api_key_env == ["MY_LLM_KEY"]


def test_api_key_comes_from_env_as_secretstr(tmp_path: Path) -> None:
    key = "gsk_realkey987654"
    config = load_config(tmp_path, environ={"GROQ_API_KEY": key})
    secret = config.api_key_for("groq")
    assert secret is not None and secret.get_secret_value() == key
    assert key not in repr(config)
    assert key not in config.model_dump_json()
    assert "api_key" not in config.model_dump()["providers"]["groq"]
    # The real key is registered for redaction even where no pattern would match it.
    assert redact(f"value={key[4:]}{key}", environ=NO_ENV).count("[REDACTED]") >= 1


def test_api_key_env_name_is_respected(tmp_path: Path) -> None:
    write_config(tmp_path, '[providers.groq]\napi_key_env = "MY_LLM_KEY"\n')
    config = load_config(
        tmp_path, environ={"MY_LLM_KEY": "abc12345678", "GROQ_API_KEY": "other123456"}
    )
    secret = config.api_key_for("groq")
    assert secret is not None and secret.get_secret_value() == "abc12345678"


def test_empty_api_key_env_value_means_no_key(tmp_path: Path) -> None:
    config = load_config(tmp_path, environ={"GROQ_API_KEY": ""})
    assert config.api_key_for("groq") is None


def test_test_command_must_be_a_list(tmp_path: Path) -> None:
    write_config(tmp_path, '[test]\ncommand = "python app.py"\n')
    with pytest.raises(ConfigError, match="must be a list of strings"):
        load_config(tmp_path, environ=NO_ENV)


def test_test_command_items_must_be_non_empty_strings(tmp_path: Path) -> None:
    write_config(tmp_path, '[test]\ncommand = ["python", ""]\n')
    with pytest.raises(ConfigError, match="test.command"):
        load_config(tmp_path, environ=NO_ENV)


def test_test_section_defaults(tmp_path: Path) -> None:
    write_config(tmp_path, '[test]\ncommand = ["python", "app.py"]\n')
    config = load_config(tmp_path, environ=NO_ENV)
    assert config.test is not None
    assert config.test.timeout_s == 60
    assert config.test.max_requests == 25
    assert config.test.scenarios == ["S01", "S02", "S03", "S04", "S05", "S06"]
    assert config.test.base_url_env == ["OPENAI_BASE_URL"]


def test_test_expectations_are_validated(tmp_path: Path) -> None:
    write_config(
        tmp_path,
        '[test]\ncommand = ["python", "app.py"]\n\n[test.expect]\non_truncation = "explode"\n',
    )
    with pytest.raises(ConfigError, match="on_truncation"):
        load_config(tmp_path, environ=NO_ENV)


def test_invalid_toml_reports_line(tmp_path: Path) -> None:
    write_config(tmp_path, '[explain]\nmodel = "unterminated\n')
    with pytest.raises(ConfigError) as info:
        load_config(tmp_path, environ=NO_ENV)
    assert "Invalid TOML" in info.value.message
    assert "line 2" in info.value.message


def test_unknown_keys_are_rejected(tmp_path: Path) -> None:
    write_config(tmp_path, "[scan]\nmax_filez = 3\n")
    with pytest.raises(ConfigError, match="scan.max_filez"):
        load_config(tmp_path, environ=NO_ENV)


def test_unknown_project_key_is_rejected(tmp_path: Path) -> None:
    write_config(tmp_path, '[project]\nname = "x"\n')
    with pytest.raises(ConfigError, match=r"\[project\]"):
        load_config(tmp_path, environ=NO_ENV)


def test_max_output_tokens_is_capped(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="max_output_tokens"):
        load_config(tmp_path, {"explain": {"max_output_tokens": 32_001}}, environ=NO_ENV)


def test_override_secrets_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="must not contain secrets"):
        load_config(tmp_path, {"providers": {"groq": {"api_key": "x"}}}, environ=NO_ENV)


def test_explain_provider_must_exist(tmp_path: Path) -> None:
    write_config(tmp_path, '[explain]\nprovider = "nope"\n')
    with pytest.raises(ConfigError, match="not defined"):
        load_config(tmp_path, environ=NO_ENV)


def test_root_may_be_a_file(tmp_path: Path) -> None:
    write_config(tmp_path, '[explain]\nmodel = "m"\n')
    app = tmp_path / "app.py"
    app.write_text("", encoding="utf-8")
    assert load_config(app, environ=NO_ENV).explain.model == "m"


def test_unrelated_flightcheck_env_vars_are_ignored(tmp_path: Path) -> None:
    config = load_config(tmp_path, environ={"FLIGHTCHECK_NO_NETWORK": "1"})
    assert isinstance(config, FlightCheckConfig)


def test_retry_policy_defaults_and_delay() -> None:
    policy = RetryPolicy()
    assert policy.retry_on == {ErrorKind.BUSY, ErrorKind.RATE_LIMITED, ErrorKind.CONNECTION}
    assert [policy.delay_for(n) for n in (1, 2, 3, 4, 5, 6)] == [2, 4, 8, 16, 20, 20]
    assert policy.delay_for(1, jitter=1.2) == pytest.approx(2.4)


def test_retry_policy_rejects_max_below_base() -> None:
    with pytest.raises(ValueError, match="max_delay_s"):
        RetryPolicy(base_delay_s=5, max_delay_s=1)


# --- a removed provider (ADR-040) -------------------------------------------------------------


@pytest.mark.parametrize(
    ("toml_text", "environ", "where"),
    [
        ('[project]\nprovider = "bharatcode"\n', NO_ENV, "provider"),
        ("", {"FLIGHTCHECK_PROVIDER": "bharatcode"}, "provider"),
        ("[providers.bharatcode.timeout]\nread_s = 120\n", NO_ENV, "[providers.bharatcode]"),
        (
            '[providers.mine]\nkind = "bharatcode"\nbase_url = "https://x.example/v1"\n',
            NO_ENV,
            "[providers.mine]",
        ),
        ('[explain]\nllm = "bharatcode"\n', NO_ENV, "explain.llm"),
        ("", {"FLIGHTCHECK_LLM": "bharatcode"}, "explain.llm"),
        ('[explain]\nprovider = "bharatcode"\n', NO_ENV, "explain.provider"),
    ],
)
def test_naming_the_removed_provider_says_what_to_use_instead(
    tmp_path: Path, toml_text: str, environ: dict[str, str], where: str
) -> None:
    write_config(tmp_path, toml_text)
    with pytest.raises(ConfigError) as info:
        load_config(tmp_path, environ=environ)
    assert info.value.exit_code == 2
    assert REMOVED_PROVIDER_MESSAGE in info.value.message and f": {where}." in info.value.message
    assert info.value.hint and "groq" in info.value.hint


def test_every_place_that_names_the_removed_provider_is_listed(tmp_path: Path) -> None:
    write_config(tmp_path, '[project]\nprovider = "bharatcode"\n[explain]\nllm = "bharatcode"\n')
    with pytest.raises(ConfigError, match=r"provider, explain\.llm\."):
        load_config(tmp_path, environ=NO_ENV)
