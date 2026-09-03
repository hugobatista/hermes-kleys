from collections.abc import Sequence
from pathlib import Path
from subprocess import CompletedProcess
from typing import Any

class ErrorKind:
    NOT_CONFIGURED: ErrorKind
    BINARY_MISSING: ErrorKind
    AUTH_FAILED: ErrorKind
    AUTH_EXPIRED: ErrorKind
    REF_INVALID: ErrorKind
    NETWORK: ErrorKind
    EMPTY_VALUE: ErrorKind
    TIMEOUT: ErrorKind
    INTERNAL: ErrorKind

class FetchResult:
    secrets: dict[str, str]
    applied: list[str]
    skipped: list[str]
    warnings: list[str]
    error: str | None
    error_kind: ErrorKind | None
    binary_path: Path | None

    def __init__(self) -> None: ...

def is_valid_env_name(name: str) -> bool: ...

class SecretSource:
    name: str
    label: str
    shape: str
    scheme: str | None
    api_version: int

    def fetch(self, cfg: dict[str, Any], home_path: Path) -> FetchResult: ...
    def is_enabled(self, cfg: dict[str, Any]) -> bool: ...
    def override_existing(self, cfg: dict[str, Any]) -> bool: ...
    def protected_env_vars(self, cfg: dict[str, Any]) -> frozenset[str]: ...
    def fetch_timeout_seconds(self, cfg: dict[str, Any]) -> float: ...
    def config_schema(self) -> dict[str, dict[str, Any]]: ...

def run_secret_cli(
    argv: Sequence[str],
    *,
    allow_env: Sequence[str] = ...,
    extra_env: dict[str, str] | None = ...,
    timeout: float = ...,
) -> CompletedProcess[str]: ...
