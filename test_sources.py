import json
import time
import unittest
from cryptography.exceptions import InvalidSignature
from sign_sources import DOMAIN, PUBLIC, ROOT, Ed25519PublicKey, reviewed


class SourceTests(unittest.TestCase):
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
