# Integrate Lyrito Registry

[简体中文](README.md) · [Registry overview](../README.en.md)

Lyrito maintainers can [stage version-specific Skill, Plugin and MCP configuration approvals for Eclipse AI Registry](eclipse-ai-registry/README.en.md) locally.

Copy [preview.ts](preview.ts) or [preview.py](preview.py) to add extension search to an app. To serve downloadable Skills, use [export.py](export.py) to verify signatures and withdrawals before publishing the generated directory.

Run these examples from the Lyrito-Registry root with Python 3.10+ and an authenticated GitHub CLI. The TypeScript example uses Node.js 24.2+.

## MCP Skills (SEP-2640)

[Server](mcp_skills.py) · [Client smoke test](check_mcp.py) · [Tests](test_mcp_skills.py)

Run from the Registry root with Python 3.11+, authenticated GitHub CLI and a separate trusted [Lyrito checkout](https://github.com/SerialNumber9/Lyrito) on `PYTHONPATH` (PowerShell: `$env:PYTHONPATH = (Resolve-Path ../Lyrito).Path`, Bash: `export PYTHONPATH="$(cd ../Lyrito && pwd)"`). Keep downloaded data off the import path.

```sh
python -m pip install "mcp[skills]==2.4.1" cryptography PyYAML
python Integrations/mcp_skills.py --http --state ../lyrito-mcp-state.json
# In another terminal in the same environment
python Integrations/check_mcp.py
```

This starts a local, unauthenticated test endpoint at `http://127.0.0.1:8000/mcp`. Do not expose it publicly. Omit `--http` for stdio. Use absolute paths in client configs. Repeat `--skill NAME` to restrict the list. Missing or withdrawn names disappear. Use `--root ../lyrito-snapshot` to read an existing signed snapshot instead of downloading. Set `LYRITO_TEST_SNAPSHOT` to that path to enable the stdio test.

The provisional SDK extension serves discovery, lookup, directory and resource reads. No installation or execution. Only compatible document-only Skills are exposed. A script excludes the whole package. The package digest in each URI prevents old links from serving a new revision. Check individual resource digests with the SDK. The source and package digest in `_meta` describe server-side verification, not independent proof for a remote client.

On first access and after `--refresh-seconds` (default 3600), one request rebuilds the catalog while others wait. Signed policy, withdrawals and quarantine are rechecked before serving. A failed refresh fails the request and the next request retries. Updates are invisible until refresh. Re-list to see changes. Protect and reuse a private checkpoint per single writer. The server does not invalidate client caches or enforce per-user authorization.

## Search the preview

Skip the first command if you already have `cards.json`. The downloader uses your local `gh api` and requires a new output directory.

```sh
python Integrations/snapshot.py ../lyrito-snapshot --signed-catalog
python Integrations/preview.py ../lyrito-snapshot/cards.json --query github --format agent_plugin_v1
node Integrations/preview.ts ../lyrito-snapshot/cards.json --query github --format agent_plugin_v1
```

Pass a parsed array to either helper. Filter by `skill_md`, `agent_plugin_v1` or `mcp_json`, or omit the filter to search all formats.

```ts
import { readFile } from "node:fs/promises";
import { parseCards } from "./Integrations/preview.ts";

const data = JSON.parse(await readFile("../lyrito-snapshot/cards.json", "utf8"));
const matches = parseCards(data, undefined, "github");
console.log(matches.slice(0, 3));
```

```python
import json
from pathlib import Path
from Integrations.preview import parse_cards

data = json.loads(Path("../lyrito-snapshot/cards.json").read_bytes())
matches = parse_cards(data, query="github")
print(matches[:3])
```

**Preview cards are unsigned.** Both helpers validate fields, commit-pinned links and digest syntax. They return the name, description, source, format, digest and `reported_status`. Render text as plain text. Never authorize installation from a preview, even with a `PASS` status. The preview may include more entries than the signed catalog.

## Export verified Skills

The exporter uses `registry.catalog.verify` from a trusted [Lyrito client](https://github.com/SerialNumber9/Lyrito) checkout. Pin a reviewed revision in production. Skip the clone if you already have `../Lyrito`.

```sh
gh repo clone SerialNumber9/Lyrito ../Lyrito
python -m pip install cryptography
```

Run `$env:PYTHONPATH = (Resolve-Path ../Lyrito).Path` in PowerShell or `export PYTHONPATH="$(cd ../Lyrito && pwd)"` in Bash. Keep the downloaded data directory off the Python module search path.

```sh
python Integrations/export.py opencode ../opencode-skills --snapshot ../lyrito-snapshot --state ../lyrito-state.json --skill codebase-exploration
python Integrations/export.py open-design ../open-design-skills --snapshot ../lyrito-snapshot --state ../lyrito-state.json
```

Repeat `--skill` to select exact names or omit it for all eligible Skills. Missing selections, duplicate names and existing destinations stop the export. Both adapters skip plugins and MCP servers.

### OpenCode

**Try one Skill in OpenCode.** Merge this into your project’s `opencode.json`. If `skills.urls` already exists, append the URL.

```json
{ "skills": { "urls": ["https://serialnumber9.github.io/Lyrito-Registry/skill/codebase-exploration/"] } }
```

The hosted catalog works without Python, GitHub CLI or a local export. Restart OpenCode after editing the config. Tested with OpenCode 2.6.7 using the example above, including its reference file and license.

For another Skill, find its `name` in the [index](https://serialnumber9.github.io/Lyrito-Registry/opencode/index.json) and replace `codebase-exploration` in the URL. The full base URL `https://serialnumber9.github.io/Lyrito-Registry/opencode/` may download over a thousand Skills. Start with one.

Pages rebuilds on relevant pushes and daily. It publishes only document-only Skills from the verified export. Scripted Skills, plugins and MCP servers are excluded. You trust the hosted files. OpenCode uses the package digest as a cache version and does not verify Lyrito signatures. Check local caches separately after withdrawals.

To self-host, serve the exported `../opencode-skills` directory over HTTPS, preserving file bytes and relative paths. Use its base URL in [OpenCode](https://opencode.ai/docs/skills/).

### OpenCode + RFC 0.2.0

Serve both formats from one verified snapshot. Use the prerequisites above.

```sh
python Integrations/export.py opencode-dual ../site --snapshot ../lyrito-snapshot --state ../lyrito-state.json --skill codebase-exploration
```

Serve the output at the HTTPS origin root, including the hidden `.well-known` directory. Set OpenCode's `skills.urls` to `["https://example.org/opencode/"]` on your own domain.

- `/opencode/index.json` lists individual files. The package digest serves as OpenCode's cache version. A change to just a reference file also changes that version.
- `/.well-known/agent-skills/index.json` follows the [RFC 0.2.0 index format](https://github.com/cloudflare/agent-skills-discovery-rfc). Single files reuse the native SKILL.md URL. Skills with attachments use a ZIP with SKILL.md at its root. The digest covers the exact download bytes. Index descriptions are capped at 1,024 characters. Source files are unchanged.

Keep existing OpenCode URLs stable during migration. Publish both trees together and preserve file bytes. A cache version alone does not verify downloads.

### Open Design (experimental)

`../open-design-skills/catalog.json` follows the `schemaVersion: 1` proposal in [PR #9745](https://github.com/nexu-io/open-design/pull/9745), limited to 500 entries and 1 MiB. Check compatibility with your target build. This file contains metadata and `github:owner/repo/path@commit` references only. A downstream fetch may include additional files. Verify the file list and bytes again before installation.

## Updates and trust boundaries

- By default the downloader pins every file to one `main` commit. With `--signed-catalog`, only `upstream.json` comes from the last commit that changed `sources.json`, and its digest must match. Policies, withdrawals, quarantine and cards stay at the current commit. Signature checks run during export.
- The exporter validates the source signature, expiry, repository identities and package digests. It verifies the withdrawal and quarantine signatures separately and excludes matching versions. Older clients without script review checks stop on non-document attachments. Hosts still need to restrict runtime permissions.
- Start with a trusted fresh snapshot. Keep `--state` outside the served tree, protect it from modification and reuse it with a single writer. It tracks policy versions, hashes and withdrawals. Rollbacks, conflicting versions and disappearing quarantine entries stop the export.
- Use new directories for each refresh. Switch deployments as a unit after validation, remove withdrawn files and invalidate caches. Static exports do not update automatically. If a refresh fails, check whether the old deployment can still be served. Consumers must trust the host because the generated indexes carry no Lyrito signature.

## Tests

```sh
python -m unittest discover -s Integrations -v
node --test Integrations/test_preview.ts
```

Set `LYRITO_TEST_SNAPSHOT` to the downloaded snapshot directory with `PYTHONPATH` configured as above to also check byte equality, tampering, script review and withdrawals.
