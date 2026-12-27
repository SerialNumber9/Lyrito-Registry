from datetime import datetime, timezone
from http.client import IncompleteRead
import json
import unittest
from unittest.mock import Mock

from mcporigin import build, evidence, fetch, ORIGIN

URL = "https://api.githubcopilot.com/mcp/"
NOW = datetime(2026, 12, 27, tzinfo=timezone.utc)


def fixture():
    other = URL + "readonly"
    origin = dict(schemaVersion=3, name="example", version="1", remotes=[
        dict(index=0, url=other, urlUnchanged=True, tier="warning"),
        dict(index=1, url=URL, urlUnchanged=True, tier="first-party",
             readAt="2026-12-26T03:00:00Z", relativeTo={"name": "GitHub"})])
    return dict(info=dict(schemaVersion=3, license="CC0-1.0", generatedAt="2026-12-26T04:00:00Z"),
                url=URL.rstrip("/"), total=1, matches=[dict(name="example", index=1, match="exact")],
                servers=[dict(server=dict(name="example", version="1", remotes=[dict(url=other), dict(url=URL)]),
                              _meta={ORIGIN: origin})])


def tool(config, digest="a", plugin=False):
    raw = json.dumps({"mcpServers": {"demo": config}})
    return dict(format_type="agent_plugin_v1" if plugin else "mcp_json", name="demo",
                manifest_content="{}" if plugin else raw, extra_files={"mcp.json": raw} if plugin else {},
                provenance={"sha256": digest * 64})


class OriginTests(unittest.TestCase):
    def test_switch_and_restore(self):
        data = fixture()
        for url in (URL, URL + "readonly", URL.rstrip("/"), URL):
            result = evidence(url, data, NOW)
            self.assertEqual(result.get("tier"), "first-party" if url == URL else None)

    def test_headers_never_sent_or_published(self):
        lookup = Mock(return_value=fixture())
        tools = [tool(dict(url=URL, headers={"X-Test": "secret-" + key}), key, key == "b")
                 for key in "ab"]
        rows = build(tools, lookup, NOW)["entries"]
        lookup.assert_called_once_with(URL)
        self.assertNotIn("secret", json.dumps(rows))
        self.assertEqual(rows[0]["evidence"], rows[1]["evidence"])
        self.assertNotEqual(rows[0]["sha256"], rows[1]["sha256"])

    def test_private_or_unlisted(self):
        lookup = Mock()
        configs = [dict(url=URL + "?token=test"), dict(url=URL + "{id}"), dict(url="https://internal/"),
                   dict(type="stdio", command="demo", url=URL), dict(command="demo")]
        self.assertEqual(build(map(tool, configs), lookup, NOW)["entries"], [])
        lookup.assert_not_called()
        with self.assertRaises(ValueError):
            fetch("https://private.invalid/")

    def test_failure_modes(self):
        for value, status in [(None, "not_found"), (TimeoutError(), "unavailable"), ({}, "unavailable"),
                              (dict(fixture(), total=2), "ambiguous")]:
            lookup = Mock(side_effect=[value])
            row, = build([tool(dict(url=URL))], lookup, NOW)["entries"]
            self.assertEqual(row["evidence"], {"status": status})

    def test_broken_response_does_not_drop_other_endpoints(self):
        tools = [tool(dict(url="https://mcp.management.azure.com")),
                 tool(dict(url=URL), "b", plugin=True)]
        for failure in (IncompleteRead(b"partial"), RecursionError()):
            with self.subTest(error=type(failure).__name__):
                lookup = Mock(side_effect=[failure, fixture()])
                first, second = build(tools, lookup, NOW)["entries"]
                self.assertEqual(first["evidence"], {"status": "unavailable"})
                self.assertEqual(second["evidence"]["tier"], "first-party")

    def test_stale_and_mismatch(self):
        for key, value in [("urlUnchanged", False), ("url", URL + "x"), ("readAt", "2026-12-01T00:00:00Z")]:
            data = fixture()
            data["servers"][0]["_meta"][ORIGIN]["remotes"][1][key] = value
            self.assertNotIn("tier", evidence(URL, data, NOW))
        data = fixture()
        data["info"]["generatedAt"] = "2026-12-01T00:00:00Z"
        self.assertEqual(evidence(URL, data, NOW), {"status": "stale"})

    def test_negative_tiers_preserved(self):
        for tier in ["warning", "unconfirmed", "third-party"]:
            data = fixture()
            data["servers"][0]["_meta"][ORIGIN]["remotes"][1]["tier"] = tier
            self.assertEqual(evidence(URL, data, NOW)["tier"], tier)
