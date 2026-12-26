import pytest

import pydantic

from murdock.config import (
    CISettings,
    DatabaseSettings,
    GithubSettings,
    GlobalSettings,
    MailNotifierSettings,
    MatrixNotifierSettings,
    MurdockSettings,
    TaskSettings,
)


@pytest.mark.parametrize(
    "variable,message",
    [
        pytest.param("MURDOCK_SCRIPTS_DIR", "Scripts dir doesn't exist", id="scripts"),
        pytest.param("MURDOCK_WORK_DIR", "Work dir doesn't exist", id="work"),
    ],
)
def test_invalid_dir(tmpdir, monkeypatch, variable, message):
    test_dir = str(tmpdir.join("not_exist").realpath())
    monkeypatch.setenv(variable, test_dir)
    with pytest.raises(pydantic.ValidationError) as exc_info:
        _ = GlobalSettings()
    assert exc_info.value.error_count() == 1
    assert f"{message} ({test_dir})" in str(exc_info.value)


def test_env_file_shared_by_all_settings(tmpdir, monkeypatch):
    for variable in ["GITHUB_REPO", "GITHUB_API_TOKEN"]:
        monkeypatch.delenv(variable)
    env_file = tmpdir.join("env")
    env_file.write("""
MURDOCK_DB_HOST=db.example.org
MURDOCK_PORT=8000
GITHUB_REPO=owner/repo
GITHUB_API_TOKEN=token
CI_FASTTRACK_LABELS=["label 1", "label 2"]
UVICORN_LOG_LEVEL=WARNING
""")
    path = str(env_file)
    assert DatabaseSettings(_env_file=path).host == "db.example.org"
    assert GithubSettings(_env_file=path).repo == "owner/repo"
    assert CISettings(_env_file=path).fasttrack_labels == ["label 1", "label 2"]
    assert GlobalSettings(_env_file=path).uvicorn_access_log_output == "WARNING"


def test_murdock_settings_env_values_are_strings():
    env = {"STRING": "test", "INT": 42, "FLOAT": 1.5, "BOOL": True}
    assert MurdockSettings(env=env).env == {
        "STRING": "test",
        "INT": "42",
        "FLOAT": "1.5",
        "BOOL": "True",
    }


def test_custom_env_values_are_strings(monkeypatch):
    monkeypatch.setenv("MURDOCK_CUSTOM_ENV", '{"JOBS": 4}')
    assert GlobalSettings().custom_env == {"JOBS": "4"}


def test_murdock_settings_unquoted_numbers():
    settings = MurdockSettings(push={"branches": [2024.01], "tags": [42]})
    assert settings.push.branches == ["2024.01"]
    assert settings.push.tags == ["42"]


def test_murdock_settings_unknown_field():
    with pytest.raises(pydantic.ValidationError):
        MurdockSettings(unknown="test")


def test_murdock_settings_do_not_use_environment(monkeypatch):
    monkeypatch.setenv("NAME", "from environment")
    monkeypatch.setenv("FAILFAST", "1")
    assert TaskSettings().name is None
    assert MurdockSettings().failfast is False


def test_default_dirs_are_not_checked(monkeypatch):
    for variable in ["MURDOCK_SCRIPTS_DIR", "MURDOCK_WORK_DIR"]:
        monkeypatch.delenv(variable)
    config = GlobalSettings()
    assert config.scripts_dir == "/var/lib/murdock-scripts"
    assert config.work_dir == "/var/lib/murdock-data"


@pytest.mark.parametrize(
    "settings,field",
    [
        (DatabaseSettings, "password"),
        (GithubSettings, "app_client_secret"),
        (GithubSettings, "webhook_secret"),
        (GithubSettings, "api_token"),
        (MailNotifierSettings, "password"),
        (MatrixNotifierSettings, "token"),
    ],
)
def test_secrets_are_hidden(monkeypatch, settings, field):
    monkeypatch.setenv(settings.model_fields[field].alias, "my secret")
    config = settings()
    assert getattr(config, field).get_secret_value() == "my secret"
    assert "my secret" not in config.model_dump_json()
    assert "my secret" not in repr(config)


def test_secrets_are_hidden_in_errors(monkeypatch):
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "my secret")
    monkeypatch.delenv("GITHUB_API_TOKEN")
    with pytest.raises(pydantic.ValidationError) as exc_info:
        GithubSettings()
    assert "GITHUB_API_TOKEN" in str(exc_info.value)
    assert "my secret" not in str(exc_info.value)


@pytest.mark.parametrize("variable", ["MURDOCK_LOG_LEVEL", "UVICORN_LOG_LEVEL"])
def test_log_levels_are_upper_case(monkeypatch, variable):
    # The logging module doesn't know the lower case names
    monkeypatch.setenv(variable, "info")
    config = GlobalSettings()
    assert "INFO" in [config.log_level, config.uvicorn_access_log_output]
    assert "info" not in [config.log_level, config.uvicorn_access_log_output]
