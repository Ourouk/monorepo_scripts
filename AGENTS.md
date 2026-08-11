# AGENTS.md — monorepo_scripts

## What this repo is
Two standalone Python CLIs that sit one directory above a compose project root:
- `devstack.py` — Rich TUI for a `docker-compose.yml` (launch/relaunch/stop per profile, logs, restart a service, managed `/etc/hosts` block).
- `hostctl/hostsctl.py` — sibling helper that rewrites a delimited block in the system hosts file (stdlib only).

Neither ships its own `docker-compose.yml`; the real compose file lives one level up at the project that uses these scripts. `test/samples/` ships two example compose files (Med2Go, PProFirst) used by the test scripts + configs.

## Setup

```bash
# one-time
uv venv .venv
uv pip install --python .venv/bin/python rich pyyaml
```

`devstack.py` has `rich` + `PyYAML` as hard deps (no fallback parser). `hostsctl.py` is stdlib-only. No `requirements.txt` / `pyproject.toml` — the venv is the manifest.

`build-essential`/`pip` is not available on this box; always go through `uv` for the venv.

## Commands

```bash
# lint (ruff is at /usr/bin/ruff, system-wide)
ruff check devstack.py hostctl/hostsctl.py

# syntax check
.venv/bin/python -m py_compile devstack.py hostctl/hostsctl.py

# quick sanity: read-only run that quits
printf 'q\n' | ./test/run-example1.sh
printf 'q\n' | ./test/run-example2.sh

# run against a real compose file
STACK_CONFIG=/path/to/your/stack.yaml .venv/bin/python devstack.py
```

`devstack.py` checks that `docker` is on PATH and the daemon is running; it exits with a red error if not. For a pure TUI smoke test (no docker), mock `check_prerequisites = lambda: None`.

## Config

`stack.yaml` (or `$STACK_CONFIG`) has only non-derivable settings:
- `compose_file` — required, path to the docker compose file.
- `env_file` (optional) — passed as `--env-file` to every `docker compose` invocation for `${VAR}` substitution.
- `port_clash` — warning message shown when another profile is running.
- `refresh_interval` (seconds, default 5) — drives the rich `Live` auto-refresh.
- `hosts` (optional) — `{target_ip, entries}` enables the `hosts` sub-menu. Without it, the `hosts` entry is hidden.

`$STACK_CONFIG` overrides the config path. The `test/stack.example{1,2}.yaml` files plus `test/run-example{1,2}.sh` are the canonical way to launch against a sample.

## Stack.py architecture

- All profiles and services are **derived** from the compose file's `profiles:` keys — never hardcoded. Services with no `profiles:` key are treated as unprofiled and joined into every discovered profile.
- Menu is two-level: main menu lets the user pick a profile (`{profile} profile`) which opens a sub-menu (Launch / Relaunch / Stop / `q` Back). The `hosts` entry opens a hosts sub-menu (Apply / Remove / Status). `q` in main quits.
- `Live` with `get_renderable` + `refresh_per_second` runs the dashboard auto-refresh. Actions that produce output or spawn subprocesses exit the Live context first (they are *not* `_inside_live`); pure state transitions (profile switch, back-to-main) stay inside Live.
- Each action that spawns docker (launch/relaunch/stop, logs, restart, stop-all) is a no-op `run_attached` mock target for tests; mock `check_prerequisites` and `run_attached` to TUI-test without docker.

## Elevated hosts edits

`devstack.py` shells out to `hostctl/hostsctl.py` (`hostctl_path` next to it) for Apply/Remove, passing config via `--target-ip` / `--entry` on argv (no temp file). Elevation is per-OS, prompting the user with the **native** auth UI:

- **Linux:** `pkexec` (polkit popup) if available, else `sudo` (terminal prompt).
- **macOS:** `osascript -e 'do shell script "…" with administrator privileges'` (native popup).
- **Windows:** `powershell Start-Process python -ArgumentList '…' -Verb RunAs -Wait -WindowStyle Hidden` (UAC popup, elevated child runs hidden).

`Status` is always non-elevated. `pkexec` does **not** accept `--` as a command separator; don't add it.

`hostsctl.py` also accepts its config inline (`--target-ip <ip> --entry name …`); falls back to reading `hostctl.json` from cwd for backward compatibility with the documented standalone usage.

## Conventions

- Ruff: keep `ruff check` green. Lambdas assigned to names trip E731 — use `def` inside loops instead.
- Rich markup: keys in menu prompts use `[cyan][{key}][/cyan]` with `rich.markup.escape(...)` (literal `[q]` would be eaten as a style tag).
- No comments added unless asked; no docstring bloat.
- Don't add `commands.txt` or `requirements.txt` — the venv + Ruff are the contract.

## Known gotchas

- The repo does **not** contain a real `docker-compose.yml`; running `devstack.py` against the default `stack.yaml` (`compose_file: docker-compose.yml`) will `FileNotFoundError` at import time. Always point `STACK_CONFIG` at a config whose `compose_file` exists, or use the test scripts.
- `example2.yml` references many `${VAR}` (POSTGRES_USER, REDIS_HOST_PORT, etc.) which `docker compose` warns about as "not set" unless `env_file` is supplied. `test/stack.example2.yaml` is wired to `test/samples/.env.example2`.
- `check_prerequisites` exits hard if `docker info` fails — no graceful "no daemon" mode.
- `print()` in `run_attached` writes a real newline after the `$ …` echo; don't replace with `console.print("")` (ANSI leaks under `Live`).
