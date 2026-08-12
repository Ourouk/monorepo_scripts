# Agent Guide

## Purpose

- `devstack/` is a Rich TUI for Docker Compose profiles; `devstack.py` and `python -m devstack` are equivalent entry points.
- `hostctl/hostsctl.py` is a separate stdlib-only helper, run as root, that adds/removes DNS entries in a managed block of `/etc/hosts` from inline `--target-ip` / `--entry` arguments (no config file).
- Profiles and services come from the target Compose file. Do not duplicate them in tool code.

## Quick Setup In Another Monorepo

The fastest integration is to place this tool directory beside the Compose file and add a project-specific `stack.yaml`:

```text
my-monorepo/
├── docker-compose.yml
├── .env
├── stack.yaml
└── tools/monorepo_scripts/   # this repository, or copied contents
```

If the tool is nested at `tools/monorepo_scripts`, paths in `stack.yaml` are resolved relative to that tool directory:

```yaml
compose_file: ../../docker-compose.yml
env_file: ../../.env
port_clash:
  message: "Only one profile may run at a time."
refresh_interval: 5
```

For the least path confusion, co-locate `stack.yaml` with the scripts and use an absolute `STACK_CONFIG` path when invoking from elsewhere.

```bash
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
STACK_CONFIG=/path/to/stack.yaml .venv/bin/python devstack.py
```

`stack.yaml` supports `compose_file`, optional `env_file`, required `port_clash.message`, `refresh_interval` (dashboard polling seconds, default 5), and optional `hosts: {target_ip, entries}`. The hosts menu is hidden unless `hosts` is configured, and the clickable URLs above the menu only appear while that project's block is actually present in the hosts file (`devstack/hosts.py::hosts_injected`).

## Commands

```bash
.venv/bin/ruff check devstack.py devstack/ hostctl/hostsctl.py
.venv/bin/python -m py_compile devstack.py devstack/*.py devstack/ui/*.py hostctl/hostsctl.py
.venv/bin/python -m pytest test/
printf 'q\n' | ./test/run-example1.sh
printf 'q\n' | ./test/run-example2.sh
```

`pytest` (and `ruff`) come from `requirements-dev.txt` (`uv pip install --python .venv/bin/python -r requirements-dev.txt`). The unit suite in `test/` covers compose derivation, hosts block editing, config validation, state parsing and menu structure — it never touches Docker or `/etc/hosts`. Docker smoke tests require Docker Compose v2 and a running daemon; the sample scripts use `test/samples/` and `test/stack.example{1,2}.yaml`.

## Runtime Behavior

- The main menu manages each derived profile, restarts a selected service, stops everything, optionally manages hosts, or quits.
- A profile submenu provides launch, relaunch (`down` then `up -d`), stop, and back; when the profile contains at least one service with a `build:` section it also offers a build action (`docker compose --profile <name> build`, which only builds the buildable services in that profile). After a successful build devstack offers to recreate the running profiles (`up -d --force-recreate`) so the fresh images are picked up.
- Launch/relaunch checks for other running profiles and asks before stopping them or starting despite a possible port clash. Building skips this check (nothing runs).
- Interactive logs are intentionally not part of the TUI; recommend lazydocker instead.
- Docker prerequisite failures exit with a red message. `hostctl` Apply/Remove use native elevation.

## Architecture Constraints

- `devstack/app.py` owns polling, timed single-key input, action dispatch, and the one persistent alternate-screen Rich `Layout`.
- `devstack/ui/layout.py` owns named layout regions. Update dashboard and menu regions in place; do not rebuild or replace the whole layout during refreshes.
- `Live` uses explicit refreshes with `auto_refresh=False` to avoid mutating a Layout while Rich renders it. Keep Unix raw mode enabled before `select.select`, then always restore terminal settings.
- Actions that prompt or spawn subprocesses stop `Live` first and restart it afterward. Do not print subprocess output into an active live display.
- `AppContext(cfg, stack, state)` carries runtime data. Keep rendering free of Docker calls.

## Operational Gotchas

- The default `stack.yaml` points at `docker-compose.yml`, which is intentionally absent here; use a config whose `compose_file` exists.
- `env_file` must be configured when Compose uses `${VAR}` values that are not otherwise exported.
- Use `uv` for environment setup; `requirements.txt` contains `rich` and `PyYAML`. There is no `pyproject.toml`.
- `hostctl/hostsctl.py` accepts inline `--target-ip` and repeated `--entry` arguments only (no config file). An optional `--project` scopes the managed block markers; devstack always passes `ctx.stack.name` so each project owns a distinct block in `/etc/hosts`.
