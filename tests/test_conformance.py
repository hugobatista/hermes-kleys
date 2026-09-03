from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

from agent.secret_sources.base import (
    SecretSource,
    is_valid_env_name,
)
from agent.secret_sources.registry import apply_all, register_source
from pytest_mock import MockerFixture

_ROOT = Path(__file__).resolve().parents[1]

_OK = '{"secrets": {"API_KEY": "abc", "DB_PASSWORD": "pw"}}'


def _load_plugin_module():
    """Load __init__.py the way the Hermes plugin loader does."""
    if "hermes_plugins" not in sys.modules:
        ns_pkg = types.ModuleType("hermes_plugins")
        ns_pkg.__path__ = []
        ns_pkg.__package__ = "hermes_plugins"
        sys.modules["hermes_plugins"] = ns_pkg
    spec = importlib.util.spec_from_file_location(
        "hermes_plugins.kleys",
        _ROOT / "__init__.py",
        submodule_search_locations=[str(_ROOT)],
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["hermes_plugins.kleys"] = module
    spec.loader.exec_module(module)
    return module


class TestRegister:
    def test_register_wires_secret_source(self) -> None:
        module = _load_plugin_module()

        class FakeCtx:
            def __init__(self) -> None:
                self.registered = []

            def register_secret_source(self, source) -> None:
                self.registered.append(source)

        ctx = FakeCtx()
        module.register(ctx)
        assert len(ctx.registered) == 1
        source = ctx.registered[0]
        assert isinstance(source, SecretSource)
        assert source.name == "kleys"
        assert source.shape == "bulk"


class TestConformance:
    """Contract checks equivalent to the SecretSource conformance kit.

    The upstream kit lives in the hermes-agent source tree
    (tests/secret_sources/conformance.py) and is not shipped on PyPI;
    these tests assert the same rules against the installed API.
    """

    def test_api_version_matches_current(self, source) -> None:
        from agent.secret_sources.base import SECRET_SOURCE_API_VERSION

        assert source.api_version == SECRET_SOURCE_API_VERSION

    def test_registry_accepts_source(self, source) -> None:
        assert register_source(source) is True

    def test_shape_is_valid(self, source) -> None:
        assert source.shape in ("mapped", "bulk")

    def test_name_and_label_are_strings(self, source) -> None:
        assert isinstance(source.name, str) and source.name
        assert isinstance(source.label, str) and source.label

    def test_protected_env_var_names_are_valid(self, source) -> None:
        for name in source.protected_env_vars({}):
            assert is_valid_env_name(name)

    def test_timeouts_are_positive(self, source) -> None:
        assert source.fetch_timeout_seconds({}) > 0
        assert source.fetch_timeout_seconds({"timeout_seconds": 0.1}) > 0

    def test_disabled_by_default(self, source) -> None:
        assert source.is_enabled({}) is False
        assert source.is_enabled({"enabled": True}) is True

    def test_fetch_never_raises_on_malformed_config(
        self, source, home_path
    ) -> None:
        for cfg in (
            {"keys": 42},
            {"keys": None},
            {},
            {"keys": [None]},
            42,
            "x",
        ):
            result = source.fetch(
                cfg if isinstance(cfg, dict) else {}, home_path
            )
            assert isinstance(result.error, str)
            assert result.error_kind is not None

    def test_apply_all_round_trip(
        self, source, mocker: MockerFixture, home_path
    ) -> None:
        proc = mocker.MagicMock()
        proc.stdout = _OK
        proc.returncode = 0
        mocker.patch("kleys_secret_source.run_secret_cli", return_value=proc)

        secrets_cfg = {
            "sources": ["kleys"],
            "kleys": {"enabled": True, "keys": ["myproject"]},
        }
        report = apply_all(secrets_cfg, home_path, environ={})

        assert report.sources[0].name == "kleys"
        assert set(report.provenance) == {"API_KEY", "DB_PASSWORD"}
        assert report.conflicts == []

    def test_apply_all_respects_disable(self, source, home_path) -> None:
        secrets_cfg = {
            "kleys": {"enabled": False, "keys": ["myproject"]},
        }
        report = apply_all(secrets_cfg, home_path, environ={})
        assert report.sources == []
