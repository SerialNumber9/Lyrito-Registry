"""Match an array of preview identities against a signed snapshot. No installation."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

from tempfile import TemporaryDirectory

from cryptography.exceptions import InvalidSignature

if __package__:
    from .export import verified_tools
    from .preview import FORMATS, SOURCE
    from .snapshot import download
else:
    from export import verified_tools
    from preview import FORMATS, SOURCE
    from snapshot import download


def _key(item):
    if not isinstance(item, dict):
        raise ValueError("Expected a JSON object per request")
    url, digest, kind = (item.get(k) for k in ("repo_url", "version_digest", "format_type"))
    if (not isinstance(url, str) or not SOURCE.fullmatch(url)
            or set(url.split("/")[3:]) & {"", ".", ".."}
            or not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest)
            or kind not in FORMATS):
        raise ValueError("Expected a commit-pinned repo_url, version_digest and format_type")
    return url, digest, kind


def lookup(requests: list[dict], snapshot: Path | None, state: Path) -> list[dict | None]:
    """Return a verified summary or None for each request, preserving input order."""
    if not isinstance(requests, list):
        raise ValueError("Expected a JSON array")
    keys = [_key(item) for item in requests]
    if not keys:
        return []
    from registry.script_review import notice
    from registry.tiers import tool_tier

    if snapshot is None:
        with TemporaryDirectory() as directory:
            root = Path(directory) / "data"
            download(root, signed_catalog=True, include_cards=False)
            tools = verified_tools(root, state)
    else:
        tools = verified_tools(snapshot, state)

    wanted = set(keys)
    found = {}
    for tool in tools:
        url, digest, kind = tool["repo_url"], tool["provenance"]["sha256"], tool["format_type"]
        key = (url, digest, kind)
        if key not in wanted:
            continue
        result = {
            "name": tool["name"], "description": tool["description"],
            "repo_url": url, "version_digest": digest, "format_type": kind,
            "security_tier": tool_tier(tool),
        }
        if kind == "skill_md" and (review := notice(url, digest)):
            result["script_review"] = {k: review[k] for k in ("scripts", "permissions", "risk")}
        found[key] = result
    return [found.get(key) for key in keys]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--state", type=Path, required=True, help="Private persistent checkpoint")
    cli.add_argument("--snapshot", type=Path, help="Use a local snapshot instead of downloading via gh")
    args = cli.parse_args()
    try:
        requests = json.load(sys.stdin.buffer)
        results = lookup(requests, args.snapshot, args.state)
    except InvalidSignature:
        cli.error("Invalid withdrawal or quarantine signature")
    except subprocess.CalledProcessError:
        cli.error("Snapshot download failed. Check gh auth status and connectivity.")
    except ImportError as exc:
        cli.error(f"{exc}. Install cryptography and set PYTHONPATH to a trusted Lyrito checkout.")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        cli.error(f"Lookup failed: {exc}")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
