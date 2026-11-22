from __future__ import annotations

from pathlib import Path

import pytest
from agent.secret_sources.base import ErrorKind
from pytest_mock import MockerFixture

_OK = '{"secrets": {"API_KEY": "abc"}}'
_OK_TWO = '{"secrets": {"API_KEY": "abc", "DB_PASSWORD": "pw"}}'


def _cfg(**overrides) -> dict:
    cfg: dict = {"keys": ["myproject"]}
    cfg.update(overrides)
    return cfg


class TestFetch:
    def test_success_single_key(self, source, fake_cli, home_path) -> None:
        fake_cli([(_OK, 0)])
        result = source.fetch(_cfg(), home_path)
        assert result.error is None
        assert result.error_kind is None
        assert result.secrets == {"API_KEY": "abc"}

    def test_success_multiple_keys_merge(
        self, source, fake_cli, home_path
    ) -> None:
        fake_cli(
            [
                ('{"secrets": {"API_KEY": "abc"}}', 0),
                ('{"secrets": {"DB_PASSWORD": "pw"}}', 0),
            ]
        )
        result = source.fetch(_cfg(keys=["one", "two"]), home_path)
        assert result.secrets == {"API_KEY": "abc", "DB_PASSWORD": "pw"}

    def test_later_key_wins_on_conflict(
        self, source, fake_cli, home_path
    ) -> None:
        fake_cli(
            [
                ('{"secrets": {"API_KEY": "old"}}', 0),
                ('{"secrets": {"API_KEY": "new"}}', 0),
            ]
        )
        result = source.fetch(_cfg(keys=["one", "two"]), home_path)
        assert result.secrets == {"API_KEY": "new"}

    def test_empty_values_omitted(self, source, fake_cli, home_path) -> None:
        fake_cli([('{"secrets": {"API_KEY": "abc", "EMPTY": ""}}', 0)])
        result = source.fetch(_cfg(), home_path)
        assert result.secrets == {"API_KEY": "abc"}

    def test_invalid_env_names_omitted(
        self, source, fake_cli, home_path
    ) -> None:
        fake_cli([('{"secrets": {"1BAD": "x", "OK_VAR": "y"}}', 0)])
        result = source.fetch(_cfg(), home_path)
        assert result.secrets == {"OK_VAR": "y"}

    def test_ansi_stripped(self, source, fake_cli, home_path) -> None:
        fake_cli([("\x1b[36m" + _OK + "\x1b[0m", 0)])
        result = source.fetch(_cfg(), home_path)
        assert result.secrets == {"API_KEY": "abc"}

    def test_no_keys_configured(self, source, fake_cli, home_path) -> None:
        fake_cli([])
        result = source.fetch(_cfg(keys=[]), home_path)
        assert result.error is not None
        assert result.error_kind is ErrorKind.NOT_CONFIGURED
        assert result.secrets == {}

    def test_keys_as_single_string(self, source, fake_cli, home_path) -> None:
        fake_cli([(_OK, 0)])
        result = source.fetch(_cfg(keys="myproject"), home_path)
        assert result.secrets == {"API_KEY": "abc"}

    def test_argv_and_allow_env(
        self,
        source,
        mocker: MockerFixture,
        home_path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS", raising=False)
        proc = mocker.MagicMock()
        proc.stdout = _OK
        proc.returncode = 0
        patched = mocker.patch(
            "kleys_secret_source.run_secret_cli", return_value=proc
        )
        source.fetch(_cfg(keys=["myproject"]), home_path)
        patched.assert_called_once_with(
            ["kleys", "lookup", "--json", "--key=myproject"],
            allow_env=["KLEYS_PASSWORD"],
            extra_env={},
            timeout=30.0,
        )

    def test_flag_like_key_is_passed_safely(
        self,
        source,
        mocker: MockerFixture,
        home_path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS", raising=False)
        proc = mocker.MagicMock()
        proc.stdout = _OK
        proc.returncode = 0
        patched = mocker.patch(
            "kleys_secret_source.run_secret_cli", return_value=proc
        )
        result = source.fetch(_cfg(keys=["--json"]), home_path)
        assert result.secrets == {"API_KEY": "abc"}
        assert patched.call_args.args[0] == [
            "kleys",
            "lookup",
            "--json",
            "--key=--json",
        ]

    def test_empty_keys_are_not_configured(
        self, source, fake_cli, home_path
    ) -> None:
        fake_cli([])
        for keys in ("", [], ["", "   "]):
            result = source.fetch(_cfg(keys=keys), home_path)
            assert result.error_kind is ErrorKind.NOT_CONFIGURED
            assert result.secrets == {}

    def test_forwards_dbus_session_bus_address(
        self,
        source,
        mocker: MockerFixture,
        home_path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv(
            "DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus"
        )
        proc = mocker.MagicMock()
        proc.stdout = _OK
        proc.returncode = 0
        patched = mocker.patch(
            "kleys_secret_source.run_secret_cli", return_value=proc
        )
        source.fetch(_cfg(), home_path)
        assert patched.call_args.kwargs["extra_env"] == {
            "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/1000/bus"
        }

    def test_custom_binary_and_timeout(
        self, source, mocker: MockerFixture, home_path
    ) -> None:
        proc = mocker.MagicMock()
        proc.stdout = _OK
        proc.returncode = 0
        patched = mocker.patch(
            "kleys_secret_source.run_secret_cli", return_value=proc
        )
        source.fetch(
            _cfg(
                keys=["myproject"],
                binary="/usr/local/bin/kleys",
                timeout_seconds=5,
            ),
            home_path,
        )
        args, kwargs = patched.call_args
        assert args[0][0] == "/usr/local/bin/kleys"
        assert kwargs["timeout"] == 5.0

    def test_binary_missing(
        self, source, mocker: MockerFixture, home_path
    ) -> None:
        mocker.patch(
            "kleys_secret_source.run_secret_cli",
            side_effect=RuntimeError("failed to invoke kleys: not found"),
        )
        result = source.fetch(_cfg(), home_path)
        assert result.error is not None
        assert result.error_kind is ErrorKind.BINARY_MISSING
        assert result.binary_path == Path("kleys")

    def test_timeout(self, source, mocker: MockerFixture, home_path) -> None:
        mocker.patch(
            "kleys_secret_source.run_secret_cli",
            side_effect=RuntimeError("kleys timed out after 30s"),
        )
        result = source.fetch(_cfg(), home_path)
        assert result.error_kind is ErrorKind.TIMEOUT

    def test_no_secrets_error_kind(self, source, fake_cli, home_path) -> None:
        fake_cli(
            [
                (
                    '{"error": {"kind": "NO_SECRETS",'
                    ' "message": "No secrets found"}}',
                    1,
                )
            ]
        )
        result = source.fetch(_cfg(), home_path)
        assert result.error_kind is ErrorKind.NOT_CONFIGURED
        assert "No secrets found" in result.error

    def test_no_password_error_kind(self, source, fake_cli, home_path) -> None:
        fake_cli(
            [
                (
                    '{"error": {"kind": "NO_PASSWORD",'
                    ' "message": "password needed"}}',
                    1,
                )
            ]
        )
        result = source.fetch(_cfg(), home_path)
        assert result.error_kind is ErrorKind.NOT_CONFIGURED

    def test_decrypt_failed_error_kind(
        self, source, fake_cli, home_path
    ) -> None:
        fake_cli(
            [
                (
                    '{"error": {"kind": "DECRYPT_FAILED",'
                    ' "message": "bad password"}}',
                    1,
                )
            ]
        )
        result = source.fetch(_cfg(), home_path)
        assert result.error_kind is ErrorKind.AUTH_FAILED

    def test_backend_unavailable_error_kind(
        self, source, fake_cli, home_path
    ) -> None:
        fake_cli(
            [
                (
                    '{"error": {"kind": "BACKEND_UNAVAILABLE",'
                    ' "message": "No keyring backend"}}',
                    1,
                )
            ]
        )
        result = source.fetch(_cfg(), home_path)
        assert result.error_kind is ErrorKind.INTERNAL
        assert "No keyring backend" in result.error

    def test_unknown_error_kind_falls_back_to_internal(
        self, source, fake_cli, home_path
    ) -> None:
        fake_cli(
            [
                (
                    '{"error": {"kind": "WHATEVER", "message": "boom"}}',
                    1,
                )
            ]
        )
        result = source.fetch(_cfg(), home_path)
        assert result.error_kind is ErrorKind.INTERNAL

    def test_malformed_error_stdout(self, source, fake_cli, home_path) -> None:
        fake_cli([("not json at all", 1)])
        result = source.fetch(_cfg(), home_path)
        assert result.error_kind is ErrorKind.INTERNAL
        assert "exited 1" in result.error

    def test_malformed_success_stdout(
        self, source, fake_cli, home_path
    ) -> None:
        fake_cli([("not json at all", 0)])
        result = source.fetch(_cfg(), home_path)
        assert result.error_kind is ErrorKind.INTERNAL

    def test_success_stdout_without_secrets_object(
        self, source, fake_cli, home_path
    ) -> None:
        fake_cli([('{"something": "else"}', 0)])
        result = source.fetch(_cfg(), home_path)
        assert result.error_kind is ErrorKind.INTERNAL

    def test_malformed_cfg_never_raises(self, source, home_path) -> None:
        for bad in (None, "x", 42, [], {"keys": 42}, {"keys": [1, 2]}):
            result = source.fetch(
                bad if isinstance(bad, dict) else {"x": bad}, home_path
            )
            assert isinstance(result.error, str)
            assert result.error_kind is not None


class TestHooks:
    def test_protected_env_vars(self, source) -> None:
        assert source.protected_env_vars({}) == frozenset({"KLEYS_PASSWORD"})

    def test_override_existing_default_true(self, source) -> None:
        assert source.override_existing({}) is True

    def test_override_existing_explicit_false(self, source) -> None:
        assert source.override_existing({"override_existing": False}) is False

    def test_override_existing_non_bool_defaults_true(self, source) -> None:
        assert source.override_existing({"override_existing": "no"}) is True

    def test_fetch_timeout_default(self, source) -> None:
        assert source.fetch_timeout_seconds({}) == 30.0

    def test_fetch_timeout_custom(self, source) -> None:
        assert source.fetch_timeout_seconds({"timeout_seconds": 5}) == 5.0

    def test_fetch_timeout_invalid_falls_back(self, source) -> None:
        assert source.fetch_timeout_seconds({"timeout_seconds": -3}) == 30.0
        assert source.fetch_timeout_seconds({"timeout_seconds": "x"}) == 30.0

    def test_config_schema_exposes_keys(self, source) -> None:
        schema = source.config_schema()
        assert "keys" in schema
        assert "override_existing" in schema
        assert schema["enabled"]["default"] is False

    def test_is_enabled_default_off(self, source) -> None:
        assert source.is_enabled({}) is False
        assert source.is_enabled({"enabled": False}) is False

    def test_is_enabled_true(self, source) -> None:
        assert source.is_enabled({"enabled": True}) is True
