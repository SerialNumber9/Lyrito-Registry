"""Build the hosted OpenCode catalogs outside the signed feed directory."""
from pathlib import Path
import sys

from export import export, verified_skills


def build(skills, site, is_document):
    # OpenCode does not display Lyrito's script notices. Never strip individual files.
    docs = [s for s in skills if all(map(is_document, s["extra_files"]))]
    export(docs, "opencode", site / "opencode")
    for skill in docs:
        export([skill], "opencode", site / "skill" / skill["name"])
    print(f"Published {len(docs)} document-only Skills")


if __name__ == "__main__":
    from registry.scanner import skill_document

    build(verified_skills(Path("."), Path(sys.argv[1])), Path(sys.argv[2]), skill_document)
