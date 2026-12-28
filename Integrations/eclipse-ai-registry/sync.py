"""Refresh the reviewed batch locally. Never advance a review to a new ref."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile

import adapter
import snapshot

HERE = Path(__file__).resolve().parent


def render(rows, tools, approvals, evidence, target):
    if not rows or len(rows) != len(evidence) or len(approvals) != len(rows):
        raise ValueError("Incomplete review batch")
    by_url = {t["repo_url"]: t for t in tools}
    reports = target / "reports"
    reports.mkdir()
    index = ["# Lyrito static reviews", ""]
    for row, actual in zip(rows, evidence):
        if actual != {k: v for k, v in row.items() if k not in ("files", "license", "finding")}:
            raise ValueError("Review mismatch. Recheck the pinned source and hashes.")
        tool = by_url[row["repo_url"]]
        check_grade(tool)
        proof = tool["provenance"]
        files = {"SKILL.md", *tool["extra_files"]} - {"LICENSE-upstream.txt"}
        if files != set(row["files"]) or tool["format_type"] != "skill_md":
            raise ValueError("Unexpected files or format")
        name = row["skillId"].replace("/", "--")
        filename = name + "-" + row["sha256"] + ".md"
        index.append(f'- [{row["skillId"]}](reports/{filename}) | {row["date"]}')
        body = f"""# {row['skillId']}

Lyrito static review | {row['date']} | PASS / S0-VERIFIED-CLEAN

- [Public version report]({adapter.report_url(row['repo_url'], row['sha256'])})
- [Pinned source]({row['repo_url']})
- Owner ID {proof['owner_id']} | repository ID {proof['repository_id']}
- License: {row['license']}
- Lyrito package SHA-256: `{row['sha256']}`
- Expected Eclipse contentHash: `{row['expectedContentHash']}`
- Source directory: {', '.join(row['files'])}

## Findings

{row['finding']}

## Scope

Checked the signed Lyrito catalog, withdrawal and quarantine feeds, numeric
GitHub identities, directory inventory and raw Git blobs. No bundled scripts
or archives. No candidate code was executed. This assessment covers only
the linked revision. It grants no runtime permissions and does not cover
future changes, generated output or the host agent's behavior.
"""
        (reports / filename).write_bytes(body.encode())
    (target / "REVIEWS.md").write_bytes(("\n".join(index) + "\n").encode())


def check_grade(tool):
    from registry.scanner import scan_content
    from registry.tiers import tool_tier

    if tool_tier(tool) != "S0-VERIFIED-CLEAN" or any(
        scan_content(text).status != "PASS"
        for text in [tool["manifest_content"], *tool["extra_files"].values()]
    ):
        raise ValueError("Static assessment changed. Review required.")


def refresh(root):
    root.mkdir(parents=True, exist_ok=True)
    ready = root / "ready.json"
    ready.unlink(missing_ok=True)
    if adapter.api("user")["login"] != "SerialNumber9":
        raise ValueError("Use SerialNumber9 on github.com")
    rows = json.loads((HERE / "reviews.json").read_bytes(), object_pairs_hook=adapter.unique_object)
    pins = [{k: row[k] for k in ("repo_url", "sha256", "date")} for row in rows]
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        temp = Path(tmp)
        origin = snapshot.download(temp / "snapshot", signed_catalog=True)
        tools = adapter.verified_tools(temp / "snapshot", root / "state.json")
        approvals, evidence = adapter.convert(tools, pins, adapter.GitHub())
        draft = temp / "draft"
        adapter.stage(draft, approvals, evidence)
        render(rows, tools, approvals, evidence, draft / "organization")
        files = {p.relative_to(draft).as_posix(): p.read_bytes() for p in draft.rglob("*") if p.is_file()}
        digest = hashlib.sha256()
        for path, data in sorted(files.items()):
            digest.update(path.encode() + b"\0" + hashlib.sha256(data).digest())
        dest = root / digest.hexdigest()
        if dest.exists():
            if files != {p.relative_to(dest).as_posix(): p.read_bytes() for p in dest.rglob("*") if p.is_file()}:
                raise ValueError("Local output changed")
        else:
            draft.rename(dest)
        adapter.write_json(temp / "ready.json", {"batch": dest.name, "snapshot": origin})
        (temp / "ready.json").replace(ready)
        print(dest / "organization")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    refresh(parser.parse_args().root.resolve())
