# hostsctl

External tool to add/remove DNS entries in the system hosts file. Stateless, zero dependencies, stdlib only. **Run it as root** — it rewrites `/etc/hosts` (or the Windows hosts file).

## Usage

Config comes only from inline arguments — no config file.

```
sudo python3 hostsctl.py apply --target-ip 127.0.0.1 --entry api.myapp.local --entry app.myapp.local [--project NAME]
sudo python3 hostsctl.py remove [--project NAME]
```

| Action | Effect |
|---|---|
| `apply` | Rebuilds the managed block at the end of the hosts file. Requires `--target-ip` and at least one `--entry`. |
| `remove` | Deletes only the managed block. |

| Flag | Effect |
|---|---|
| `--stdout` | Prints the resulting content to stdout instead of writing the file (no root needed). |
| `--target-ip IP` | IP address to map the entries to (required for `apply`). |
| `--entry NAME` | Hostname to add (repeatable). |
| `--project NAME` | Scopes the managed block to a project, so several projects own separate blocks in the same hosts file. |

`apply` and `remove` write the real file and require root (`sudo` on Unix, an elevated prompt on Windows). `--stdout` works unprivileged.

## How it works

- Hosts path auto-detected: `/etc/hosts` (Linux/macOS) or `C:\Windows\System32\drivers\etc\hosts` (Windows).
- The managed block is delimited by `# --- hostsctl start ---` / `# --- hostsctl end ---` and always rebuilt fresh at the end of the file, so it can never go stale. With a `--project`, the delimiters become `# --- hostsctl start [NAME] ---` / `# --- hostsctl end [NAME] ---`.
- `remove` only ever deletes the block matching the given scope: without `--project` it deletes the plain block, with `--project` only that project's block — other projects' blocks are untouched.
- Writes are atomic (temp file + rename, symlink-aware, original permissions preserved), so a crash can never leave a half-written hosts file. An orphaned `start` marker with no matching `end` is treated as extending to EOF and replaced/removed on the next `apply`/`remove`.
- Everything outside the markers is left untouched, line-for-line. CRLF is normalized on read; output uses the platform newline.
- Idempotent: running `apply` repeatedly produces identical output.

## Example

```bash
# preview the change without writing
python3 hostsctl.py apply --stdout --target-ip 127.0.0.1 --entry app.myapp.local

# write it for real
sudo python3 hostsctl.py apply --target-ip 127.0.0.1 --entry app.myapp.local --entry api.myapp.local

# tear it down
sudo python3 hostsctl.py remove
```

Resulting `/etc/hosts`:

```
127.0.0.1   localhost
::1         localhost ip6-localhost

# --- hostsctl start ---
127.0.0.1 app.myapp.local
127.0.0.1 api.myapp.local
# --- hostsctl end ---
```
