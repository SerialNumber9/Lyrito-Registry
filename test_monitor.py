import json
import unittest
from unittest.mock import Mock
from monitor import check, inventory, endpoint

SERVER = {"url":"https://tools.example.org/mcp/"}


class InventoryTests(unittest.TestCase):
    def simulate(self, pages, code=200, previous=None):
        calls = []
        def dial(host):
            conn = Mock()
            def request(method, path, raw, headers):
                msg = json.loads(raw)
                calls.append(msg["method"])
                self.assertNotIn("Authorization", headers)
                res = conn.getresponse.return_value
                res.status = code
                res.getheader.side_effect = lambda key, default=None: default
                if "id" in msg and code == 200:
                    result = {"protocolVersion":"2025-06-18"} if msg["id"] == 1 else pages.pop(0)
                    res.read.return_value = json.dumps(dict(jsonrpc="2.0",id=msg["id"],result=result)).encode()
            conn.request = request
            return conn
        result = check(SERVER, previous or {}, lambda server: inventory(server,dial))
        self.assertTrue(set(calls) <= {"initialize","notifications/initialized","tools/list"})
        return result

    def test_errors(self):
        self.assertEqual(self.simulate([],401)["status"],"login")
        self.assertEqual(self.simulate([],302)["status"],"unavailable")
        for page in [{"tools":[]},{"tools":[],"nextCursor":""}]:
            self.assertEqual(self.simulate([page])["status"],"unavailable")
        self.assertEqual(check(SERVER,{},Mock(side_effect=TimeoutError))["status"],"unavailable")

    def test_review(self):
        page = {"tools":[{"name":"read","inputSchema":{}}]}
        initial = self.simulate([{"tools":[],"nextCursor":"2"},page])
        self.assertEqual(initial["status"],"pending")
        previous = {"baseline":initial["observed"]}
        self.assertEqual(self.simulate([page],previous=previous)["status"],"stable")
        page["tools"][0]["description"] = "updated"
        changed = self.simulate([page],previous=previous)
        self.assertEqual(changed["status"],"changed")
        self.assertEqual(changed["baseline"],previous["baseline"])

    def test_endpoint(self):
        for url in ["http://example.org", "https://127.0.0.1", "https://a.local",
                    "https://user@example.org", "https://example.org/?key=x"]:
            with self.assertRaises(ValueError):
                endpoint({"url": url})
        with self.assertRaises(ValueError):
            endpoint(dict(SERVER, headers={"Authorization": "Bearer test"}))

    def test_signature(self):
        from quarantine import sign_status, DOMAIN
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.exceptions import InvalidSignature
        key = Ed25519PrivateKey.generate()
        digest = "a" * 64
        rows = {digest: {"status":"login", "checked":"2026-01-01T00:00:00+00:00"}}
        with self.assertRaises(ValueError):
            sign_status(rows, set(), key)
        signed = sign_status(rows, {digest}, key)
        signature = bytes.fromhex(signed["signature"])
        data = signed["payload"].encode()
        key.public_key().verify(signature, b"lyrito-mcp-status-v1\n" + data)
        with self.assertRaises(InvalidSignature):
            key.public_key().verify(signature, DOMAIN + data)
