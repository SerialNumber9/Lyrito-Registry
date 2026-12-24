# Integrate Lyrito Registry

[简体中文](README.md) · [Registry overview](../README.en.md)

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

## Verify versions

[lookup.py](lookup.py) reads a JSON array on stdin and returns one result per item, in order. Use it as a backend step from any language. Both lookup and export need a trusted [Lyrito checkout](https://github.com/SerialNumber9/Lyrito) for the verifier and script reviews. Skip cloning if already present. Pin a reviewed client revision in production.

```sh
gh repo clone SerialNumber9/Lyrito ../Lyrito
python -m pip install cryptography
```

Run `$env:PYTHONPATH = (Resolve-Path ../Lyrito).Path` in PowerShell or `export PYTHONPATH="$(cd ../Lyrito && pwd)"` in Bash. Keep the downloaded data directory off the Python module search path.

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
from Integrations.lookup import lookup
from Integrations.preview import parse_cards

cards = parse_cards(json.loads(Path("cards.json").read_bytes()), query="github")
results = lookup(cards, None, Path("../lookup-state.json"))
print(results[:3])
```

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
node --test Integrations/test_preview.ts
```

Set `LYRITO_TEST_SNAPSHOT` to the downloaded snapshot directory with `PYTHONPATH` configured as above to also check byte equality, tampering, script review and withdrawals.
