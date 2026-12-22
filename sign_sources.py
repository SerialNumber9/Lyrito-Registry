"""Run locally after reviewing catalog.py and the complete catalog diff."""
import ast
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


def sign():
    target = ROOT / "sources.json"
    version = 1
    if target.exists():
        old = json.loads(target.read_text("utf8"))
        Ed25519PublicKey.from_public_bytes(PUBLIC).verify(
            bytes.fromhex(old["signature"]), DOMAIN + old["payload"].encode())
        version = json.loads(old["payload"])["version"] + 1
    payload = json.dumps(dict(**reviewed(), version=version, expires=int(time.time()) + 180*86400),
                         sort_keys=True, separators=(",", ":"))
    path = Path(os.environ["LOCALAPPDATA"]) / "Lyrito-Keys/sources.pem"
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    signature = key.sign(DOMAIN + payload.encode())
    Ed25519PublicKey.from_public_bytes(PUBLIC).verify(signature, DOMAIN + payload.encode())
    target.write_text(json.dumps(dict(payload=payload, signature=signature.hex()), indent=2)+"\n", "utf8")


if __name__ == "__main__":
    sign()
