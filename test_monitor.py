import json
import unittest
from unittest.mock import Mock
from monitor import check, inventory

SERVER = {"url":"https://api.githubcopilot.com/mcp/"}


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
        self.assertEqual(initial["status"],"changed")
        previous = {"baseline":initial["observed"]}
        self.assertEqual(self.simulate([page],previous=previous)["status"],"stable")
        page["tools"][0]["description"] = "updated"
        changed = self.simulate([page],previous=previous)
        self.assertEqual(changed["status"],"changed")
        self.assertEqual(changed["baseline"],previous["baseline"])
