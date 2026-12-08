# hermes-kleys 🔐

Hermes Agent **secret-source plugin** backed by the [kleys](https://github.com/hugobatista/kleys)
keyring vault. At startup, Hermes pulls each configured kleys key as a
whole `.env` blob and exports it into the process environment — the same
trust boundary as the bundled Bitwarden BSM bulk source.

## Requirements

- **Python** — see `pyproject.toml` for the supported floor. The runtime is pinned in `.python-version`; dependency and runtime updates are managed by Renovate (see `renovate.json`).
- Hermes Agent
- kleys CLI with `lookup --json` (kleys **>= 0.2.0**), on the PATH visible
  to Hermes
- An unlocked system keyring (GNOME Keyring, KWallet, macOS Keychain,
  Windows Credential Manager)
- On Linux, `DBUS_SESSION_BUS_ADDRESS` set in Hermes' environment; the
  plugin forwards it to the kleys child so SecretStorage can reach the
  session bus

## Install

```bash
hermes plugins install hugobatista/hermes-kleys --enable
```

Or drop the repo into `~/.hermes/plugins/kleys/`.

The plugin is in active development — no release tag yet. Install from
`main` during development; pin `--ref <commit-sha>` once a release is cut.

## Configure

```yaml
# ~/.hermes/config.yaml
plugins:
  enabled: [kleys]

secrets:
  sources: [kleys]
  kleys:
    enabled: true
    keys: [myproject, myproject-prod]
    # binary: kleys              # optional: path/name of the kleys CLI
    # timeout_seconds: 30        # optional: wall-clock budget per key
    # override_existing: true    # optional: default true (rotation)
```

If your kleys entries are **encrypted** (the default), set the encryption
password so the plugin can decrypt without prompting:

```bash
export KLEYS_PASSWORD='your-kleys-password'
```

The startup path never reads stdin or prompts for a password: a missing
password, an unknown key, or a wrong password is reported as a
machine-readable error and Hermes continues with the secrets it already
has. A locked desktop keyring may still show its own unlock prompt; the
per-key timeout bounds the wait.

## How it works

For each key in `secrets.kleys.keys`, the source runs
`kleys lookup --json --key=<key>` with a minimal child environment that
forwards `KLEYS_PASSWORD` plus `DBUS_SESSION_BUS_ADDRESS` on Linux. The
`.env` blob is parsed and every
`KEY=VALUE` pair is contributed to the environment with the `(from kleys)`
provenance label.

- `shape: bulk` — the whole blob is injected; mapped sources outrank it
  on conflicting vars.
- `override_existing: true` (default) — kleys values overwrite existing
  env vars, so rotating a credential in kleys takes effect immediately.
  Set `override_existing: false` to respect pre-existing values instead.
- `KLEYS_PASSWORD` is a protected bootstrap token: no source (including
  this one) can ever overwrite it.

## Error mapping

| kleys envelope | Hermes ErrorKind | Meaning |
|---|---|---|
| binary missing / timeout | `BINARY_MISSING` / `TIMEOUT` | kleys not on PATH or took too long |
| `NO_SECRETS`, `NO_PASSWORD` | `NOT_CONFIGURED` | empty key or `KLEYS_PASSWORD` missing |
| `DECRYPT_FAILED` | `AUTH_FAILED` | wrong password or corrupted data |
| `BACKEND_UNAVAILABLE` | `INTERNAL` | keyring backend unavailable |
| `INTERNAL_ERROR` | `INTERNAL` | unexpected kleys failure |
| malformed output | `INTERNAL` | older kleys or a bug |

## Development

```bash
uv sync --group dev
uv run pytest              # pytest + coverage (100% required)
uv run mypy                # typecheck
uv run ruff check .        # lint
uv run ruff format --check .  # format check
```

The test suite installs `hermes-agent` from PyPI and asserts the real
secret-source contract, including a full `apply_all()` round trip.

## License

GPL-3.0-only, matching kleys.