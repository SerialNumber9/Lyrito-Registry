"""Create a review queue. Never fetch or execute suggested repositories."""
import ast
import json
import os
import re
from pathlib import Path
from reviews import comments

THREAD = "D_kwDOWc5-Nc4AsaqJ"
FORMAT = re.compile(r"Lyrito/recommend-v1 https://github\.com/([a-z0-9][a-z0-9-]{0,38})/([a-z0-9_.-]{1,100})", re.I | re.ASCII)


def queue(rows, excluded):
    votes = {}
    for row in rows:
        user = row.get("author") or {}
        if (not user.get("databaseId") or row["isMinimized"]
                or (row.get("editor") or user)["login"] != user["login"]):
            continue
        match = FORMAT.fullmatch(row["body"].strip())
        if not match:
            continue
        owner, name = (part.lower() for part in match.groups())
        repo = owner + "/" + name
        if (name in {".", ".."} or name.endswith(".git") or owner.endswith("-")
                or "--" in owner or repo in excluded):
            continue
        votes.setdefault(repo, set()).add(user["databaseId"])
    return [{"repository": repo, "supporters": len(votes[repo])}
            for repo in sorted(votes, key=lambda key: (-len(votes[key]), key))]


if __name__ == "__main__":
    # Read pins without importing the ingestion pipeline.
    tree = ast.parse(Path("catalog.py").read_bytes())
    pins = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                and getattr(n.targets[0], "id", "") == "PINS")
    rejected = json.loads(Path("declined.json").read_bytes())
    pending = queue(comments(THREAD), {key.lower() for key in [*pins, *rejected]})
    Path("pending.json").write_text(json.dumps(pending, indent=2) + "\n")
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            print(f"### Pending review ({len(pending)})", file=f)
            for item in pending[:100]:
                print("- `{}` ({})".format(item["repository"], item["supporters"]), file=f)
