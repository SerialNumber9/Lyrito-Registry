"""Stage manually selected Lyrito approvals for Eclipse AI Registry."""
import argparse
from datetime import date
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from export import safe_path, verified_tools
from report_link import report_url

ORGANIZATION = {
    "id": "lyrito",
    "name": "Lyrito Registry",
    "description": "Lyrito Registry publishes version-specific static security reviews of AI agent skills, plugins and MCP server configurations.",
    "website": "https://github.com/SerialNumber9/Lyrito-Registry",
}
PIN = re.compile(r"https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9_.-]+)/tree/([a-f0-9]{40})/(.+)")


def api(endpoint):
    return json.loads(subprocess.check_output(["gh", "api", "--hostname", "github.com", endpoint]))


class GitHub:
    def __init__(self):
        if api("user")["login"] != "SerialNumber9":
            raise ValueError("Expected the local gh account SerialNumber9")

    @lru_cache(maxsize=32)
    def repository(self, slug):
        return api(f"repos/{slug}")

    @lru_cache(maxsize=8)
    def tree(self, slug, commit):
        return api(f"repos/{slug}/git/trees/{commit}?recursive=1")


def visible_path(path):
    if any(part.startswith(".") for part in safe_path(path).split("/")):
        raise ValueError(f"Hidden path outside Eclipse hash coverage: {path}")
    return path


def git_blob(data):
    header = b"blob " + str(len(data)).encode("ascii") + b"\0"
    return hashlib.sha1(header + data).hexdigest()


def content_hash(tool, path, tree):
    """Verify raw Git blobs first, then reproduce Eclipse's Linux directory hash."""
    if tree["truncated"] is not False:
        raise ValueError("Incomplete Git tree")
    prefix = path + "/"
    expected = {}
    for entry in tree["tree"]:
        if not entry["path"].startswith(prefix):
            continue
        relative = visible_path(entry["path"][len(prefix):])
        if entry["type"] == "tree" and entry["mode"] == "040000":
            continue
        if (entry["type"] != "blob" or entry["mode"] not in ("100644", "100755")
                or relative in expected):
            raise ValueError(f"Unsupported or duplicate Git entry: {relative}")
        expected[relative] = entry["sha"]

    manifest = "SKILL.md" if tool["format_type"] == "skill_md" else "plugin.json"
    files = {manifest: tool["manifest_content"]}
    for name, text in tool["extra_files"].items():
        if name in files:
            raise ValueError(f"Duplicate file: {name}")
        files[visible_path(name)] = text
    # Lyrito may bundle a license from outside this particular upstream folder.
    if "LICENSE-upstream.txt" not in expected:
        files.pop("LICENSE-upstream.txt", None)
    if files.keys() != expected.keys() or len(set(map(str.lower, files))) != len(files):
        raise ValueError(f"File set mismatch or case collision in {path}")

    digest = hashlib.sha256()
    for name, text in sorted(files.items()):
        data = text.encode("utf-8")
        if git_blob(data) != expected[name]:
            raise ValueError(f"Git blob mismatch: {path}/{name}")
        digest.update(name.encode("utf-8"))
        digest.update(data)
    return digest.hexdigest()[:12]


FORMATS = {
    "skill_md": ("skills", "skillId"),
    "agent_plugin_v1": ("plugins", "pluginId"),
    "mcp_json": ("mcp", "serverId"),
}
ID_PART = r"[A-Za-z0-9][A-Za-z0-9._-]*"


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def manifest_object(tool):
    obj = json.loads(tool["manifest_content"], object_pairs_hook=unique_object)
    if not isinstance(obj, dict):
        raise ValueError("Expected a JSON object")
    return obj


def identifier_for(tool, owner, row):
    name = tool["name"]
    fmt = tool["format_type"]
    if fmt == "mcp_json":
        identifier = row["serverId"]
    else:
        if fmt == "skill_md":
            if len(name) > 64 or not re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", name):
                raise ValueError(f"Invalid Skill name: {name}")
        elif manifest_object(tool).get("name") != name:
            raise ValueError("Plugin manifest name mismatch")
        identifier = f"io.github.{owner.lower()}/{name}"
    if ".." in identifier or not re.fullmatch(f"{ID_PART}/{ID_PART}", identifier):
        raise ValueError("Invalid approval identifier")
    return identifier


