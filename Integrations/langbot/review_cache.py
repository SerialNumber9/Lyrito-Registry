"""In-process cache for the LangBot Skill adapter. No network on preview."""
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
import time

from registry.sdk.policy import verified_tools
from registry.sdk.snapshot import download
from registry.script_review import notice
from registry.tiers import tool_tier


@dataclass(frozen=True)
class Review:
    summary: dict
    files: dict[str, bytes]


def _index(snapshot, state):
    # Use an immutable snapshot per refresh. Expiry must belong to the verified policy.
    policy = snapshot / "sources.json"
    envelope = policy.read_bytes()
    tools = verified_tools(snapshot, state)
    if envelope != policy.read_bytes():
        raise ValueError("Policy changed during verification")
    payload = json.loads(envelope)["payload"]
    expires = json.loads(payload)["expires"]
    if type(expires) is not int or expires <= time.time():
        raise ValueError("Expired source policy")
    rows = {}
    for tool in tools:
        if tool["format_type"] != "skill_md":
            continue
        url = tool["repo_url"]
        digest = tool["provenance"]["sha256"]
        tier = tool_tier(tool)
        if not tier.startswith(("S0-", "S1-", "S2-")):
            continue
        summary = dict(repo_url=url, version_digest=digest, security_tier=tier,
                       policy_expires=expires)
        if review := notice(url, digest):
            summary["script_review"] = {k: review[k] for k in ("scripts", "risk", "permissions")}
        elif not tier.startswith("S0-"):
            continue
        files = {"SKILL.md": tool["manifest_content"], **tool["extra_files"]}
        # A single LangBot card must identify one unambiguous entry point.
        if sum(p.split("/")[-1].casefold() == "skill.md" for p in files) != 1:
            continue
        rows[url] = Review(summary, {k: sha256(v.encode("utf8")).digest() for k, v in files.items()})
    return rows, expires


class ReviewCache:
    """One writer per protected SDK checkpoint. Refresh off the request path."""

    def __init__(self, state: Path, ttl=3600):
        if not math.isfinite(ttl) or ttl <= 0:
            raise ValueError("Expected a positive cache lifetime")
        self.state = Path(state)
        self.ttl = ttl
        self._writer = Lock()
        self._current = None

    def refresh(self, snapshot: Path | None = None):
        with self._writer:
            try:
                if snapshot is None:
                    with TemporaryDirectory() as tmp:
                        root = Path(tmp) / "snapshot"
                        download(root, signed_catalog=True, include_cards=False)
                        rows, expires = _index(root, self.state)
                else:
                    rows, expires = _index(Path(snapshot), self.state)
                self._current = (rows, expires, time.monotonic() + self.ttl)
                return len(rows)
            except Exception:
                self._current = None
                raise

    def find(self, url):
        current = self._current
        if current is None:
            raise LookupError("No verified snapshot")
        rows, expires, deadline = current
        if time.monotonic() >= deadline or time.time() >= expires:
            raise LookupError("Review cache expired")
        return deepcopy(rows.get(url))
