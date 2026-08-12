# hostsctl

Manage a small, clearly-delimited block in your system hosts file from a single JSON config. Stateless, zero dependencies, stdlib only.

## Install

No install needed. Copy `hostsctl.py` into your project root and run it with `python3`. It reads `hostctl.json` from the current working directory.

## Config

Create `hostctl.json` in the project root:

```json
{
  "target_ip": "127.0.0.1",
  "entries": ["api.myapp.local", "app.myapp.local", "admin.myapp.local"]
}
```

- `target_ip` — required, must be a valid IP address.
- `entries` — array of hostnames; duplicates are dropped.
- `project` — optional. When set, the managed block markers are scoped to this project (`# --- hostsctl start [PROJECT] ---`), so several projects can own separate blocks in the same hosts file. Default: plain, unscoped block as before.

## Usage

```
python3 hostsctl.py <apply|remove|status> [--stdout]
```

| Action | Effect |
|---|---|
| `apply` | Rebuilds the managed block at the end of the hosts file from the config. |
| `remove` | Deletes only the managed block. |
| `status` | Shows the hosts file path and which entries are present. |

| Flag | Effect |
|---|---|
| `--stdout` | Prints the resulting content to stdout instead of writing. |
| `--project NAME` | Overrides `project` from the JSON config (or scopes the block when using inline `--target-ip` / `--entry`). |

`apply` and `remove` write the real file and require root (`sudo python3 hostsctl.py apply` on Unix, an elevated prompt on Windows). `status` and `--stdout` work unprivileged.

## How it works

- Hosts path auto-detected: `/etc/hosts` (Linux/macOS) or `C:\Windows\System32\drivers\etc\hosts` (Windows).
- The managed block is delimited by `# --- hostsctl start ---` / `# --- hostsctl end ---` and always rebuilt fresh at the end of the file, so it can never go stale. With a `project`, the delimiters become `# --- hostsctl start [PROJECT] ---` / `# --- hostsctl end [PROJECT] ---`.
- `remove` only ever deletes the block matching the given scope: without `--project` it deletes the plain block, with `--project` only that project's block — other projects' blocks are untouched.
- Everything outside the markers is left untouched, line-for-line. CRLF is normalized on read; output uses the platform newline.
- Idempotent: running `apply` repeatedly produces identical output.

## Example

```bash
# preview the change without writing
python3 hostsctl.py apply --stdout

# write it for real
sudo python3 hostsctl.py apply

# check what's in place
python3 hostsctl.py status

# tear it down
sudo python3 hostsctl.py remove
```

Resulting `/etc/hosts`:

```
127.0.0.1   localhost
::1         localhost ip6-localhost

# --- hostsctl start ---
127.0.0.1 api.myapp.local
127.0.0.1 app.myapp.local
127.0.0.1 admin.myapp.local
# --- hostsctl end ---
```
