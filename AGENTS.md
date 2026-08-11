# AGENTS.md — monorepo_scripts

## What this repo is
Two Python CLIs that sit one directory above a compose project root:
- `devstack/` — a Rich TUI **package** for a `docker-compose.yml` (launch/relaunch/stop per profile, restart a service, managed `/etc/hosts` block). The top-level `devstack.py` is a thin shim; `python -m devstack` is equivalent.
- `hostctl/hostsctl.py` — sibling helper that rewrites a delimited block in the system hosts file (stdlib only).

Neither ships its own `docker-compose.yml`; the real compose file lives one level up at the project that uses these scripts. `test/samples/` ships two example compose files (Med2Go, PProFirst) used by the test scripts + configs.

## Setup

```bash
# one-time
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

`devstack` has `rich` + `PyYAML` as hard deps (no fallback parser). `hostsctl.py` is stdlib-only. `requirements.txt` lists the runtime dependencies; there is no `pyproject.toml`.

`build-essential`/`pip` is not available on this box; always go through `uv` for the venv.

## Commands

```bash
# lint (ruff is at /usr/bin/ruff, system-wide)
ruff check devstack.py devstack/ hostctl/hostsctl.py

# syntax check
.venv/bin/python -m py_compile devstack.py devstack/*.py devstack/ui/*.py

# quick sanity: read-only run that quits
printf 'q\n' | ./test/run-example1.sh
printf 'q\n' | ./test/run-example2.sh

# run against a real compose file
STACK_CONFIG=/path/to/your/stack.yaml .venv/bin/python devstack.py
# or: STACK_CONFIG=/path/to/your/stack.yaml .venv/bin/python -m devstack
```

`devstack` checks that `docker` is on PATH and the daemon is running; it exits with a red error if not. For a pure TUI smoke test (no docker), mock `check_prerequisites = lambda: None`.

## Config

`stack.yaml` (or `$STACK_CONFIG`) has only non-derivable settings:
- `compose_file` — required, path to the docker compose file.
- `env_file` (optional) — passed as `--env-file` to every `docker compose` invocation for `${VAR}` substitution.
- `port_clash` — warning message shown when another profile is running.
- `refresh_interval` (seconds, default 5) — controls dashboard state polling.
- `hosts` (optional) — `{target_ip, entries}` enables the `hosts` sub-menu. Without it, the `hosts` entry is hidden.

`$STACK_CONFIG` overrides the config path. The `test/stack.example{1,2}.yaml` files plus `test/run-example{1,2}.sh` are the canonical way to launch against a sample.

## devstack architecture

Package layout (`devstack.py` is a thin shim over `devstack.app.main`):

```text
devstack/
├── __main__.py      # python -m devstack
├── app.py           # lifecycle: Live loop + keyboard dispatch
├── state.py         # AppState / ContainerState / AppContext dataclasses
├── config.py        # stack.yaml -> Config (lazy singleton)
├── compose.py       # derive_profiles / load_stack (Stack)
├── docker.py        # compose command building, fetch_states, prerequisites
├── actions.py       # launch / relaunch / stop / restart
├── navigation.py    # menu_entries + menu level transitions
├── hosts.py         # elevated /etc/hosts edits via hostctl
└── ui/              # layout.py, dashboard.py, menu.py, styles.py
```

- All profiles and services are **derived** from the compose file's `profiles:` keys — never hardcoded. Services with no `profiles:` key are treated as unprofiled and joined into every discovered profile.
- Menu is two-level: main menu lets the user pick a profile (`{profile} profile`) which opens a sub-menu (Launch / Relaunch / Stop / `q` Back). The main menu also offers restart and stop-all actions. The `hosts` entry opens a hosts sub-menu (Apply / Remove / Status). `q` in main quits.
- State and rendering are **separated**: the main loop polls `docker.fetch_states` into `AppState.states`, then explicitly updates the pure `ui.layout` renderables. Everything threads through an `AppContext(cfg, stack, state)` rather than module globals — the only module-level singletons are the lazy `get_config()` and the shared `console`.
- `Live` owns one persistent alternate-screen `Layout` with explicit refreshes. The main loop updates and repaints the dashboard layout region after each poll and the menu region after navigation. Actions that produce output or spawn subprocesses exit the Live context first; pure state transitions (profile switch, back-to-main) stay inside Live.
- Each action that spawns docker (launch/relaunch/stop, restart, stop-all) is a no-op `run_attached` mock target for tests; mock `check_prerequisites` and `run_attached` to TUI-test without docker.

## Elevated hosts edits

`devstack` shells out to `hostctl/hostsctl.py` (`hostctl_path` next to it) for Apply/Remove, passing config via `--target-ip` / `--entry` on argv (no temp file). Elevation is per-OS, prompting the user with the **native** auth UI:

- **Linux:** `pkexec` (polkit popup) if available, else `sudo` (terminal prompt).
- **macOS:** `osascript -e 'do shell script "…" with administrator privileges'` (native popup).
- **Windows:** `powershell Start-Process python -ArgumentList '…' -Verb RunAs -Wait -WindowStyle Hidden` (UAC popup, elevated child runs hidden).

`Status` is always non-elevated. `pkexec` does **not** accept `--` as a command separator; don't add it.

`hostsctl.py` also accepts its config inline (`--target-ip <ip> --entry name …`); falls back to reading `hostctl.json` from cwd for backward compatibility with the documented standalone usage.

## Conventions

- Ruff: keep `ruff check` green. Lambdas assigned to names trip E731 — use `def` inside loops instead.
- Rich markup: keys in menu prompts use `[cyan][{key}][/cyan]` with `rich.markup.escape(...)` (literal `[q]` would be eaten as a style tag).
- No comments added unless asked; no docstring bloat.
- Keep dependency changes synchronized with `requirements.txt`.

## Known gotchas

- The repo does **not** contain a real `docker-compose.yml`; running `devstack.py` against the default `stack.yaml` (`compose_file: docker-compose.yml`) will `FileNotFoundError` at import time. Always point `STACK_CONFIG` at a config whose `compose_file` exists, or use the test scripts.
- `example2.yml` references many `${VAR}` (POSTGRES_USER, REDIS_HOST_PORT, etc.) which `docker compose` warns about as "not set" unless `env_file` is supplied. `test/stack.example2.yaml` is wired to `test/samples/.env.example2`.
- `check_prerequisites` exits hard if `docker info` fails — no graceful "no daemon" mode.
- `print()` in `run_attached` writes a real newline after the `$ …` echo; don't replace with `console.print("")` (ANSI leaks under `Live`).
