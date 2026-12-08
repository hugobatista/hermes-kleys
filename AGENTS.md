# AGENTS.md — hermes-kleys

Hermes Agent secret-source plugin backed by the kleys keyring vault.

## Commands

```bash
uv sync --group dev          # install dev deps (incl. hermes-agent)
uv run pytest                # runs pytest + coverage (100% required)
uv run mypy                  # typecheck (strict)
uv run ruff check .          # lint
uv run ruff format --check . # format check
```

The runtime version lives in `.python-version`; `uv` reads it automatically.
Dependency and runtime updates are managed by Renovate; see `renovate.json`
and the shared presets. The Python floor is defined in `pyproject.toml`.

## Layout

- `plugin.yaml` + `__init__.py` at repo root — required by the Hermes
  plugin loader. `__init__.py` uses a relative import and is loaded as
  `hermes_plugins.kleys`; never import it directly.
- `kleys_secret_source.py` — the `KleysSecretSource(SecretSource)`
  implementation. This is the only file mypy checks.
- `stubs/agent/secret_sources/base.pyi` — type stub for the Hermes
  secret-source API (`agent` ships untyped on PyPI). mypy resolves it
  via `mypy_path`.
- `tests/` — unit + conformance tests against the real `hermes-agent`
  package. pytest uses `--confcutdir=tests` + `--import-mode=importlib`
  so the root `__init__.py` (invalid as a PyPI package name) is never
  collected.

## Contract

`fetch()` never raises, never prompts, only returns what it would
contribute. Shell out with `run_secret_cli()`, forward only
`KLEYS_PASSWORD` via `allow_env`, plus the non-secret
`DBUS_SESSION_BUS_ADDRESS` via `extra_env` on Linux.
`override_existing` defaults to True (rotation).
`protected_env_vars` = `{"KLEYS_PASSWORD"}`.

Run all of lint, format, tests, and mypy after implementing a feature
or fixing a bug.