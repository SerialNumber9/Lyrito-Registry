<div align="center">

<img src="https://raw.githubusercontent.com/SerialNumber9/Lyrito/main/web/icon.svg" width="80" alt="">

# Lyrito Registry

### An open catalog of skills, plugins and MCP servers for third-party apps

[简体中文](README.md) · **English**

[Use the catalog](#use-the-catalog) · [Get Lyrito](https://github.com/SerialNumber9/Lyrito/releases/latest) · [Report a tool issue](https://github.com/SerialNumber9/Lyrito-Registry/issues/new/choose) · [Report privately](https://github.com/SerialNumber9/Lyrito-Registry/security/advisories/new) · [Withdrawals](https://serialnumber9.github.io/Lyrito-Registry/)

</div>

This public catalog powers [Lyrito](https://github.com/SerialNumber9/Lyrito). We welcome third-party apps to use it as their own plugin catalog and display Lyrito’s source verification and static security audit results for each listed version.

## Use the catalog

Start with the [integration examples](Integrations/README.en.md) to search extensions in TypeScript or Python, or export verified Skills for OpenCode and the experimental Open Design catalog format.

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
- **Official repository / `official-vendor`** is a provenance-only confidence tag and is **strictly orthogonal to security tiers**. All extensions are graded solely on content and behavior:
  - **Skill**: `S0-VERIFIED-CLEAN` · `S1-SCRIPT-LOW` · `S2-SCRIPT-SENSITIVE` · `S3-WARN-REVIEW` · `S4-BLOCK-REJECT`
  - **MCP**: `M0-REMOTE-HTTPS` · `M1-STDIO-PINNED` · `M2-STDIO-UNPINNED` · `M3-WARN-REVIEW` · `M4-BLOCK-REJECT`
  - **Plugin**: `P0-MANIFEST-DOCS-ONLY` · `P1-PLUGIN-LOW-RUNTIME` · `P2-PLUGIN-SENSITIVE-RUNTIME` · `P3-WARN-REVIEW` · `P4-BLOCK-REJECT`
  - Full specification: [Lyrito Audit Taxonomy](https://github.com/SerialNumber9/Lyrito/blob/main/docs/audit-taxonomy.md).
- **Source unverified** means evidence is missing or inconsistent. These labels rely on the Lyrito catalog and cannot establish individual authorship or guarantee runtime safety. Signature requirements, withdrawals and scans apply independently.

## Security

Static checks cannot guarantee runtime safety. Maintainers append affected SHA-256 digests to [withdrawals.json](withdrawals.json), increment the version and sign [feed.json](public/feed.json) offline. Actions verifies the signature before deploying to Pages. Clients pin the public key. See [SECURITY.md](SECURITY.md).

## Local checks

Clone both repositories side by side. From Lyrito-Registry, run the [PowerShell commands](README.md#本地验证) with Python 3.10+ and OpenSSL 3.

## License

[AGPL-3.0-only](LICENSE) covers the collector. Third-party packages retain their own licenses.

## Publishing a snapshot

Follow the [agent signing and publishing guide](AGENTS.md). The same agent can review a version, sign locally and verify the published commit. User reports of malicious extensions require human review.
