"""Build a new static Skill directory from a signed Lyrito snapshot."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile
from zipfile import ZipFile, ZipInfo

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

# Trust anchors from Lyrito/src-tauri/src/safety.rs, independent of the input.
FEED_KEY = "44a60496b7bd6742dea4339132361d79c9284b902a626f8d49a70414ecc78493"
QUARANTINE_KEY = "319ff8ef77692ce538e8be45ce78f1328e48b8a0035e6c4b10569cb96eefc362"


def read_feed(path, key, domain):
    envelope = json.loads(path.read_bytes())
    payload = envelope["payload"]
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(
        bytes.fromhex(envelope["signature"]), (domain + "\n" + payload).encode()
    )
    return payload


def checkpoint(payload, previous):
    version = json.loads(payload)["version"]
    if type(version) is not int or version < 1:
        raise ValueError("Invalid policy version")
    current = {"version": version, "hash": sha256(payload.encode()).hexdigest()}
    if previous is not None and current != previous and version <= previous["version"]:
        raise ValueError("Policy rollback or conflicting version")
    return current


def digests(values):
    if not isinstance(values, list) or any(
        not isinstance(v, str) or not re.fullmatch("[a-f0-9]{64}", v) for v in values
    ):
        raise ValueError("Invalid withdrawal list")
    return set(values)


def verified_tools(root: Path, state: Path):
    # Use a trusted Lyrito checkout on PYTHONPATH, never code from the snapshot.
    from registry import catalog

    sources = json.loads((root / "sources.json").read_bytes())
    tools = catalog.verify({"sources": sources, "catalog": (root / "upstream.json").read_bytes().decode("utf8")})
    # Older clients verify package digests but lack the human review gate for scripts.
    if not callable(getattr(catalog, "check_skill", None)):
        from registry.scanner import skill_document

        for tool in tools:
            if tool["format_type"] == "skill_md" and not all(map(skill_document, tool["extra_files"])):
                raise ValueError("A Skill needs a Lyrito client with script review support")
    feed = read_feed(root / "public/feed.json", FEED_KEY, "lyrito-feed-v1")
    quarantine = read_feed(root / "quarantine.json", QUARANTINE_KEY, "lyrito-quarantine-v1")
    previous = json.loads(state.read_bytes()) if state.exists() else None
    updated = {
        key: checkpoint(payload, previous[key] if previous is not None else None)
        for key, payload in (("sources", sources["payload"]), ("feed", feed), ("quarantine", quarantine))
    }
    revoked = digests(json.loads(feed)["revoked"])
    if previous is not None:
        revoked |= digests(previous["revoked"])
    updated["revoked"] = sorted(revoked)
    temporary = json.loads(quarantine)["quarantine"]
    if not isinstance(temporary, dict):
        raise ValueError("Invalid quarantine list")
    quarantined = digests(list(temporary))
    if previous is not None and not digests(previous["quarantined"]) <= quarantined:
        raise ValueError("Quarantine list lost a previously blocked digest")
    updated["quarantined"] = sorted(quarantined)
    blocked = revoked | quarantined
    state.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=state.parent, delete=False) as fh:
        fh.write(json.dumps(updated).encode())
    Path(fh.name).replace(state)
    return [t for t in tools if t["provenance"]["sha256"] not in blocked]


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
