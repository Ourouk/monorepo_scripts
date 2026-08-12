# monorepo_scripts

Two Python CLIs that sit one directory above a compose project root:

- **`devstack/`** — a Rich TUI package for a `docker-compose.yml`. Launches / relaunches / stops each derived profile, restarts individual services, optionally manages a managed block in `/etc/hosts`, and shows clickable `https://` URLs above the menu once those hosts entries are actually injected. Profiles and services are derived from each service's `profiles:` key — nothing is hardcoded. The top-level `devstack.py` is a thin shim over the package.
- **`hostctl/hostsctl.py`** — sibling helper, run as root, that adds/removes DNS entries in a delimited block of the system hosts file from inline arguments. Stdlib only.

Neither ships its own `docker-compose.yml`; the real compose file lives one level up at the project that uses these scripts.

## Setup

```bash
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
uv pip install --python .venv/bin/python -r requirements-dev.txt   # optional: pytest + ruff
```

`devstack.py` has `rich` + `PyYAML` as hard dependencies. `hostsctl.py` is stdlib-only.

Run the unit suite (no Docker or root needed) with `python -m pytest test/`, and lint with `ruff check devstack.py devstack/ hostctl/hostsctl.py`. A GitHub Actions workflow runs both on every push.

For interactive container logs, use [lazydocker](https://github.com/jesseduffield/lazydocker).

## Run

```bash
# Quick smoke tests against the sample compose files
./test/run-example1.sh   # Med2Go
./test/run-example2.sh   # PProFirst

# Against your own project
STACK_CONFIG=/path/to/your/stack.yaml .venv/bin/python devstack.py
# or: STACK_CONFIG=... .venv/bin/python -m devstack
# or, once installed as a package (uv pip install .): STACK_CONFIG=... devstack
```

The `stack.yaml` (or `$STACK_CONFIG`) file holds only non-derivable settings — `compose_file`, optional `env_file`, `port_clash`, `refresh_interval`, optional `recreate_after_build` (auto-recreate running profiles after a build instead of asking), optional `hosts:` block (whose entries are shown as clickable `https://` URLs above the menu once the block is applied to `/etc/hosts`).

## Heads-up about the sample `.env` files

The env files in `test/samples/` (`test/samples/.env.example1`, `test/samples/.env.example2`) contain **random placeholder strings** for credentials (database passwords, AWS keys, Auth0 client IDs, etc.). They are **filler for tests only** — they are not real secrets and have no relation to any real tenant. Replace them before pointing a real stack at a real environment.

## More

See `AGENTS.md` for the full developer cheat sheet (architecture, menu structure, elevation flow on each OS, conventions, known gotchas).