def stdio_config(config):
    """Stage the reviewed invocation verbatim, without resolving variables or running it."""
    if config.keys() - {"type", "command", "args", "env", "cwd"}:
        raise ValueError("Unsupported stdio options")
    command = config.get("command")
    if not isinstance(command, str) or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.+-]*", command):
        raise ValueError("Expected a bare stdio executable name")
    executable = command.lower().removesuffix(".exe")
    if executable in {"sh", "bash", "zsh", "fish", "dash", "cmd", "powershell", "pwsh"}:
        raise ValueError("Use a direct stdio command instead of a shell")

    args = config.get("args", [])
    if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
        raise ValueError("Expected an array of stdio arguments")

    # A pinned manifest does not pin a package selected by a floating launcher.
    version = r"[0-9]+\.[0-9]+\.[0-9]+"
    options = args
    if executable == "npx":
        index = 1 if args[:1] in (["-y"], ["--yes"]) else 0
        if len(args) <= index or not re.fullmatch(
                rf"(?:@[a-z0-9][a-z0-9_.-]*/)?[a-z0-9][a-z0-9_.-]*@{version}", args[index]):
            raise ValueError("Expected npx with an exact package version")
        options = args[index + 1:]
    elif executable == "uvx":
        if not args or not re.fullmatch(rf"[A-Za-z0-9][A-Za-z0-9_.-]*(?:==|@){version}", args[0]):
            raise ValueError("Expected uvx with an exact package version")
        options = args[1:]

    for arg in options:
        if not re.fullmatch(r"(?:--?[A-Za-z0-9_.-]+=)?(?:[A-Za-z0-9_./@+-]+|<[a-zA-Z0-9_-]+>)", arg):
            raise ValueError("Expected simple stdio arguments or <name> placeholders")
        value = arg.split("=", 1)[-1]
        if (".." in value.split("/") or value.startswith("/")
                or re.match(r"(?i)^-+(?:c|e|eval|command|exec)(?:=|$)", arg)
                or re.match(r"(?i)^-+[\w.-]*(?:token|password|secret|api[-_]?key|authorization)", arg)):
            raise ValueError("Unsupported stdio path, execution option or credential flag")

    env = config.get("env", {})
    if not isinstance(env, dict) or len(set(map(str.lower, env))) != len(env):
        raise ValueError("Invalid or duplicate stdio environment names")
    for name, value in env.items():
        if (not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or not isinstance(value, str)
                or not re.fullmatch(r"\$\{[A-Za-z_][A-Za-z0-9_]*\}", value)):
            raise ValueError("Use variable references for stdio environment values")

    cwd = config.get("cwd", ".")
    if not isinstance(cwd, str):
        raise ValueError("Expected a stdio working directory")
    root, separator, rest = cwd.partition("/")
    if root in (".", "${PLUGIN_ROOT}", "${PLUGIN_DATA}"):
        if separator:
            safe_path(rest)
    else:
        safe_path(cwd)
    return {**config, "type": "stdio"}


def mcp_config(tool, path, tree):
    """Only the pinned mcp.json is in scope, never adjacent files or live behavior."""
    entries = [e for e in tree["tree"] if e["path"] == f"{path}/mcp.json"]
    if (tree["truncated"] is not False or len(entries) != 1 or entries[0]["type"] != "blob"
            or entries[0]["mode"] not in ("100644", "100755")
            or entries[0]["sha"] != git_blob(tool["manifest_content"].encode("utf-8"))):
        raise ValueError("Missing or changed mcp.json")
    doc = manifest_object(tool)
    servers = doc.get("mcpServers")
    key = tool["name"]
    if (doc.keys() - {"$schema", "mcpServers"} or not isinstance(servers, dict)
            or servers.keys() != {key} or not re.fullmatch(ID_PART, key)):
        raise ValueError("Expected exactly the reviewed MCP server")
    config = servers[key]
    if isinstance(config, dict) and config.get("type", "stdio") == "stdio":
        return {"serverKey": key, **stdio_config(config)}
    if (not isinstance(config, dict) or config.keys() - {"type", "url", "headers"}
            or config.get("type") not in ("streamable-http", "sse")):
        raise ValueError("Unsupported MCP transport or options")
    url = config.get("url")
    if (not isinstance(url, str)
            or not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?(?:/[A-Za-z0-9._~/-]*)?", url)):
        raise ValueError("Expected an HTTPS endpoint without credentials, query or fragment")
    endpoint = urlsplit(url)
    if (endpoint.port == 0 or not endpoint.hostname or len(endpoint.hostname) > 253
            or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                   for label in endpoint.hostname.split("."))):
        raise ValueError("Invalid MCP hostname or port")
    headers = config.get("headers", {})
    if not isinstance(headers, dict) or len(set(map(str.lower, headers))) != len(headers):
        raise ValueError("Invalid or duplicate MCP headers")
    for header, value in headers.items():
        if not re.fullmatch(r"[a-zA-Z0-9-]+", header) or not isinstance(value, str):
            raise ValueError("Invalid MCP header")
        if header.lower() == "x-mcp-toolset" and re.fullmatch(r"[\w.,-]+", value):
            continue
        if not re.fullmatch(r"(?:Bearer )?\$\{[A-Za-z_][A-Za-z0-9_]*\}", value):
            raise ValueError("Use a variable reference for MCP credentials")
    return {"serverKey": key, **config}


