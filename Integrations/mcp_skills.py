"""Serve verified, document-only Lyrito Skills using the MCP Skills extension."""
import argparse
import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import anyio
from mcp.extensions.skills.catalog import SkillCatalog
from mcp.extensions.skills.server import Skills
from mcp.server import MCPServer
from registry.scanner import skill_document

from export import safe_path, select, verified_skills
from snapshot import download


def build(rows, names=()):
    files, metadata = {}, {}
    candidates = [row for row in rows if not names or row["name"] in names]
    for row in select(candidates, ()):
        extra = row["extra_files"]
        if not all(map(skill_document, extra)):
            continue
        source = row["provenance"]
        prefix = f'{source["sha256"]}/{row["name"]}/'
        package = {prefix + "SKILL.md": row["manifest_content"]}
        seen = {"skill.md"}
        try:
            for path, content in extra.items():
                if path.casefold() in seen or path.split("/")[-1].casefold() == "skill.md":
                    raise ValueError("ambiguous path")
                seen.add(path.casefold())
                package[prefix + safe_path(path)] = content
            single = SkillCatalog(package)
            uri = next(iter(single.skills))
            if single.skills[uri].name != row["name"]:
                raise ValueError("name mismatch")
        except (ValueError, StopIteration):
            logging.warning("Omitting incompatible Skill %s", row["name"])
            continue
        files.update(package)
        metadata[uri] = {"source": source["url"], "packageSha256": source["sha256"],
                         "scope": "documents-only"}
    catalog = SkillCatalog(files)
    for uri, skill in catalog.skills.items():
        skill.meta = {"serialnumber9.github.io/lyrito": metadata[uri]}
    return catalog


class Provider:
    def __init__(self, root, state, names=(), interval=3600):
        self.root, self.state, self.names = root, state, names
        self.interval = interval
        self.lock = anyio.Lock()
        self.current = None
        self.expires = 0

    def load(self):
        with TemporaryDirectory() as tmp:
            root = self.root
            if root is None:
                root = Path(tmp) / "snapshot"
                download(root, signed_catalog=True, include_cards=False)
            return build(verified_skills(root, self.state), self.names)

    async def get(self, ctx):
        async with self.lock:
            if monotonic() >= self.expires:
                # Never serve expired data following a failed policy refresh.
                self.current = await anyio.to_thread.run_sync(self.load)
                self.expires = monotonic() + self.interval
            return self.current


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, help="Local signed snapshot instead of gh")
    parser.add_argument("--state", type=Path, required=True, help="Private persistent checkpoint per instance")
    parser.add_argument("--skill", action="append", default=[])
    parser.add_argument("--refresh-seconds", type=int, default=3600)
    parser.add_argument("--http", action="store_true", help="Loopback only, port 8000")
    args = parser.parse_args()
    if args.refresh_seconds < 1:
        parser.error("Expected positive refresh interval")
    provider = Provider(args.root, args.state, args.skill, args.refresh_seconds)
    server = MCPServer("Lyrito Registry", extensions=[Skills(get_catalog=provider.get)])
    if args.http:
        server.run("streamable-http", host="127.0.0.1", port=8000)
    else:
        server.run()


if __name__ == "__main__":
    main()
