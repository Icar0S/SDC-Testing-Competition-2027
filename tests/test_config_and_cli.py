import pytest
from click.testing import CliRunner

from sdc_minimizer.cli import main
from sdc_minimizer.config import ConfigError, Settings
from sdc_minimizer.strategies import available_strategies


def test_defaults_match_the_competition_setup():
    settings = Settings()
    assert settings.port == 50051
    assert settings.oob_threshold == 0.5
    assert settings.strategy in available_strategies()


def test_settings_from_environment():
    settings = Settings.from_env(
        {
            "SDC_STRATEGY": "never_fails",
            "SDC_PORT": "6000",
            "SDC_OOB_THRESHOLD": "0.25",
            "SDC_SEED": "7",
            "SDC_LOG_LEVEL": "debug",
            "SDC_HOST": "",  # empty means "not set"
        }
    )
    assert (settings.strategy, settings.port, settings.oob_threshold) == ("never_fails", 6000, 0.25)
    assert (settings.seed, settings.log_level, settings.host) == (7, "DEBUG", "[::]")


@pytest.mark.parametrize(
    "environ",
    [
        {"SDC_PORT": "abc"},
        {"SDC_PORT": "70000"},
        {"SDC_OOB_THRESHOLD": "1.5"},
        {"SDC_LOG_LEVEL": "LOUD"},
    ],
)
def test_invalid_environment_values_are_rejected(environ):
    with pytest.raises(ConfigError):
        Settings.from_env(environ)


def test_cli_flags_override_only_when_given():
    settings = Settings(port=1234).with_overrides(port=None, strategy="random_point")
    assert (settings.port, settings.strategy) == (1234, "random_point")


def test_help_lists_the_commands():
    result = CliRunner().invoke(main, ["--help"])
    assert result.exit_code == 0
    for command in ("serve", "strategies", "selfcheck"):
        assert command in result.output


def test_strategies_command_lists_every_strategy():
    result = CliRunner().invoke(main, ["strategies"])
    assert result.exit_code == 0
    for name in available_strategies():
        assert name in result.output


def test_selfcheck_in_process_passes():
    result = CliRunner().invoke(main, ["selfcheck", "--strategy", "max_curvature"])
    assert result.exit_code == 0, result.output
    assert "All checks passed" in result.output


def test_serve_rejects_an_unknown_strategy():
    result = CliRunner().invoke(main, ["serve", "--strategy", "nope"])
    assert result.exit_code == 2
    assert "nope" in result.output


def test_bad_environment_gives_a_friendly_error(monkeypatch):
    monkeypatch.setenv("SDC_PORT", "not-a-port")
    result = CliRunner().invoke(main, ["selfcheck"])
    assert result.exit_code == 2
    assert "SDC_PORT" in result.output
