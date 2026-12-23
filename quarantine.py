"""Separate, digest-only suspension channel. Never run extension code."""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

DOMAIN = b"lyrito-quarantine-v1\n"
REASONS = {"content", "identity", "remote", "advisory"}


def read(path):
    return json.loads(Path(path).read_bytes())


def content_bad(tool):
    from catalog import safe
    body = tool["manifest_content"] + "".join(
        f"\n--- FILE: {k} ---\n{v}" for k, v in sorted(tool["extra_files"].items()))
    return hashlib.sha256(body.encode()).hexdigest() != tool["provenance"]["sha256"] or not safe(body)


def api(repo, suffix=""):
    for attempt in range(2):
        try:
            return json.loads(subprocess.check_output(
                ["gh", "api", "repos/" + repo + suffix], timeout=20))
        except subprocess.SubprocessError:
            if attempt:
                raise


def spot_check(packages, flags, gaps):
    from secrets import choice
    from catalog import collect_revision
    url = choice(sorted(packages))
    digest = packages[url]
    parts = url.split("/")
    try:
        tool, = [t for t in collect_revision("/".join(parts[3:5]), parts[6])
                 if t and t["repo_url"] == url]
        if content_bad(dict(tool, provenance={"sha256": digest})):
            flags[digest] = "content"
    except Exception as exc:
        print("Archive recheck incomplete:", type(exc).__name__)
        gaps.append(digest)
    return digest


def scan():
    from catalog import verify_source
    policy = json.loads(read("sources.json")["payload"])
    PACKAGES, PINS = policy["packages"], policy["repositories"]
    from monitor import check
    flags, gaps, observations = {}, [], {}
    groups, remotes = {}, {}
    for tool in read("upstream.json"):
        url = tool["repo_url"]
        repo = "/".join(url.split("/")[3:5])
        digest = PACKAGES[url]
        if repo not in PINS:
            raise ValueError("Unknown repository")
        groups.setdefault(repo, set()).add(digest)
        if digest != tool["provenance"]["sha256"] or content_bad(tool):
            flags[digest] = "content"
        elif tool["format_type"] in ("mcp_json", "agent_plugin_v1"):
            remotes[digest] = tool
    if set().union(*groups.values()) != set(PACKAGES.values()):
        raise ValueError("Incomplete catalog")
    for repo, hashes in groups.items():
        try:
            info = api(repo)
            try:
                verify_source(repo, info, PINS)
            except ValueError:
                flags.update(dict.fromkeys(hashes, "identity"))
        except (KeyError, ValueError, subprocess.SubprocessError):
            gaps.extend(hashes)
        try:
            notices = api(repo, "/security-advisories?state=published&per_page=100")
            if len(notices) == 100:
                gaps.extend(hashes)
            for item in notices:
                if item["severity"] in ("critical", "high") and item["state"] == "published":
                    matches = hashes.intersection(re.findall(
                        r"\b[a-f0-9]{64}\b", item.get("description") or ""))
                    observations[item["ghsa_id"]] = [repo, sorted(matches)]
                    flags.update(dict.fromkeys(matches, "advisory"))
        except (KeyError, ValueError, subprocess.SubprocessError):
            gaps.extend(hashes)
    baselines = read("mcp-baselines.json")
    mcp = {}
    jobs = {}
    for digest, tool in remotes.items():
        if digest in flags:
            continue
        raw = tool["manifest_content"] if tool["format_type"] == "mcp_json" else tool["extra_files"].get("mcp.json")
        # Catalog admits exactly one server per version. Never silently check a subset.
        try:
            server, = json.loads(raw)["mcpServers"].values()
        except (KeyError, ValueError, TypeError, AttributeError):
            gaps.append(digest)
            continue
        jobs[digest] = server

    def review(digest):
        return check(jobs[digest], {"baseline": baselines.get(digest)})

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(review, jobs))
    for digest, result in zip(jobs, results):
        observations[digest] = result
        mcp[digest] = {k: result[k] for k in ("status", "checked")}
        if result["status"] == "changed" and baselines.get(digest):
            flags[digest] = "remote"
        elif result["status"] != "stable":
            gaps.append(digest)
    sampled = spot_check(PACKAGES, flags, gaps)
    return dict(sampled=sampled, flags=flags, gaps=sorted(set(gaps)), observations=observations, mcp=mcp)


def sign_status(rows, allowed, key):
    from datetime import datetime
    for digest, row in rows.items():
        if (digest not in allowed or set(row) != {"status", "checked"}
                or row["status"] not in ("stable", "changed", "pending", "login", "unavailable")
                or not datetime.fromisoformat(row["checked"]).tzinfo):
            raise ValueError("Invalid MCP status")
    payload = json.dumps(rows, sort_keys=True)
    return dict(payload=payload, signature=key.sign(b"lyrito-mcp-status-v1\n" + payload.encode()).hex())


def update(old, report, allowed, release, key):
    version, paused = 0, {}
    if old:
        key.public_key().verify(bytes.fromhex(old["signature"]), DOMAIN + old["payload"].encode())
        data = json.loads(old["payload"])
        version, paused = data["version"], data["quarantine"]
    flags = report["flags"]
    if any(d not in allowed or not re.fullmatch("[a-f0-9]{64}", d)
           or reason not in REASONS for d, reason in flags.items()):
        raise ValueError("Invalid suspension")
    if release:
        raise ValueError("Automatic signing cannot restore a digest")
    if old and paused == paused | flags:
        return old
    payload = json.dumps(dict(version=version+1, quarantine=paused | flags), sort_keys=True)
    return dict(payload=payload, signature=key.sign(DOMAIN + payload.encode()).hex())


if __name__ == "__main__":
    if sys.argv[1] == "scan":
        report = scan()
        if report["gaps"]:
            print("::warning::Incomplete checks. See report.json for details.")
        print(len(report["flags"]), "flagged,", len(report["gaps"]), "incomplete")
        Path("report.json").write_text(json.dumps(report))
    elif sys.argv[1] == "sign":
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(os.environ["QUARANTINE_SEED"]))
        if key.public_key().public_bytes_raw().hex() != Path("quarantine.pub").read_text().strip():
            raise ValueError("Wrong key")
        path = Path("quarantine.json")
        result = update(read(path), read("incoming/report.json"),
                        set(read("packages.json").values()), None, key)
        path.write_text(json.dumps(result) + "\n")
        status = sign_status(read("incoming/report.json")["mcp"], set(read("packages.json").values()), key)
        Path("mcp-status.json").write_text(json.dumps(status) + "\n")
