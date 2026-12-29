# Integrate Lyrito Registry

[简体中文](README.md) · [Registry overview](../README.en.md)

[LangBot Skill preview and ZIP verification](langbot/README.en.md)

## Search in one command

From the Registry root, pick **one** runtime. No SDK, login or network is needed for a local preview.

```sh
python Integrations/preview.py cards.json --query github --format agent_plugin_v1
node Integrations/preview.ts cards.json --query github --format agent_plugin_v1
```

Use Python 3.10+ or Node.js 24.2+. Replace `cards.json` with `--live` to fetch only the current preview with authenticated GitHub CLI. To embed search, copy [preview.ts](preview.ts) or [preview.py](preview.py). Load once per refresh and filter locally. Omit the format to search all entries, or select `skill_md`, `agent_plugin_v1` or `mcp_json`.

```ts
import { fetchCards, parseCards } from "./Integrations/preview.ts";
const cards = await fetchCards(); // Node + gh
console.log(parseCards(cards, undefined, "github").slice(0, 3));
```

```python
from Integrations.preview import fetch_cards, parse_cards
cards = fetch_cards()  # gh
print(parse_cards(cards, query="github")[:3])
```

Already have a JSON array? Pass it directly to the parser. **Cards are unsigned.** Render names and descriptions as plain text. Even a `reported_status` of `PASS` cannot authorize an install.

## Install the SDK

