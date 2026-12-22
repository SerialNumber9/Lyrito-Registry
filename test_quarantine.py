import json
import unittest
from unittest.mock import patch
from cryptography.exceptions import InvalidSignature

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from quarantine import update


class TestSuspensions(unittest.TestCase):
    def test_lifecycle(self):
        key = Ed25519PrivateKey.generate()
        digest = "a"*64

        def run(old=None, flags=None, release=None, gaps=()):
            return update(old, dict(flags=flags or {}, gaps=gaps), {digest}, release, key)

        old = run(flags={digest: "content"})
        self.assertEqual(run(old), old)
        self.assertEqual(run(old, {digest: "content"}), old)
        for flags in ({digest: "withdraw"}, {"b"*64: "identity"}):
            with self.assertRaises(ValueError):
                run(old, flags)
        with self.assertRaises(ValueError):
            run(old, {digest: "remote"}, digest)
        with self.assertRaises(ValueError):
            run(old, release=digest, gaps=[digest])
        self.assertEqual(json.loads(run(old, release=digest)["payload"]),
                         {"version": 2, "quarantine": {}})
        with self.assertRaises(InvalidSignature):
            run(dict(old, payload="{}"))

    @patch("quarantine.content_bad", return_value=False)
    def test_published_scan(self, _content_bad):
        import catalog
        from quarantine import scan, read
        from subprocess import TimeoutExpired

        def fake(repo, suffix):
            if suffix:
                return []
            rid, oid, _ = catalog.PINS[repo]
            return dict(full_name=repo, id=rid, disabled=False, visibility="public",
                        fork=False, archived=False,
                        owner=dict(login=repo.split("/")[0], type="Organization", id=oid))

        with patch("monitor.check", return_value=dict(status="login", checked="now")), \
                patch("quarantine.api", side_effect=lambda repo, suffix="": fake(repo, suffix)) as api:
            clean = scan()
            self.assertEqual(clean["flags"], {})
            self.assertTrue(clean["mcp"])
            self.assertTrue(set(clean["mcp"]).issubset(clean["gaps"]))
            with patch("monitor.check", return_value=dict(status="changed", checked="now")), patch(
                    "quarantine.read", side_effect=lambda p: dict.fromkeys(clean["mcp"], "a"*64)
                    if p == "mcp-baselines.json" else read(p)):
                self.assertEqual(scan()["flags"], dict.fromkeys(clean["mcp"], "remote"))
            api.side_effect = TimeoutExpired("gh", 20)
            result = scan()
            self.assertFalse(result["flags"])
            self.assertEqual(set(result["gaps"]), set(catalog.PACKAGES.values()))
            api.side_effect = lambda repo, suffix="": [] if suffix else dict(fake(repo, ""), id=-1)
            self.assertEqual(set(scan()["flags"].values()), {"identity"})
