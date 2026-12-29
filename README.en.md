<div align="center">

<img src="https://raw.githubusercontent.com/SerialNumber9/Lyrito/main/web/icon.svg" width="80" alt="">

# Lyrito Registry

### An open catalog of skills, plugins and MCP servers for third-party apps

[简体中文](README.md) · **English**

[Use the catalog](#use-the-catalog) · [Get Lyrito](https://github.com/SerialNumber9/Lyrito/releases/latest) · [Report a tool issue](https://github.com/SerialNumber9/Lyrito-Registry/issues/new/choose) · [Report privately](https://github.com/SerialNumber9/Lyrito-Registry/security/advisories/new) · [Withdrawals](https://serialnumber9.github.io/Lyrito-Registry/)

[Version review reports](https://serialnumber9.github.io/Lyrito-Registry/reports/) · [JSON](https://serialnumber9.github.io/Lyrito-Registry/reports/index.json)

</div>

This public catalog powers [Lyrito](https://github.com/SerialNumber9/Lyrito). We welcome third-party apps to use it as their own plugin catalog and display Lyrito’s source verification and static security audit results for each listed version.

## Use the catalog

Start with [one-command search](Integrations/README.en.md#search-in-one-command) or [batch verification](Integrations/README.en.md#verify-versions) for specific versions of Skills, plugins and MCP configurations. Export examples cover OpenCode and the experimental Open Design format.

Try the install preview · [GitHub MCP](https://serialnumber9.github.io/Lyrito-Registry/mcp-preview/#github) · [Azure MCP](https://serialnumber9.github.io/Lyrito-Registry/mcp-preview/#azure)

For remote MCP endpoints, see [MCPOrigin operator evidence](Integrations/README.en.md#mcporigin). It is separate from the signed configuration review.

Use the [Python and Node.js SDKs](Integrations/README.en.md#install-the-sdk) for verified search and offline checks, or try the local [MCP Skills server](Integrations/mcp_skills.py) for document-only Skills.

Install the [Python SDK](https://pypi.org/project/lyrito-registry/) in a Python 3.10+ virtual environment. Node.js 20+ backends also need the [npm adapter](https://www.npmjs.com/package/@lyrito/registry). It calls the Python verifier, so keep the environment active or pass the interpreter path as `python`.

```sh
python -m pip install lyrito-registry
npm install @lyrito/registry  # Node.js only
```

**Try one Skill in OpenCode.** Merge this into your project’s `opencode.json`. If `skills.urls` already exists, append the URL.

```json
{ "skills": { "urls": ["https://serialnumber9.github.io/Lyrito-Registry/skill/codebase-exploration/"] } }
```

[Choose another Skill or self-host the catalog](Integrations/README.en.md#opencode)

Your app can read the public JSON files directly without installing Lyrito.

1. **List extensions.** Read names, descriptions, sources (`repo_url`), version digests (`version_digest`) and audit results (`security_status`) from [cards.json](https://raw.githubusercontent.com/SerialNumber9/Lyrito-Registry/main/cards.json).
2. **Verify the version.** Cards are previews. Before offering installation or displaying “Passed Lyrito’s static security audit”, verify the signature, expiration and version number in [sources.json](https://raw.githubusercontent.com/SerialNumber9/Lyrito-Registry/main/sources.json). Use that manifest to check the digest of [upstream.json](https://raw.githubusercontent.com/SerialNumber9/Lyrito-Registry/main/upstream.json), the package source and its contents. [Verification example](https://github.com/SerialNumber9/Lyrito/blob/main/registry/catalog.py)
3. **Track changes.** Regularly verify the signed [quarantine list](https://raw.githubusercontent.com/SerialNumber9/Lyrito-Registry/main/quarantine.json) and [withdrawal feed](https://serialnumber9.github.io/Lyrito-Registry/feed.json). Stop distributing affected versions and update their status. [Client implementation](https://github.com/SerialNumber9/Lyrito/blob/main/src-tauri/src/safety.rs)

The audit covers the reviewed files. It does not carry over to newer upstream versions or guarantee how remote services behave at runtime.

## Where to report

- [Tool and catalog issues](https://github.com/SerialNumber9/Lyrito-Registry/issues/new?template=tool.yml) cover broken tools, incorrect metadata, duplicates and listing requests. Include the public source and version digest from the tool card, the agent and steps to reproduce.
- Stop using suspicious tools and [report privately](https://github.com/SerialNumber9/Lyrito-Registry/security/advisories/new). Keep secrets, personal data and undisclosed vulnerabilities out of public issues. Check [advisories](https://github.com/SerialNumber9/Lyrito-Registry/security/advisories) and Settings → Safety checks in Lyrito.
- Desktop, CLI and installer issues belong in [Lyrito](https://github.com/SerialNumber9/Lyrito/issues/new/choose). Report [application vulnerabilities privately](https://github.com/SerialNumber9/Lyrito/security/advisories/new).

## Daily updates

[GitHub Actions](https://github.com/SerialNumber9/Lyrito-Registry/actions/workflows/ingest-registry.yml) runs at 22:00 UTC+0, subject to queue delays. It pins [upstream sources](catalog.py) to commits, checks licenses and files without running tool code, removes duplicates and excludes withdrawn versions. CI produces candidates only. Publication requires local verification and signing.

Each desktop build downloads an offline snapshot. The app checks on startup and caches successful updates for six hours.

## Repository checks & Security Tiers

- **Source checked** means the collector matched GitHub repository and owner IDs. Each entry records a commit, path and content digest. A transfer or replacement stops publication pending review.
- **Official repository** (`official-vendor`) identifies a verified official source. The same review rules apply to every source. Missing or inconsistent evidence means **Source unverified**. Neither label establishes individual authorship or guarantees runtime safety.

### What the review covers

| Type | Review checks | What to show users |
| --- | --- | --- |
| Skill | Compare `SKILL.md` with bundled files and script behavior. Check for requests to read credentials, send data or bypass safeguards. | List the scripts, what they access and where data goes. |
| Plugin | Check the manifest, startup hooks and permissions. Apply the relevant rules to bundled scripts and MCP connections. | Explain what runs automatically and which permissions it needs. |
| MCP | Check the endpoint, headers and tool permissions for HTTPS. For local stdio, inspect the command, arguments and dependency versions. | Identify the remote host or local process. A configuration check cannot predict future server behavior. |

**Skills with scripts require [version-specific review](https://github.com/SerialNumber9/Lyrito/blob/main/docs/source-review.md#skill-脚本审核).** The source URL, package digest and script list must match the review record. A script that only processes user-selected files locally can qualify as low risk. Sensitive access must be disclosed in `SKILL.md`. Reviewers check necessity, data scope, destination and user consent. Undisclosed sensitive access and bundled archives fail review.

When a card includes `script_review`, show “Contains scripts. Use with caution.” alongside `scripts` and `permissions`. Map `risk` values `low` and `sensitive` to “Reviewed · Low risk” and “Reviewed · Sensitive access”. Review does not grant runtime permissions.

### How to read the audit tiers

| Type | 0 | 1 | 2 | 3 | 4 |
| --- | --- | --- | --- | --- | --- |
| Skill | S0 · Docs only, no warnings | S1 · Reviewed low-risk scripts | S2 · Reviewed sensitive access | S3 · Needs review | S4 · Blocked |
| Plugin | P0 · Manifest and docs only | P1 · Low-risk runtime | P2 · Sensitive runtime access | P3 · Needs review | P4 · Blocked |
| MCP | M0 · Remote HTTPS, no warnings | M1 · Pinned local stdio | M2 · Unpinned local stdio | M3 · Needs review | M4 · Blocked |

The [audit index](https://github.com/SerialNumber9/Lyrito/blob/main/docs/audits/SUMMARY_INDEX.md) uses these [tiers](https://github.com/SerialNumber9/Lyrito/blob/main/docs/audit-taxonomy.md) and includes pending and blocked entries. A card’s `security_status` reports the static check result. Before installation, [verify the signed catalog](#use-the-catalog) and the exact files. Require `PASS` and stop if the version needs rechecking, is quarantined or has been withdrawn. An upstream command may fetch a different version or additional dependencies.

## Security

Static checks cannot guarantee runtime safety. Maintainers append affected SHA-256 digests to [withdrawals.json](withdrawals.json), increment the version and sign [feed.json](public/feed.json) offline. Actions verifies the signature before deploying to Pages. Clients pin the public key. See [SECURITY.md](SECURITY.md).

## Local checks

Clone both repositories side by side. From Lyrito-Registry, run the [PowerShell commands](README.md#本地验证) with Python 3.10+ and OpenSSL 3.

## License

[AGPL-3.0-only](LICENSE) covers the collector. Third-party packages retain their own licenses.

## Publishing a snapshot

Follow the [agent signing and publishing guide](AGENTS.md). The same agent can review a version, sign locally and verify the published commit. User reports of malicious extensions require human review.
