"""Read untrusted Lyrito cards for display. Never use these to authorize installs."""
import argparse
import json
from pathlib import Path
import re
import subprocess

FORMATS = ("skill_md", "agent_plugin_v1", "mcp_json")
SOURCE = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/tree/[a-f0-9]{40}/[\w./-]+", re.ASCII)


def parse_cards(data: object, kind: str | None = None, query: str = "") -> list[dict]:
    if not isinstance(data, list) or (kind is not None and kind not in FORMATS):
        raise ValueError("Expected a cards array and a supported format")
    results = []
    for i, item in enumerate(data):
        fields = ("name", "description", "repo_url", "format_type", "version_digest", "security_status")
        if not isinstance(item, dict) or any(
            not isinstance(item.get(k), str) or not item[k].strip() for k in fields
        ):
            raise ValueError(f"Missing card data at index {i}")
        url = item["repo_url"]
        if (not SOURCE.fullmatch(url) or set(url.split("/")[3:]) & {"", ".", ".."}
                or not re.fullmatch("[a-f0-9]{64}", item["version_digest"])
                or item["format_type"] not in FORMATS
                or item["security_status"] not in ("PASS", "WARN", "BLOCK")):
            raise ValueError(f"Invalid card at index {i}")
        if kind and item["format_type"] != kind:
            continue
        if query.lower() not in (item["name"] + " " + item["description"]).lower():
            continue
        results.append({**{k: item[k] for k in fields[:-1]}, "reported_status": item["security_status"]})
    return results


def fetch_cards():
    """Read just the unsigned preview with the local GitHub CLI."""
    return json.loads(subprocess.check_output([
        "gh", "api", "--hostname", "github.com",
        "repos/SerialNumber9/Lyrito-Registry/contents/cards.json?ref=main",
        "-H", "Accept: application/vnd.github.raw+json",
    ]))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument("cards", nargs="?", type=Path)
    source.add_argument("--live", action="store_true", help="Fetch only cards.json via gh")
    cli.add_argument("--format", choices=FORMATS)
    cli.add_argument("--query", default="")
    args = cli.parse_args()
    data = fetch_cards() if args.live else json.loads(args.cards.read_bytes())
    print(json.dumps(parse_cards(data, args.format, args.query), indent=2))
