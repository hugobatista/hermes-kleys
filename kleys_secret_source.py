"""Hermes Agent secret source backed by the kleys keyring vault.

The source shells out to ``kleys lookup --json`` and applies the whole
.env blob of each configured key to the Hermes environment (bulk shape).

Contract rules from the Secret Source Plugins guide:
- ``fetch()`` never raises and never prompts.
- ``fetch()`` only returns what it would contribute; the orchestrator
  writes ``os.environ``.
- The child process gets a minimal allowlisted environment via
  ``run_secret_cli()`` — ``KLEYS_PASSWORD`` via ``allow_env`` plus the
  session D-Bus address on Linux so the keyring backend can connect.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from agent.secret_sources.base import (
    ErrorKind,
    FetchResult,
    SecretSource,
    is_valid_env_name,
    run_secret_cli,
)

_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")

_BINARY = "kleys"
_DEFAULT_TIMEOUT_SECONDS = 30.0
_EXTRA_ENV_KEYS = ("DBUS_SESSION_BUS_ADDRESS",)

_ERROR_KIND_MAP: dict[str, ErrorKind] = {
    "NO_SECRETS": ErrorKind.NOT_CONFIGURED,
    "NO_PASSWORD": ErrorKind.NOT_CONFIGURED,
    "DECRYPT_FAILED": ErrorKind.AUTH_FAILED,
    "BACKEND_UNAVAILABLE": ErrorKind.INTERNAL,
}


def _configured_keys(cfg: dict[str, Any]) -> list[str]:
    keys = cfg.get("keys")
    if isinstance(keys, str):
        keys = [keys]
    if not isinstance(keys, list):
        return []
    return [key for key in keys if isinstance(key, str) and key.strip()]


def _extra_env() -> dict[str, str]:
    """Forward non-secret context needed by the kleys keyring backend.

    On Linux, SecretStorage/jeepney requires ``DBUS_SESSION_BUS_ADDRESS``
    to reach the session bus. Hermes' base allowlist does not include it,
    so forward it explicitly when present.
    """
    return {
        key: value for key in _EXTRA_ENV_KEYS if (value := os.environ.get(key))
    }


def _positive_float(value: object, default: float) -> float:
    try:
        parsed = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


def _strip_ansi(text: str) -> str:
    return _ANSI_ESCAPE.sub("", text)


def _parse_secrets(stdout: str) -> dict[str, str]:
    """Parse the ``kleys lookup --json`` success envelope.

    Only valid, non-empty env var names are kept — empty values are
    never applied over a good credential.
    """
    try:
        payload = json.loads(_strip_ansi(stdout or ""))
    except json.JSONDecodeError:
        raise ValueError("kleys lookup --json returned malformed JSON")

    raw = payload.get("secrets") if isinstance(payload, dict) else None
    if not isinstance(raw, dict):
        raise ValueError("kleys lookup --json returned no secrets object")

    secrets: dict[str, str] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or not is_valid_env_name(key):
            continue
        if isinstance(value, str) and value != "":
            secrets[key] = value
    return secrets


def _apply_error_envelope(
    stdout: str, returncode: int, result: FetchResult
) -> None:
    """Map a kleys ``{"error": {...}}`` envelope to a FetchResult."""
    message = f"kleys lookup exited {returncode}"
    kind = ErrorKind.INTERNAL
    try:
        payload = json.loads(_strip_ansi(stdout or ""))
        error = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(error, dict):
            message = str(error.get("message") or message)
            kind = _ERROR_KIND_MAP.get(
                str(error.get("kind") or ""), ErrorKind.INTERNAL
            )
    except json.JSONDecodeError:
        pass
    result.error = message
    result.error_kind = kind


class KleysSecretSource(SecretSource):
    name = "kleys"
    label = "kleys"
    shape = "bulk"
    scheme = "kleys"

    def fetch(self, cfg: dict[str, Any], home_path: Path) -> FetchResult:
        del home_path
        result = FetchResult()
        keys = _configured_keys(cfg)
        if not keys:
            result.error = (
                "secrets.kleys.enabled is true but no keys are configured."
            )
            result.error_kind = ErrorKind.NOT_CONFIGURED
            return result

        binary = str(cfg.get("binary") or _BINARY)
        timeout = _positive_float(
            cfg.get("timeout_seconds"), _DEFAULT_TIMEOUT_SECONDS
        )
        result.binary_path = Path(binary)
        secrets: dict[str, str] = {}

        for key in keys:
            try:
                proc = run_secret_cli(
                    [binary, "lookup", "--json", f"--key={key}"],
                    allow_env=["KLEYS_PASSWORD"],
                    extra_env=_extra_env(),
                    timeout=timeout,
                )
            except RuntimeError as exc:
                result.error = str(exc)
                result.error_kind = (
                    ErrorKind.TIMEOUT
                    if "timed out" in str(exc).lower()
                    else ErrorKind.BINARY_MISSING
                )
                return result
            if proc.returncode != 0:
                _apply_error_envelope(proc.stdout, proc.returncode, result)
                return result
            try:
                secrets.update(_parse_secrets(proc.stdout))
            except ValueError as exc:
                result.error = str(exc)
                result.error_kind = ErrorKind.INTERNAL
                return result

        result.secrets = secrets
        return result

    def protected_env_vars(self, cfg: dict[str, Any]) -> frozenset[str]:
        del cfg
        return frozenset({"KLEYS_PASSWORD"})

    def override_existing(self, cfg: dict[str, Any]) -> bool:
        value = cfg.get("override_existing", True)
        return value if isinstance(value, bool) else True

    def fetch_timeout_seconds(self, cfg: dict[str, Any]) -> float:
        return _positive_float(
            cfg.get("timeout_seconds"), _DEFAULT_TIMEOUT_SECONDS
        )

    def config_schema(self) -> dict[str, dict[str, object]]:
        return {
            "enabled": {
                "description": "Enable kleys secret-source resolution.",
                "default": False,
            },
            "binary": {
                "description": "Path or executable name for the kleys CLI.",
                "default": _BINARY,
            },
            "keys": {
                "description": "kleys keyring keys to pull as bulk .env blobs.",
                "default": [],
            },
            "timeout_seconds": {
                "description": "Wall-clock budget per kleys invocation.",
                "default": _DEFAULT_TIMEOUT_SECONDS,
            },
            "override_existing": {
                "description": (
                    "Overwrite existing env vars with kleys values. "
                    "Default True, for rotation."
                ),
                "default": True,
            },
        }
