# Stage Skill, Plugin and MCP approvals for Eclipse AI Registry

[Version review reports](https://serialnumber9.github.io/Lyrito-Registry/reports/) · [JSON](https://serialnumber9.github.io/Lyrito-Registry/reports/index.json)

Match the pinned source and full package digest. Local `evidence.json` includes `reportUrl`. Eclipse approval files keep their existing schema. Check the status and timestamp before use. Historical reports grant no installation rights.

[简体中文](README.md) · [Integration guide](../README.en.md)

[Static reviews of the first three Skills](REVIEWS.md) cover the listed revisions only. These are Lyrito findings and do not imply Eclipse approval.

Lyrito maintainers can stage a mix of reviewed Skills, Plugins and MCP configurations locally. The adapter never creates an organization, publishes approvals, tracks updates or revokes previous approvals.

## Generate a draft

Run from the Lyrito-Registry root with Python 3.10+, a trusted sibling Lyrito client checkout and the local GitHub CLI signed in as `SerialNumber9`. Create `../selection.json` and replace every placeholder. Copy `repo_url` and `provenance.sha256` from the signed catalog for each reviewed revision. Enter the actual approval date, which cannot be in the future.

Keep only the entries you need. For MCP, replace `io.example/demo` with the exact `serverId` you verified in the MCP Registry. The local key in `mcpServers` becomes `config.serverKey`. The adapter checks the ID syntax only.

```json
[
  {
    "repo_url": "https://github.com/owner/repo/tree/<40-hex-commit>/skills/demo",
    "sha256": "<64-hex-Lyrito-provenance-sha256>",
    "date": "YYYY-MM-DD"
  },
  {
    "repo_url": "https://github.com/owner/repo/tree/<40-hex-commit>/plugins/demo",
    "sha256": "<64-hex-Lyrito-provenance-sha256>",
    "date": "YYYY-MM-DD"
  },
  {
    "repo_url": "https://github.com/owner/repo/tree/<40-hex-commit>/servers/demo",
    "sha256": "<64-hex-Lyrito-provenance-sha256>",
    "date": "YYYY-MM-DD",
    "serverId": "io.example/demo"
  }
]
```

```powershell
python -m pip install cryptography
$env:PYTHONPATH = (Resolve-Path ../Lyrito).Path
python Integrations/snapshot.py ../lyrito-snapshot --signed-catalog
python Integrations/eclipse-ai-registry/adapter.py ../lyrito-snapshot ../selection.json ../lyrito-draft --state ../lyrito-state.json
```

Use fresh snapshot and draft paths for each run. Reuse the protected `--state` file to detect rollbacks. Signature verification updates it even if subsequent GitHub checks fail. Investigate discrepancies without discarding the checkpoint.

## Before publishing

The adapter reuses the [signature and withdrawal checks](../export.py) and verifies repository and owner IDs at the selected source. A failed check or duplicate output path stops the entire batch.

| Output under `organization/` | What the approval covers |
| --- | --- |
| `skills/*.json` | The complete Skill directory at the pinned commit, including `SKILL.md`. |
| `plugins/*.json` | The complete Plugin directory at the pinned commit. The name in `plugin.json` must match the reviewed name. |
| `mcp/*.json` | One server configuration from the exact `mcp.json` blob. No adjacent files or runtime behavior are covered. |

Skills and Plugins must be in subdirectories. The adapter checks the entire file list and each Git blob. Hidden paths, symlinks, submodules and truncated trees are rejected. A license added by Lyrito from outside the directory is excluded.

Remote MCP supports HTTPS `streamable-http` and `sse`. URLs cannot contain user credentials, queries or fragments. Use `${TOKEN}` or `Bearer ${TOKEN}` for header values. Only `x-mcp-toolset` accepts a limited literal value. Check the endpoint and access scope separately. The adapter never contacts the server.

Local MCP supports `stdio`. The adapter infers `stdio` if a valid command configuration omits `type`. This sample upstream `mcp.json` uses a fictional package.

```json
{
  "mcpServers": {
    "demo": {
      "type": "stdio",
      "command": "npx",
      "args": ["-y", "@example/demo@1.2.3", "--dir", "<folder>"],
      "env": {"API_KEY": "${DEMO_KEY}"},
      "cwd": "${PLUGIN_DATA}/cache"
    }
  }
}
```

- Use a bare executable name for `command`. For `npx`, optionally pass `-y` or `--yes` before an exact `package@1.2.3`. For `uvx`, use `package==1.2.3` or `package@1.2.3`.
- `args` preserves simple arguments and placeholders such as `<folder>` in order. Keep credentials out of arguments. Use only `${NAME}` references in `env`. Set `cwd` relative to the workspace or under `${PLUGIN_ROOT}` or `${PLUGIN_DATA}`.
- The adapter never expands variables, downloads packages or starts the server. Approval covers the configuration only. Verify the executable, package source, arguments and permissions separately.

Keep `evidence.json` local. It records each source and Lyrito digest. For Skills and Plugins it also records the expected Eclipse `contentHash` (first 12 hex digits of SHA-256 over sorted relative paths, each followed by its raw file bytes). MCP exports the configuration itself.

After organization approval, compare IDs, sources and existing approvals against the [Eclipse schemas](https://github.com/eclipsefdn-ai-registry/ai-registry-core/tree/75ddba11fbab5c147d3fd5ff4070457a7639e57f/schemas). Merge only the contents of `organization/` into a working branch of the organization repository. Run `npm run validate:local` there and inspect the diff before submitting separately. Verify the published commit and hash or MCP configuration in the feed.

Run offline tests with `python -B -m unittest discover -s Integrations/eclipse-ai-registry`.

## Scheduled rechecks of the pilot Skills

From this directory run `./refresh.ps1 -Client E:/Lyrito -OutputRoot E:/ecl24-sync` with a trusted client and SerialNumber9 in local GitHub CLI. After acceptance, append `-Schedule` to register a daily Windows task at 09:00 local time. Registration only sets the schedule. Preserve state.json across runs for rollback and withdrawal tracking.

Keep reviews.json sorted by skillId. Each finding is bound to a revision and both digests. Review new versions separately. The task only stages local drafts. On failure inspect the exit status and withdrawal and quarantine feeds. Promptly request removal of any published revoked entries. Use only the batch referenced by ready.json after a successful run. Include REVIEWS.md and reports alongside the approvals in the organization branch described above. Keep report fields out of approval JSON.
