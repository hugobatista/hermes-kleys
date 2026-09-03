from __future__ import annotations

from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from kleys_secret_source import KleysSecretSource


@pytest.fixture
def source() -> KleysSecretSource:
    return KleysSecretSource()


@pytest.fixture
def fake_cli(mocker: MockerFixture):
    """Mock the kleys subprocess helper and return a factory.

    The returned callable configures ``run_secret_cli`` with a list of
    ``(stdout, returncode)`` outcomes, one per invocation.
    """

    def _fake(outcomes: list[tuple[str, int]]) -> None:
        procs = []
        for stdout, returncode in outcomes:
            proc = mocker.MagicMock()
            proc.stdout = stdout
            proc.returncode = returncode
            procs.append(proc)

        def _side_effect(*args, **kwargs):
            if procs:
                return procs.pop(0)
            raise AssertionError(
                "run_secret_cli called more times than expected"
            )

        mocker.patch(
            "kleys_secret_source.run_secret_cli", side_effect=_side_effect
        )

    return _fake


@pytest.fixture
def home_path(tmp_path: Path) -> Path:
    return tmp_path
