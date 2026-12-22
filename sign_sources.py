"""Run locally after reviewing catalog.py and the complete catalog diff."""
import ast
import re
import sys
import subprocess
import hashlib
import json
import os
import time
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ROOT = Path(__file__).resolve().parent
PUBLIC = bytes.fromhex("f1b3afa97600f13d7b977b6ce06b8c2b06d1a60f1070843cb88dc5f56d131495")
DOMAIN = b"lyrito-sources-v1\n"


def reviewed():
    tree = ast.parse((ROOT / "catalog.py").read_text("utf8"))
    pins, = [ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
             and getattr(n.targets[0], "id", None) == "PINS"]
    data = (ROOT / "upstream.json").read_text("utf8")
    tools = json.loads(data)
    if not tools:
        raise ValueError("Empty snapshot")
    packages = json.loads((ROOT / "packages.json").read_bytes())
    revoked = set(json.loads((ROOT / "withdrawals.json").read_bytes())["revoked"])
    if not isinstance(packages, dict) or len(packages) != len(tools) or set(packages) != {t["repo_url"] for t in tools}:
        raise ValueError("Package list mismatch")
    for tool in tools:
        p = tool["provenance"]
        combined = tool["manifest_content"] + "".join(
            f"\n--- FILE: {k} ---\n{v}" for k, v in sorted(tool["extra_files"].items()))
        digest = hashlib.sha256(combined.encode()).hexdigest()
        if digest in revoked or digest != p["sha256"] or packages[tool["repo_url"]] != digest:
            raise ValueError("Unapproved package version")
        repo = "/".join(tool["repo_url"].split("/")[3:5])
        if p["url"] != tool["repo_url"] or pins[repo] != (p["repository_id"], p["owner_id"], p["official"]):
            raise ValueError("Unapproved source")
    return dict(repositories=pins, packages=packages, sha256=hashlib.sha256(data.encode()).hexdigest())


def capabilities(tool):
    text = "\n".join([tool["manifest_content"], *tool["extra_files"].values()])
    return {label for label, pattern in {
        "network": r"https?://|upload|fetch|联网|上传",
        "credentials": r"secret|password|token|credential|\.env|密钥",
        "execution": r"command|shell|bash|python|npm|执行",
        "write": r"write|delete|remove|修改|删除",
    }.items() if re.search(pattern, text, re.I)}


def inventory(data):
    return {re.sub(r"/tree/[a-f0-9]{40}/", "/tree/", t["repo_url"], count=1):
            (t["provenance"]["sha256"], capabilities(t)) for t in json.loads(data)}


def confirm(previous, current):
    if os.getenv("CI") or not sys.stdin.isatty():
        raise ValueError("Local interactive approval required")
    before = subprocess.check_output(["git", "show", "HEAD:upstream.json"], cwd=ROOT).decode().replace("\r\n", "\n")
    after = (ROOT / "upstream.json").read_text("utf8")
    for data, policy in ((before, previous), (after, current)):
        if hashlib.sha256(data.encode()).hexdigest() != policy["sha256"]:
            raise ValueError("Snapshot mismatch; sign before committing changes")
    old = inventory(before)
    for url, (digest, permissions) in inventory(after).items():
        prior, known = old.get(url, (None, set()))
        if digest != prior:
            print(json.dumps(dict(source=url, digest=digest, possible_new_access=sorted(permissions-known))))
    code = hashlib.sha256(json.dumps(current, sort_keys=True).encode()).hexdigest()[:12]
    if input(f"Confirm independent review by typing {code}: ") != code:
        raise ValueError("Approval missing")


def sign():
    target = ROOT / "sources.json"
    old = json.loads(target.read_text("utf8"))
    Ed25519PublicKey.from_public_bytes(PUBLIC).verify(
        bytes.fromhex(old["signature"]), DOMAIN + old["payload"].encode())
    previous = json.loads(old["payload"])
    current = reviewed()
    confirm(previous, current)
    payload = json.dumps(dict(**current, version=previous["version"]+1, expires=int(time.time()) + 180*86400),
                         sort_keys=True, separators=(",", ":"))
    path = Path(os.environ["LOCALAPPDATA"]) / "Lyrito-Keys/sources.pem"
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    signature = key.sign(DOMAIN + payload.encode())
    Ed25519PublicKey.from_public_bytes(PUBLIC).verify(signature, DOMAIN + payload.encode())
    target.write_text(json.dumps(dict(payload=payload, signature=signature.hex()), indent=2)+"\n", "utf8")


if __name__ == "__main__":
    sign()
