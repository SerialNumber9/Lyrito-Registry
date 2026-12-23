"""Stage manually selected Lyrito Skill approvals for Eclipse AI Registry."""
import argparse
from datetime import date
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from export import safe_path, verified_skills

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


def content_hash(skill, path, tree):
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

    files = {"SKILL.md": skill["manifest_content"]}
    for name, text in skill["extra_files"].items():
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
        blob = b"blob " + str(len(data)).encode("ascii") + b"\0" + data
        if hashlib.sha1(blob).hexdigest() != expected[name]:
            raise ValueError(f"Git blob mismatch: {path}/{name}")
        digest.update(name.encode("utf-8"))
        digest.update(data)
    return digest.hexdigest()[:12]


def convert(skills, selections, github):
    if not isinstance(selections, list) or not selections:
        raise ValueError("Select at least one exact Skill version")
    available = {s["repo_url"]: s for s in skills if s["format_type"] == "skill_md"}
    approvals, evidence = {}, {}
    for row in selections:
        if (not isinstance(row, dict) or row.keys() != {"repo_url", "sha256", "date"}
                or not all(isinstance(v, str) for v in row.values())):
            raise ValueError("Expected repo_url, sha256 and date strings")
        day = date.fromisoformat(row["date"])
        if day.isoformat() != row["date"] or day > date.today():
            raise ValueError("Use a valid, non-future YYYY-MM-DD approval date")
        url = row["repo_url"]
        skill = available.get(url)
        match = PIN.fullmatch(url)
        if not skill or not match or ".." in url:
            raise ValueError(f"Unavailable or unpinned Skill: {url}")
        owner, repo, commit, path = match.groups()
        visible_path(path)
        visible_path(repo)
        proof = skill["provenance"]
        if (proof["url"] != url or proof["sha256"] != row["sha256"]
                or not re.fullmatch("[a-f0-9]{64}", row["sha256"])):
            raise ValueError(f"Review pin mismatch: {url}")
        name = skill["name"]
        if len(name) > 64 or not re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", name):
            raise ValueError(f"Invalid Skill name: {name}")
        skill_id = f"io.github.{owner.lower()}/{name}"
        if skill_id in approvals:
            raise ValueError(f"Duplicate Skill ID: {skill_id}")
        slug = f"{owner}/{repo}"
        metadata = github.repository(slug)
        if (metadata["full_name"].lower() != slug.lower()
                or metadata["id"] != proof["repository_id"]
                or metadata["owner"]["id"] != proof["owner_id"]):
            raise ValueError(f"Repository identity changed: {slug}")
        expected = content_hash(skill, path, github.tree(slug, commit))
        approvals[skill_id] = {
            "skillId": skill_id, "date": row["date"],
            "source": {"url": f"https://github.com/{slug}.git", "path": path, "ref": commit},
        }
        evidence[skill_id] = {**row, "skillId": skill_id, "expectedContentHash": expected}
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
        (org / "skills").mkdir(parents=True)
        write_json(org / "organization.json", ORGANIZATION)
        for skill_id, approval in approvals.items():
            write_json(org / "skills" / (skill_id.replace("/", "--") + ".json"), approval)
        write_json(draft / "evidence.json", evidence)
        draft.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("snapshot", "selection", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--state", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Select a fresh output directory")
    selections = json.loads(args.selection.read_bytes())
    github = GitHub()
    skills = verified_skills(args.snapshot, args.state)
    approvals, evidence = convert(skills, selections, github)
    stage(args.output, approvals, evidence)
    print(f"Staged {len(approvals)} Skill(s) in {args.output}. Nothing published.")


if __name__ == "__main__":
    main()
