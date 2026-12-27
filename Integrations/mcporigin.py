"""Optional, unsigned endpoint attribution for the public verified catalog."""
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
import json
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import build_opener, HTTPRedirectHandler, Request

# Only these reviewed public addresses may leave the build. Never send headers,
# arbitrary paths, local runtime settings or user-provided URLs to the lookup API.
PUBLIC_ENDPOINTS = frozenset({
    "https://api.githubcopilot.com/mcp/",
    "https://mcp.management.azure.com",
})
API = "https://mcporigin.dev/v0/lookup?url="
ORIGIN = "dev.mcporigin/origin"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(url):
    if url not in PUBLIC_ENDPOINTS:
        raise ValueError("Endpoint not approved for public lookup")
    request = Request(API + quote(url, safe=""), headers={
        "User-Agent": "Lyrito-Registry/1.0", "Accept": "application/json"})
    try:
        with build_opener(NoRedirect).open(request, timeout=6) as response:
            if response.status != 200 or response.headers.get_content_type() != "application/json":
                raise ValueError("Unexpected response")
            raw = response.read(1_048_577)
            if len(raw) > 1_048_576:
                raise ValueError("Oversized response")
            return json.loads(raw)
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def evidence(url, data, now):
    if data is None:
        return {"status": "not_found"}
    info = data["info"]
    if info["schemaVersion"] != 3 or info["license"] != "CC0-1.0":
        raise ValueError("Unsupported feed")
    age = now - timestamp(info["generatedAt"])
    if not timedelta(minutes=-5) <= age <= timedelta(days=3):
        return {"status": "stale"}
    # The top-level URL is normalized (even a trailing slash can disappear).
    # Never pick the best tier across several registry identities.
    if data["total"] != 1 or len(data["matches"]) != 1 or len(data["servers"]) != 1:
        return {"status": "ambiguous"}
    match, = data["matches"]
    item, = data["servers"]
    server = item["server"]
    origin = item["_meta"][ORIGIN]
    index = match["index"]
    if (match["match"] != "exact" or type(index) is not int or index < 0
            or origin["schemaVersion"] != 3 or origin["version"] != server["version"]
            or not match["name"] == origin["name"] == server["name"]
            or server["remotes"][index]["url"] != url):
        return {"status": "no_exact_match"}
    remote, = [r for r in origin["remotes"] if r["index"] == index]
    if remote["url"] != url or remote["urlUnchanged"] is not True:
        return {"status": "no_exact_match"}
    tier = remote["tier"]
    if tier not in {"first-party", "third-party", "warning", "unconfirmed"}:
        raise ValueError("Unknown tier")
    result = dict(status="matched", tier=tier, registryName=server["name"],
                  generatedAt=info["generatedAt"])
    if tier in {"first-party", "third-party"}:
        age = now - timestamp(remote["readAt"])
        if not timedelta(minutes=-5) <= age <= timedelta(days=7):
            return {"status": "stale"}
        result["readAt"] = remote["readAt"]
        name = remote.get("relativeTo", {}).get("name")
        if isinstance(name, str) and 0 < len(name) <= 128:
            result["relativeTo"] = name
    return result


def build(tools, lookup=fetch, now=None):
    now = now or datetime.now(timezone.utc)
    rows, cache = [], {}
    for tool in tools:
        if tool["format_type"] == "mcp_json":
            raw = tool["manifest_content"]
        elif tool["format_type"] == "agent_plugin_v1":
            raw = tool["extra_files"].get("mcp.json")
        else:
            continue
        if not raw:
            continue
        for key, config in json.loads(raw)["mcpServers"].items():
            if config.get("type", "http") not in ("streamable-http", "http", "sse") or "command" in config:
                continue
            url = config.get("url")
            if url not in PUBLIC_ENDPOINTS:
                continue
            if url not in cache:
                try:
                    cache[url] = evidence(url, lookup(url), now)
                except (HTTPException, OSError, ValueError, KeyError, IndexError,
                        TypeError, AttributeError, RecursionError):
                    cache[url] = {"status": "unavailable"}
            rows.append(dict(package=tool["name"], sha256=tool["provenance"]["sha256"],
                             server=key, url=url, evidence=cache[url]))
    return dict(schemaVersion=1, source="https://mcporigin.dev/", license="CC0-1.0",
                builtAt=now.isoformat(), entries=rows)


if __name__ == "__main__":
    from registry.sdk.policy import verified_tools

    report = build(verified_tools(Path("."), Path(sys.argv[1])))
    Path(sys.argv[2]).write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    for row in report["entries"]:
        print(row["package"], row["evidence"]["status"])
