import json
import time
import unittest
from cryptography.exceptions import InvalidSignature
from sign_sources import DOMAIN, PUBLIC, ROOT, Ed25519PublicKey, reviewed


class SourceTests(unittest.TestCase):
    def test_reports(self):
        from sign_sources import check_reports, gate
        from unittest.mock import patch
        with patch.dict("os.environ", {"CI":"true"}), self.assertRaises(ValueError):
            gate({})
        packages = {"https://github.com/org/repo/tree/abc/test": "a"*64}
        for message in [*packages, *packages.values(), "unknown"]:
            with self.assertRaises(ValueError):
                check_reports([dict(state="triage", description=message)], packages)
        check_reports([dict(state="closed", description="a"*64)], packages)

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
        from sign_sources import validate
        from catalog import card_for
        data = (ROOT / "upstream.json").read_bytes()
        self.assertEqual(policy, validate(data, policy["repositories"], policy["packages"]))
        self.assertEqual(json.loads((ROOT / "cards.json").read_bytes()), [card_for(t) for t in json.loads(data)])

    def test_reject_unapproved_changes(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        with TemporaryDirectory() as d, patch("sign_sources.ROOT", Path(d)):
            for name in ("catalog.py", "withdrawals.json", "packages.json"):
                (Path(d) / name).write_bytes((ROOT / name).read_bytes())
            for change in ("content", "identity", "missing"):
                tools = json.loads((ROOT / "candidates/upstream.json").read_bytes())
                if change == "content":
                    tools[0]["manifest_content"] += "changed"
                elif change == "identity":
                    tools[0]["provenance"]["repository_id"] += 1
                else:
                    tools.pop()
                (Path(d) / "candidates").mkdir(exist_ok=True)
                (Path(d) / "candidates/upstream.json").write_text(json.dumps(tools), encoding="utf8")
                with self.subTest(change=change), self.assertRaises(ValueError):
                    reviewed()
