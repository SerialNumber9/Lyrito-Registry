"""Build a new static Skill directory from a signed Lyrito snapshot."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile
from zipfile import ZipFile, ZipInfo

from registry.sdk.policy import verified_tools


def verified_skills(root: Path, state: Path):
    return [t for t in verified_tools(root, state) if t["format_type"] == "skill_md"]


def safe_path(path):
    for part in path.split("/"):
        if (not re.fullmatch(r"[a-zA-Z0-9._\u4e00-\u9fff-]+", part) or part.endswith(".")
                or part.lower() == ".opencode-version"
                or re.fullmatch(r"con|prn|aux|nul|com[0-9]|lpt[0-9]", part.split(".")[0], re.I)):
            raise ValueError(f"Unsafe path: {path}")
    return path


def select(skills, names):
    selected = []
    seen = set()
    for skill in skills:
        name = skill["name"]
        if names and name not in names:
            continue
        if (len(name) > 64 or not re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", name)
                or safe_path(name) in seen):
            raise ValueError(f"Invalid or duplicate Skill name: {name}")
        seen.add(name)
        selected.append(skill)
    if names and set(names) - seen:
        raise ValueError(f"Unavailable Skills: {sorted(set(names) - seen)}")
    return selected


def opencode(skills, directory):
    rows = []
    for skill in skills:
        name = skill["name"]
        files = [("SKILL.md", skill["manifest_content"]), *sorted(skill["extra_files"].items())]
        if len({safe_path(path).lower() for path, _ in files}) != len(files):
            raise ValueError(f"Conflicting file names in {name}")
        for path, content in files:
            dest = directory / name / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as fh:
                fh.write(content.encode())
        rows.append({"name": name, "version": skill["provenance"]["sha256"],
                     "files": [path for path, _ in files]})
    return {"skills": rows}


def dual_catalog(skills, root):
    native = root / "opencode"
    native.mkdir()
    index = opencode(skills, native)
    (native / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    discovery = root / ".well-known" / "agent-skills"
    discovery.mkdir(parents=True)
    rows = []
    for skill, entry in zip(skills, index["skills"], strict=True):
        name = entry["name"]
        description = skill["description"][:1024]
        if not description.strip():
            raise ValueError(f"Invalid discovery description for {name}")
        folder = native / name
        artifact = folder / "SKILL.md"
        kind = "skill-md"
        if len(entry["files"]) > 1:
            artifact = discovery / f"{name}.zip"
            kind = "archive"
            with ZipFile(artifact, "x") as archive:
                for path in entry["files"]:
                    # Fixed timestamps and permissions keep repeated exports identical.
                    info = ZipInfo(path)
                    info.create_system = 3
                    info.external_attr = 0o100644 << 16
                    archive.writestr(info, (folder / path).read_bytes())
        rows.append({"name": name, "description": description, "type": kind,
                     "url": "/" + artifact.relative_to(root).as_posix(),
                     "digest": "sha256:" + sha256(artifact.read_bytes()).hexdigest()})
    return {"$schema": "https://schemas.agentskills.io/discovery/0.2.0/schema.json",
            "skills": rows}


def open_design(skills):
    # Experimental schema from nexu-io/open-design#9745. References only.
    if len(skills) > 500:
        raise ValueError("Open Design supports at most 500 Skills. Select a subset with --skill.")
    rows = []
    for skill in skills:
        owner, repo, _, commit, path = skill["repo_url"].removeprefix("https://github.com/").split("/", 4)
        safe_path(path)
        rows.append({"id": skill["name"], "name": skill["name"],
                     "description": skill["description"][:1000],
                     "source": f"github:{owner}/{repo}/{path}@{commit}"})
    return {"schemaVersion": 1, "name": "Lyrito", "skills": rows}


def export(skills, target, output: Path, names=()):
    selected = select(skills, names)
    if target not in ("opencode", "opencode-dual", "open-design"):
        raise ValueError("Unknown export target")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "catalog"
        stage.mkdir()
        if target == "opencode":
            index = opencode(selected, stage)
            filename = "index.json"
        elif target == "opencode-dual":
            index = dual_catalog(selected, stage)
            filename = ".well-known/agent-skills/index.json"
        else:
            index = open_design(selected)
            filename = "catalog.json"
        data = json.dumps(index, ensure_ascii=False, indent=2).encode()
        if target == "open-design" and len(data) > 1024 * 1024:
            raise ValueError("Catalog exceeds 1 MiB. Select a subset with --skill.")
        (stage / filename).write_bytes(data)
        stage.rename(output)
    return len(selected)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("target", choices=("opencode", "opencode-dual", "open-design"))
    cli.add_argument("output", type=Path, help="New directory, never an existing deployment")
    cli.add_argument("--snapshot", type=Path, default=Path("."))
    cli.add_argument("--state", type=Path, required=True, help="Persistent file outside the output")
    cli.add_argument("--skill", action="append", help="Exact Skill name (repeatable)")
    args = cli.parse_args()
    count = export(verified_skills(args.snapshot, args.state), args.target, args.output, args.skill)
    print(f"Exported {count} Skills to {args.output}")