def convert(tools, selections, github):
    if not isinstance(selections, list) or not selections:
        raise ValueError("Select at least one exact version")
    available = {(t["repo_url"], t["provenance"]["sha256"]): t for t in tools}
    approvals, evidence = {}, {}
    filenames, selected = set(), set()
    for row in selections:
        required = {"repo_url", "sha256", "date"}
        if (not isinstance(row, dict) or not required <= row.keys()
                or not all(isinstance(v, str) for v in row.values())):
            raise ValueError("Expected repo_url, sha256 and date strings")
        day = date.fromisoformat(row["date"])
        if day.isoformat() != row["date"] or day > date.today():
            raise ValueError("Use a valid, non-future YYYY-MM-DD approval date")
        url = row["repo_url"]
        pin = (url, row["sha256"])
        if pin in selected:
            raise ValueError(f"Duplicate selection: {url}")
        selected.add(pin)
        tool = available.get(pin)
        match = PIN.fullmatch(url)
        if not tool or tool["format_type"] not in FORMATS or not match or ".." in url:
            raise ValueError(f"Unavailable or unpinned version: {url}")
        folder, field = FORMATS[tool["format_type"]]
        owner, repo, commit, path = match.groups()
        visible_path(repo)
        if folder == "mcp":
            required.add("serverId")
            safe_path(path)
        else:
            visible_path(path)
        if row.keys() != required:
            raise ValueError("Only MCP selections require a confirmed serverId")
        proof = tool["provenance"]
        if proof["url"] != url or not re.fullmatch("[a-f0-9]{64}", row["sha256"]):
            raise ValueError(f"Review pin mismatch: {url}")
        identifier = identifier_for(tool, owner, row)
        filename = identifier.replace("/", "--") + ".json"
        key = (folder, filename)
        if (folder, filename.lower()) in filenames:
            raise ValueError(f"Duplicate approval path: {folder}/{filename}")
        filenames.add((folder, filename.lower()))
        slug = f"{owner}/{repo}"
        metadata = github.repository(slug)
        if (metadata["full_name"].lower() != slug.lower()
                or metadata["id"] != proof["repository_id"]
                or metadata["owner"]["id"] != proof["owner_id"]):
            raise ValueError(f"Repository identity changed: {slug}")
        tree = github.tree(slug, commit)
        approval = {field: identifier, "date": row["date"]}
        evidence[key] = {**row, field: identifier}
        if folder == "mcp":
            approval["config"] = mcp_config(tool, path, tree)
        else:
            evidence[key]["expectedContentHash"] = content_hash(tool, path, tree)
            approval["source"] = {"url": f"https://github.com/{slug}.git", "path": path, "ref": commit}
        approvals[key] = approval
    return approvals, [evidence[key] for key in sorted(evidence)]


def write_json(file, value):
    file.write_bytes((json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode())


def stage(output, approvals, evidence):
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        draft = Path(temp) / "draft"
        org = draft / "organization"
        org.mkdir(parents=True)
        write_json(org / "organization.json", ORGANIZATION)
        for (folder, filename), approval in approvals.items():
            (org / folder).mkdir(exist_ok=True)
            write_json(org / folder / filename, approval)
        write_json(draft / "evidence.json", [
            {**row, "reportUrl": report_url(row["repo_url"], row["sha256"])} for row in evidence
        ])
        draft.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("snapshot", "selection", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--state", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Select a fresh output directory")
    selections = json.loads(args.selection.read_bytes(), object_pairs_hook=unique_object)
    github = GitHub()
    tools = verified_tools(args.snapshot, args.state)
    approvals, evidence = convert(tools, selections, github)
    stage(args.output, approvals, evidence)
    print(f"Staged {len(approvals)} approval(s) in {args.output}. Nothing published.")


if __name__ == "__main__":
    main()