Install the [Python SDK](https://pypi.org/project/lyrito-registry/) in a Python 3.10+ virtual environment. Node.js 20+ backends also need the [npm adapter](https://www.npmjs.com/package/@lyrito/registry). It calls the Python verifier, so keep the environment active or pass the interpreter path as `python`.

```sh
python -m pip install lyrito-registry
npm install @lyrito/registry  # Node.js only
```

From source, run `python -m pip install ../Lyrito` and optionally `npm install ./Integrations` from the Registry root with a trusted [Lyrito](https://github.com/SerialNumber9/Lyrito) checkout alongside it. Live requests require authenticated `gh`.

```python
from pathlib import Path
from registry.sdk import search, lookup

state = Path("./private/lyrito.json")
rows = search("github", state=state)
print(rows[:3])
```

```js
import { search, lookup } from "@lyrito/registry";
const options = { state: "./private/lyrito.json" };
const rows = await search("github", options);
console.log(rows.slice(0, 3));
```

For offline use, run `lyrito-snapshot ../snapshot --signed-catalog` once online. Pass `snapshot=Path("../snapshot")` in Python or add `snapshot: "../snapshot"` to the Node options. Use `lookup(rows, state=state)` or `await lookup(rows, options)` to recheck saved identities on refresh. The installed `lyrito-lookup` accepts the same flags as the script below.

## Verify versions

Read a JSON array from stdin and return one result per request in the original order.

For a live lookup, run either pipeline with authenticated `gh`. The lookup fetches signed data once per batch. To reuse a local snapshot, append `--snapshot ../lyrito-snapshot` to the lookup command.

```sh
node Integrations/preview.ts cards.json --query github --format agent_plugin_v1 | python Integrations/lookup.py --state ../lookup-state.json
python Integrations/preview.py cards.json --query github --format agent_plugin_v1 | python Integrations/lookup.py --state ../lookup-state.json
```

| Result | How to handle it |
| --- | --- |
| Object | Exact match on commit-pinned `repo_url`, `version_digest` and `format_type`. Use the returned name, description, identity and client-derived `security_tier`. Show `script_review` permissions and risk when present. |
| `null` | No eligible match, possibly changed, withdrawn or quarantined. Clear previous badges. Never fall back to matching by name. |
| Nonzero exit | Invalid input, failed download or verification error. Discard output and report verification unavailable. |

Only the three identity fields are required. The verifier ignores other input fields. Match the actual files before installation. A matching record does not validate a remote service or imply runtime permission. Keep one protected, persistent state file per writer outside the snapshot. Refresh regularly to pick up withdrawals.

In Python, pass a local snapshot path or use None to fetch via gh.

```python
import json
from pathlib import Path
from registry.sdk import lookup
from Integrations.preview import parse_cards

cards = parse_cards(json.loads(Path("cards.json").read_bytes()), query="github")
results = lookup(cards, state=Path("../lookup-state.json"))
print(results[:3])
```

## MCP Skills (SEP-2640)

[Server](mcp_skills.py) · [Client smoke test](check_mcp.py) · [Tests](test_mcp_skills.py)

From the Registry root, use Python 3.11+ with the SDK installed and authenticated gh for live requests.

```sh
python -m pip install "mcp[skills]==2.4.1" cryptography PyYAML
python Integrations/mcp_skills.py --http --state ../lyrito-mcp-state.json
# In another terminal in the same environment
python Integrations/check_mcp.py
```

This starts a local, unauthenticated test endpoint at `http://127.0.0.1:8000/mcp`. Do not expose it publicly. Omit `--http` for stdio. Use absolute paths in client configs. Repeat `--skill NAME` to restrict the list. Missing or withdrawn names disappear. Use `--root ../lyrito-snapshot` to read an existing signed snapshot instead of downloading. Set `LYRITO_TEST_SNAPSHOT` to that path to enable the stdio test.

The provisional SDK extension serves discovery, lookup, directory and resource reads. No installation or execution. Only compatible document-only Skills are exposed. A script excludes the whole package. The package digest in each URI prevents old links from serving a new revision. Check individual resource digests with the SDK. The source and package digest in `_meta` describe server-side verification, not independent proof for a remote client.

On first access and after `--refresh-seconds` (default 3600), one request rebuilds the catalog while others wait. Signed policy, withdrawals and quarantine are rechecked before serving. A failed refresh fails the request and the next request retries. Updates are invisible until refresh. Re-list to see changes. Protect and reuse a private checkpoint per single writer. The server does not invalidate client caches or enforce per-user authorization.

## Export verified Skills

Download into a new directory first. Use a separate checkpoint for each independent export job.

```sh
python Integrations/snapshot.py ../lyrito-snapshot --signed-catalog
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

- By default the downloader pins every file to one `main` commit. With `--signed-catalog`, only `upstream.json` comes from the last commit that changed `sources.json`, and its digest must match. Policies, withdrawals, quarantine and cards stay at the current commit. Signature checks run during lookup or export.
- The exporter validates the source signature, expiry, repository identities and package digests. It verifies the withdrawal and quarantine signatures separately and excludes matching versions. Older clients without script review checks stop on non-document attachments. Hosts still need to restrict runtime permissions.
- Start with a trusted fresh snapshot. Keep `--state` outside the served tree, protect it from modification and reuse it with a single writer. It tracks policy versions, hashes and withdrawals. Rollbacks, conflicting versions and disappearing quarantine entries stop the export.
- Use new directories for each refresh. Switch deployments as a unit after validation, remove withdrawn files and invalidate caches. Static exports do not update automatically. If a refresh fails, check whether the old deployment can still be served. Consumers must trust the host because the generated indexes carry no Lyrito signature.

Lyrito maintainers can [stage version-specific Skill, Plugin and MCP configuration approvals for Eclipse AI Registry](eclipse-ai-registry/README.en.md) locally.

## Tests

```sh
python -m unittest discover -s Integrations -v
node --test Integrations/test_preview.ts Integrations/test_sdk.mjs
```

Set `LYRITO_TEST_SNAPSHOT` to the downloaded snapshot directory with the SDK installed to also check byte equality, tampering, script review and withdrawals.

## MCPOrigin

Try the install preview · [GitHub MCP](https://serialnumber9.github.io/Lyrito-Registry/mcp-preview/#github) · [Azure MCP](https://serialnumber9.github.io/Lyrito-Registry/mcp-preview/#azure)

The demo reads same-site version reports and the latest operator snapshot. GitHub uses the configuration bundled in a plugin. Azure uses a standalone configuration. Select **Simulate URL change** to see both claims cleared. Observed uses `readAt`, while Feed generated uses `generatedAt`. A 404 means no data. The preview never installs or connects to either server.

The Pages build writes an optional, **unsigned** `mcp-origin.json` next to the signed feed. It queries [MCPOrigin](https://mcporigin.dev/docs/) (CC0-1.0) once per allowlisted public URL in verified MCP configurations and bundled plugin `mcp.json` files. It never forwards configured headers, credentials or local settings. New endpoints need an explicit entry in `PUBLIC_ENDPOINTS`.

Join `entries` to the current verified package by `sha256`, `server` and literal `url`. Clear the label on edits. Only show a tier for `evidence.status == "matched"`. Show `relativeTo` as the reference organisation, not necessarily the operator. Preserve warnings. Hide attribution on missing, ambiguous or failed lookups. Discard reports older than 72 hours. The builder rejects feed data older than 72 hours and first/third-party readings older than 7 days. Never use attribution for approvals, credentials or runtime trust. Different headers can share a URL result but require independent configuration reviews.

Run from the registry root with the same Python environment as the Pages workflow:

```sh
python Integrations/mcporigin.py .pages-state.json mcp-origin.json
```
