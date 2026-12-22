"""Rebuild public ratings from the official discussion, never execute user input."""
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

QUERY = """query($thread:ID!,$cursor:String){
 node(id:$thread){... on Discussion{
 comments(first:50,after:$cursor){pageInfo{hasNextPage endCursor}
 nodes{id body isMinimized createdAt updatedAt editor{login}
 author{login ... on User{databaseId createdAt}}}}}}}"""


def comments(thread="D_kwDOWc5-Nc4Asaba"):
    args = ["gh", "api", "graphql", "-f", "query=" + QUERY, "-f", "thread=" + thread]
    page = []
    while True:
        data = json.loads(subprocess.check_output(args + page))
        if data.get("errors"):
            raise ValueError("Incomplete discussion")
        batch = data["data"]["node"]["comments"]
        yield from batch["nodes"]
        if not batch["pageInfo"]["hasNextPage"]:
            return
        page = ["-f", "cursor=" + batch["pageInfo"]["endCursor"]]


def aggregate(cards, rows):
    allowed = {(c["slug"], c["version_digest"]) for c in cards}
    votes = {}
    for row in sorted(rows, key=lambda r: (r["updatedAt"], r["id"]), reverse=True):
        user = row.get("author") or {}
        if (not user.get("databaseId") or row["isMinimized"]
                or (row.get("editor") or user)["login"] != user["login"]):
            continue
        match = re.fullmatch(r"Lyrito/v1 ([\w.-]+) ([a-f0-9]{64}) ([1-5])(?:\n\n    ([^\r\n]{1,280}))?",
                             row["body"].replace("\r\n", "\n").rstrip())
        if not match:
            continue
        slug, digest, stars, text = match.groups()
        if (slug, digest) not in allowed:
            continue
        age = datetime.fromisoformat(row["createdAt"]) - datetime.fromisoformat(user["createdAt"])
        bucket = votes.setdefault(slug + ":" + digest, {})
        bucket.setdefault(user["databaseId"], (int(stars), 1 if age.days >= 30 else .25,
                                               user["login"], text))
    result = {}
    for key, users in votes.items():
        entries = list(users.values())
        weight = sum(e[1] for e in entries)
        result[key] = dict(score=round(sum(e[0]*e[1] for e in entries)/weight, 3),
                           count=len(entries), weight=weight,
                           comments=[dict(login=u, stars=s, text=t)
                                     for s, _, u, t in entries if t][:10])
    return result


if __name__ == "__main__":
    ratings = aggregate(json.loads(Path("cards.json").read_bytes()), comments())
    Path("ratings.json").write_text(json.dumps(ratings, ensure_ascii=False, sort_keys=True)
                                    + "\n", encoding="utf8", newline="\n")
