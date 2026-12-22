"""Build the public, pinned catalog. Never extract or execute upstream files."""
import hashlib
import io
import json
import re
import subprocess
import tarfile
import urllib.request
from collections import Counter
from pathlib import Path

from registry.dedup import compute_simhash, hamming_distance
from registry.scanner import scan_content, skill_document

ROOT = Path(__file__).resolve().parent
# Reviewed repository ID, owner ID and official organization approval.
PINS = {
    "github/github-mcp-server": (942771284, 9919, True),
    "obsidianmd/obsidian-skills": (1126947080, 65011256, False),
    "anthropics/skills": (1061953414, 76263028, True),
    "mattpocock/skills": (1148788086, 28293365, False),
    "microsoft/skills": (1135891523, 6154722, True),
    "expo/skills": (1106846196, 12504344, False),
    "supabase/agent-skills": (1135501937, 54469796, False),
    "vuejs-ai/skills": (1138832642, 257730754, False),
    "obra/superpowers": (1073224795, 45416, False),
    "exa-labs/exa-mcp-server": (895291604, 77906174, False),
    "Ootto-AI/claude-content-skills": (1269308901, 291998002, False),
    "dembrandt/dembrandt-skills": (1215063486, 247836031, False),
    "tjboudreaux/cc-thinking-skills": (1144007363, 11684, False),
}
SOURCES = tuple(PINS)

PACKAGES = json.loads((ROOT / "packages.json").read_bytes())


def reviewed_package(url, digest):
    return PACKAGES.get(url) == digest


def verify_source(repo, info):
    rid, oid, official = PINS[repo]
    if (info["full_name"] != repo or info["id"] != rid or info["owner"]["id"] != oid
            or info["owner"]["login"] != repo.split("/")[0]
            or official and info["owner"]["type"] != "Organization"
            or info["disabled"] or info["visibility"] != "public"
            or info["fork"] or info["archived"]):
        raise ValueError(f"Review repository identity: {repo}")


BLOCK = re.compile(r"[\0\u202a-\u202e\u2066-\u2069]|(?:github_pat_|ghp_|sk-)[\w-]{24,}|"
                   r"-----BEGIN [\w ]*PRIVATE KEY-----|(?:curl|wget).{0,160}\|\s*(?:ba)?sh\b|"
                   r"ignore (?:all )?(?:prior|previous) instructions|powershell.{0,80}-enc", re.I)


def fetch(repo, revision):
    def api(path):
        return json.loads(subprocess.check_output(["gh", "api", "repos/" + repo + path]))
    info = api("")
    verify_source(repo, info)
    commit = api("/commits/" + revision)
    sha = commit["sha"]
    if sha != revision or not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError(repo)
    with urllib.request.urlopen(f"https://codeload.github.com/{repo}/tar.gz/{sha}", timeout=120) as r:
        data = r.read(128_000_001)
    if len(data) > 128_000_000:
        raise ValueError("Archive too large")
    verify_source(repo, api(""))
    return (sha, commit["commit"]["committer"]["date"], info["stargazers_count"]), io.BytesIO(data)


def safe(text):
    result = scan_content(text, previous_status="PASS")
    return result.status == "PASS" and not result.needs_reverify and not BLOCK.search(text)


def candidate(repo, meta, files, path):
    sha, date, stars = meta
    folder, main = path.rsplit("/", 1)
    slug = folder.split("/")[-1]
    if not re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", slug):
        return
    if main == "mcp.json":
        package = {main: files[path]}
    else:
        package = {k[len(folder)+1:]: v for k, v in files.items() if k.startswith(folder + "/")}
    if not all(v and re.fullmatch(r"[\w-]+(?:/[\w-]+)*/?[\w.-]*\.(?:md|json|yaml|yml|txt)|LICENSE", k)
               and ".." not in k for k, v in package.items()):
        return
    if len(set(k.lower() for k in package)) != len(package) or sum(map(len, package.values())) > 32000:
        return
    if repo == "anthropics/skills":
        if "Apache License" not in package.get("LICENSE.txt", ""):
            return
    else:
        license_text = files.get("LICENSE") or ""
        if "MIT License" not in license_text and "Permission is hereby granted" not in license_text:
            return
        package["LICENSE-upstream.txt"] = license_text
    if main == "SKILL.md" and not all(map(skill_document, package)):
        return
    if not all(map(safe, package.values())):
        return
    body = package.pop(main)
    if main == "SKILL.md":
        front = body.split("\n---", 1)
        if len(front) != 2 or not body.startswith("---") or len(front[1].strip()) < 80:
            return
        name = re.search(r"(?m)^name: *['\"]?([\w-]+)", front[0])
        desc = re.search(r"(?m)^description: *(.+(?:\n +.+)*)", front[0])
        if not name or name[1] != slug or not desc:
            return
        description = " ".join(desc[1].strip(" >|-'\"").split())
        fmt = "skill_md"
    elif main == "plugin.json":
        obj = json.loads(body)
        if repo != "github/github-mcp-server" or folder != "agent-plugin" or set(obj) - {
            "$schema", "name", "description", "author", "homepage", "repository",
            "license", "keywords", "version"
        }:
            return
        name, description, fmt = (None, obj["name"]), obj["description"], "agent_plugin_v1"
    else:
        servers = json.loads(body)["mcpServers"]
        if not servers:
            return
        name, description, fmt = (None, next(iter(servers))), ", ".join(servers), "mcp_json"
    if main != "SKILL.md":
        config = json.loads(body if main == "mcp.json" else package["mcp.json"])
        servers = config["mcpServers"]
        if len(servers) != 1 or set(config) - {"$schema", "mcpServers"}:
            return
        server = next(iter(servers.values()))
        if server not in ({"type":"streamable-http","url":"https://api.githubcopilot.com/mcp/"},
                          {"type":"streamable-http","url":"https://mcp.management.azure.com",
                           "headers":{"x-mcp-toolset":"CostManagement"}}):
            return
        if main == "mcp.json":
            description = server["url"] + " " + server.get("headers", {}).get("x-mcp-toolset", "")
    if not description.strip():
        return
    category = next((cat for cat, pattern in [
        ("design", "design|frontend|canvas"), ("write", "markdown|document|writing|obsidian"),
        ("analyze", "data|sql|cost|analytics"), ("ship", "git|deploy|azure")
    ] if re.search(pattern, slug)), "automate")
    return dict(repo_url=f"https://github.com/{repo}/tree/{sha}/{folder}", name=name[1],
                description=description.strip(), category=category, format_type=fmt,
                manifest_content=body, extra_files=package, last_commit_at=date,
                github_stars=stars, has_license=True)


