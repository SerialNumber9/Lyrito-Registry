# Stage Skill approvals for Eclipse AI Registry

[简体中文](README.md) · [Integration guide](../README.en.md)

Lyrito maintainers can stage explicitly selected Skill revisions locally. This tool does not register an organization, publish approvals or follow updates. Plugins, MCP servers, repository-root Skills and revocations are outside this adapter's scope.

## Generate a draft

Run from the Lyrito-Registry root with Python 3.10+, a trusted sibling Lyrito client checkout and the local GitHub CLI signed in as `SerialNumber9`. Create `../selection.json` and replace every placeholder. Copy `repo_url` and `provenance.sha256` from the signed catalog for each reviewed revision. Enter the actual approval date, which cannot be in the future.

```json
[
  {
    "repo_url": "https://github.com/owner/repo/tree/<40-hex-commit>/skills/demo",
    "sha256": "<64-hex-Lyrito-provenance-sha256>",
    "date": "YYYY-MM-DD"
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

1. The adapter reuses [signature and withdrawal checks](../export.py), compares owner and repository IDs, and verifies the complete file set and individual Git blobs at the pinned commit. Hidden paths, symlinks, submodules and truncated trees stop the entire batch. A license added by Lyrito from outside the source directory is excluded.
2. Only `organization/` contains files for the organization repository, namely `organization.json` and `skills/*.json`. Keep `evidence.json` local. It records the Lyrito digest and expected Eclipse hash (first 12 hex digits of SHA-256 over sorted relative paths, each followed by its raw file bytes). The [approval schema](https://github.com/eclipsefdn-ai-registry/ai-registry-core/blob/75ddba11fbab5c147d3fd5ff4070457a7639e57f/schemas/skill-approval.schema.json) excludes extra hash and report fields.
3. After organization approval, check existing IDs, sources and approvals. Merge the contents of `organization/` into a working branch of the organization repository, run Eclipse's `npm run validate:local` and review the diff before a separate submission. Check the resulting feed's attribution, commit and `contentHash` after publication. Existing approvals need separate withdrawal handling.

Run offline tests with `python -B -m unittest discover -s Integrations/eclipse-ai-registry`.
