"""Separate, digest-only suspension channel. Never run extension code."""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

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


def scan():
    from catalog import verify_source, PACKAGES, PINS
    from monitor import check
    flags, gaps, observations = {}, [], {}
    groups = {}
    for tool in read("upstream.json"):
        url = tool["repo_url"]
        repo = "/".join(url.split("/")[3:5])
        digest = PACKAGES[url]
        if repo not in PINS:
            raise ValueError("Unknown repository")
        groups.setdefault(repo, set()).add(digest)
        if digest != tool["provenance"]["sha256"] or content_bad(tool):
            flags[digest] = "content"
    if set().union(*groups.values()) != set(PACKAGES.values()):
        raise ValueError("Incomplete catalog")
    for repo, hashes in groups.items():
        try:
            info = api(repo)
            try:
                verify_source(repo, info)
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
    for name, rule in read("app/registry/mcp.json").items():
        digest = rule["source"]["sha256"]
        if digest not in PACKAGES.values():
            continue
        server = json.loads(rule["files"]["mcp.json"])["mcpServers"][name]
        baseline = read("mcp-baselines.json").get(digest)
        result = check(server, {"baseline": baseline})
        observations[name] = result
        if result["status"] == "changed" and baseline:
            flags.setdefault(digest, "remote")
        elif result["status"] != "stable":
            gaps.append(digest)
    return dict(flags=flags, gaps=sorted(set(gaps)), observations=observations)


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
        if release not in allowed or release in flags or release in report["gaps"]:
            raise ValueError("Release requires a clean scan")
        paused.pop(release)
    elif old and paused == paused | flags:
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
        result = update(read(path) if path.exists() else None, read("report.json"),
                        set(read("packages.json").values()), os.getenv("RELEASE_DIGEST"), key)
        path.write_text(json.dumps(result) + "\n")