def collect(repo):
    prefix = f"https://github.com/{repo}/tree/"
    for revision in sorted({url[len(prefix):].split("/")[0] for url in PACKAGES if url.startswith(prefix)}):
        if not re.fullmatch("[0-9a-f]{40}", revision):
            raise ValueError(repo)
        yield from collect_revision(repo, revision)


def collect_revision(repo, revision):
    meta, stream = fetch(repo, revision)
    files = {}
    with tarfile.open(fileobj=stream, mode="r|gz") as archive:
        total = 0
        for m in archive:
            total += m.size
            if total > 600_000_000:
                raise ValueError("Expanded archive too large")
            if m.isdir():
                continue
            path = m.name.split("/", 1)[1]
            if path in files:
                raise ValueError("Duplicate path")
            files[path] = None
            if m.isfile() and m.size <= 64000:
                try:
                    files[path] = archive.extractfile(m).read().decode("utf8")
                except UnicodeError:
                    pass
    for path in sorted(files, key=lambda path: (not path.endswith("/plugin.json"), path)):
        if not (path.endswith("/SKILL.md") and "/skills/" in "/" + path
                or path == "agent-plugin/plugin.json" or path.startswith(".github/plugins/") and path.endswith("/mcp.json")):
            continue
        try:
            yield candidate(repo, meta, files, path)
        except (ValueError, TypeError, KeyError, AttributeError, IndexError):
            yield None


def revoked_versions():
    return set(json.loads((ROOT / "withdrawals.json").read_bytes())["revoked"])


def build():
    revoked = revoked_versions()
    tools, cards, seen, hashes = [], [], set(), []
    counts = Counter()
    for repo in SOURCES:
        for tool in collect(repo):
            if not tool:
                counts["excluded"] += 1
                continue
            body = tool["manifest_content"]
            combined = body + "".join(f"\n--- FILE: {k} ---\n{v}" for k,v in sorted(tool["extra_files"].items()))
            if not safe(combined):
                counts["excluded"] += 1
                continue
            digest = hashlib.sha256(combined.encode()).hexdigest()
            slug = tool["repo_url"].split("/")[-1]
            if not reviewed_package(tool["repo_url"], digest):
                counts["excluded"] += 1
                continue
            keys = {slug, tool["name"].lower(), digest, hashlib.sha256(body.encode()).hexdigest()}
            fingerprint = compute_simhash(body)
            if digest in revoked or keys & seen or any(hamming_distance(fingerprint, h) <= 6 for h in hashes):
                counts["duplicate"] += 1
                continue
            seen.update(keys)
            hashes.append(fingerprint)
            rid, oid, official = PINS[repo]
            tool["provenance"] = dict(repository_id=rid, owner_id=oid, official=official,
                                      url=tool["repo_url"], sha256=digest)
            tools.append(tool)
            counts[tool["format_type"]] += 1
            card = {k:v for k,v in tool.items() if k not in ("manifest_content","extra_files")}
            author = json.loads(body)["author"]["name"] if tool["format_type"] == "agent_plugin_v1" else None
            cards.append(dict(card, slug=slug, publisher=repo.split("/")[0], author=author,
                              security_status="PASS", version_digest=digest))
    print(counts)
    if len(tools) != len(PACKAGES) or {t["repo_url"] for t in tools} != set(PACKAGES):
        raise ValueError(f"Missing reviewed packages: {set(PACKAGES) - {t['repo_url'] for t in tools}}")
    if not all(counts[k] for k in ("skill_md","agent_plugin_v1","mcp_json")):
        raise ValueError("Incomplete catalog")
    data = json.dumps(tools, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if len(data.encode()) > 12_000_000:
        raise ValueError("Catalog exceeds client limit")
    (ROOT/"upstream.json").write_bytes(data.encode())
    (ROOT/"cards.json").write_bytes((json.dumps(cards, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode())


if __name__ == "__main__":
    build()
