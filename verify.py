import shutil, json, subprocess, tempfile, re
from pathlib import Path

key = Path("public/key.txt").read_text().strip()
assert key == "44a60496b7bd6742dea4339132361d79c9284b902a626f8d49a70414ecc78493"
feed = Path("public/feed.json").read_bytes()
assert len(feed) <= 1048576
env = json.loads(feed)
data = json.loads(env["payload"])
assert data == json.loads(Path("withdrawals.json").read_bytes())
assert type(data["version"]) is int and data["version"] > 0
assert isinstance(data["revoked"], list)
assert all(re.fullmatch("[a-f0-9]{64}", d) for d in data["revoked"])
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root/"key").write_bytes(bytes.fromhex("302a300506032b6570032100"+key))
    (root/"sig").write_bytes(bytes.fromhex(env["signature"]))
    (root/"msg").write_bytes(("lyrito-feed-v1\n"+env["payload"]).encode())
    if shutil.which("openssl") is None:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(
            (root/"sig").read_bytes(), (root/"msg").read_bytes())
    else:
        subprocess.run(["openssl","pkeyutl","-verify","-rawin","-pubin","-keyform","DER",
                    "-inkey","key","-sigfile","sig","-in","msg"],cwd=root,check=True)
