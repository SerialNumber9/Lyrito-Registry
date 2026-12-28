# LangBot Skill preview and install checks

[简体中文](README.md) · [Integrations](../README.en.md)

Optional Python backend adapter for [LangBot's preview proposal](https://github.com/langbot-app/LangBot/pull/3775). Only marketplace Skills are supported. LangBot does not yet call it.

Use Python 3.10+ and install the SDK from [Lyrito v0.1.18](https://github.com/SerialNumber9/Lyrito/tree/v0.1.18) with `python -m pip install /path/to/Lyrito`. Run from the Registry root. Pin the SDK for its policy, tier and script review modules.

```python
import asyncio
from pathlib import Path
from Integrations.langbot import LangBotSkills, ReviewCache

cache = ReviewCache(Path("/var/lib/langbot/lyrito/checkpoint.json"))
adapter = LangBotSkills(cache)

async def refresh_reviews():
    return await asyncio.to_thread(cache.refresh)

def open_preview(plugin_v4, releases):
    selected = adapter.bind(plugin_v4, releases)
    return selected, adapter.preview(selected)

async def check_download(selected, fresh_plugin_v4, releases, skill_package):
    current = adapter.bind(fresh_plugin_v4, releases)
    return await asyncio.to_thread(adapter.verify_install, selected, current, skill_package)
```

1. Refresh at startup and every 30 minutes outside requests. Default refresh uses authenticated GitHub CLI. For offline use pass an immutable SDK snapshot to `cache.refresh(path)`. Use a protected persistent checkpoint outside the snapshot with one writer. The SDK checks signatures, rollback, quarantine and withdrawals. Failed refresh raises and clears the cache. Log and retry. Reviews expire after one hour or at signed policy expiry, whichever comes first. New withdrawals take effect on refresh.
2. Use server-side PluginV4 data. Map exact `(author, name, latest_version, repository)` tuples to `(GitHub tree URL pinned to commit and Skill path, Lyrito version_digest)` from trusted release evidence. Never infer from names, ZIP hashes or the latest review. Start with `{}` if Space lacks these fields. A root URL alone gives no match. A pinned URL alone allows file comparison after download.
3. Keep selected server-side for this confirmation. Send the preview result to the UI. For `record_match` show a local static review panel with source, digest, tier, expiry and optional script risk and permissions. Render as plain text. No network request per card.
4. Re-read marketplace metadata and check [skill_package before installation](https://github.com/langbot-app/LangBot/blob/c1fd1cb0fd39018640bca4a5a6e20481486d794f/src/langbot/pkg/plugin/connector.py#L2707-L2729). On `changed` or `mismatch`, pause and reopen preview. Only `files_match` confirms the exact file set and individual SHA-256 digests. Install those same bytes without another download. For `no_match`, `unsupported` or `unavailable`, remove old labels and apply local policy. Never grant permissions automatically.

ZIP checks require one SKILL.md at root or under one wrapper, reviewed UTF-8 bytes, conservative paths, stored/deflate compression, at most 512 entries and 10 MiB each for archive and aggregate file size. Keep LangBot's extraction and runtime protections.

Run `python -m unittest discover -s Integrations/langbot/tests -v`. Set `LYRITO_TEST_SNAPSHOT` to a signed SDK snapshot to reconstruct ZIP fixtures and test policy tampering. Space downloads have not been tested.
