import json
import time
import unittest
from cryptography.exceptions import InvalidSignature
from sign_sources import DOMAIN, PUBLIC, ROOT, Ed25519PublicKey, reviewed


class SourceTests(unittest.TestCase):
    def test_approval(self):
        from sign_sources import capabilities, confirm
        from unittest.mock import patch
        self.assertEqual(capabilities(dict(manifest_content="Read", extra_files={"x":"token upload"})),
                         {"credentials", "network"})
        with patch("sys.stdin.isatty", return_value=False), self.assertRaises(ValueError):
            confirm({}, {})
        with patch.dict("os.environ", {"CI": ""}), patch("sys.stdin.isatty", return_value=True), patch(
            "builtins.input", side_effect=lambda msg: msg.split()[-1].rstrip(":")
        ):
            confirm(reviewed(), reviewed())

    def test_published_policy(self):
        env = json.loads((ROOT / "sources.json").read_bytes())
        key = Ed25519PublicKey.from_public_bytes(PUBLIC)
        sig = bytes.fromhex(env["signature"])
        message = DOMAIN + env["payload"].encode()
        key.verify(sig, message)
        with self.assertRaises(InvalidSignature):
            key.verify(sig, message + b" ")
        policy = json.loads(env["payload"])
        self.assertGreater(policy.pop("version"), 0)
        self.assertGreater(policy.pop("expires"), time.time())
        self.assertEqual(policy, json.loads(json.dumps(reviewed())))

    def test_reject_unapproved_changes(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        with TemporaryDirectory() as d, patch("sign_sources.ROOT", Path(d)):
            for name in ("catalog.py", "withdrawals.json", "packages.json"):
                (Path(d) / name).write_bytes((ROOT / name).read_bytes())
            for change in ("content", "identity", "missing"):
                tools = json.loads((ROOT / "upstream.json").read_bytes())
                if change == "content":
                    tools[0]["manifest_content"] += "changed"
                elif change == "identity":
                    tools[0]["provenance"]["repository_id"] += 1
                else:
                    tools.pop()
                (Path(d) / "upstream.json").write_text(json.dumps(tools), encoding="utf8")
                with self.subTest(change=change), self.assertRaises(ValueError):
                    reviewed()
