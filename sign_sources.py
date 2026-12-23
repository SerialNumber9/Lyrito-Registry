"""Promote the audited candidate locally. Never put the signing key in CI."""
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
    data = (ROOT / "candidates/upstream.json").read_bytes()
    packages = json.loads((ROOT / "packages.json").read_bytes())
    return validate(data, {k:list(v) for k,v in pins.items()}, packages)


def validate(data, pins, packages):
    tools = json.loads(data)
    if not tools:
        raise ValueError("Empty snapshot")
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
        if p["url"] != tool["repo_url"] or tuple(pins[repo]) != (p["repository_id"], p["owner_id"], p["official"]):
            raise ValueError("Unapproved source")
    return dict(repositories=pins, packages=packages, sha256=hashlib.sha256(data).hexdigest())


def check_reports(reports, packages):
    for report in reports:
        if report["state"] not in ("triage", "draft"):
            continue
        text = (report.get("summary") or "") + "\n" + (report.get("description") or "")
        text = text.lower()
        if any(url.lower() in text or digest in text for url, digest in packages.items()):
            raise ValueError("Reported package requires human review before publication")
        # A report without a precise identifier cannot safely be attributed by the agent.
        if not re.search(r"\b[a-f0-9]{64}\b", text):
            raise ValueError("Unscoped security report requires human triage")


def gate(current):
    if os.getenv("CI"):
        raise ValueError("Signing is local only")
    if subprocess.check_output(["gh", "api", "user", "--jq", ".login"]).strip() != b"SerialNumber9":
        raise ValueError("Unexpected GitHub account")
    pages = json.loads(subprocess.check_output([
        "gh", "api", "--paginate", "--slurp",
        "repos/SerialNumber9/Lyrito-Registry/security-advisories"]))
    check_reports([r for page in pages for r in page], current["packages"])
    subprocess.run([sys.executable, "-I", "verify.py"], cwd=ROOT, check=True)
    subprocess.run([sys.executable, "-B", "-m", "unittest", "test_catalog"], cwd=ROOT, check=True)


def publish(files):
    from tempfile import TemporaryDirectory
    with TemporaryDirectory(dir=ROOT) as temp:
        for name, data in files.items():
            (Path(temp) / name).write_bytes(data)
        for name in files:
            (Path(temp) / name).replace(ROOT / name)


def sign():
    target = ROOT / "sources.json"
    old = json.loads(target.read_text("utf8"))
    Ed25519PublicKey.from_public_bytes(PUBLIC).verify(
        bytes.fromhex(old["signature"]), DOMAIN + old["payload"].encode())
    previous = json.loads(old["payload"])
    current = reviewed()
    files = {name: (ROOT / "candidates" / name).read_bytes() for name in ("upstream.json", "cards.json")}
    gate(current)
    if current != reviewed() or any(data != (ROOT / "candidates" / name).read_bytes()
                                    for name, data in files.items()) or old != json.loads(target.read_bytes()):
        raise ValueError("Snapshot changed during audit")
    if all(previous.get(k) == v for k, v in current.items()) and previous["expires"] > time.time() + 7*86400:
        publish(files)
        return
    payload = json.dumps(dict(**current, version=previous["version"]+1, expires=int(time.time()) + 180*86400),
                         sort_keys=True, separators=(",", ":"))
    path = Path(os.environ["LOCALAPPDATA"]) / "Lyrito-Keys/sources.pem"
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    signature = key.sign(DOMAIN + payload.encode())
    Ed25519PublicKey.from_public_bytes(PUBLIC).verify(signature, DOMAIN + payload.encode())
    files["sources.json"] = (json.dumps(dict(payload=payload, signature=signature.hex()), indent=2)+"\n").encode()
    publish(files)


if __name__ == "__main__":
    sign()
