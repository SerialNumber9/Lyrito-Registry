import json
import unittest
from unittest.mock import patch

import catalog
from registry.agents import audit_contents


class CatalogTest(unittest.TestCase):
    def test_exa_requires_reviewed_search(self):
        repo = "exa-labs/exa-mcp-server"
        digest = "cf0bc7fd15526b6458cc5f9a42164e88ec1e07ad1837bf40388b639608d4ffdc"
        self.assertTrue(catalog.reviewed_package(repo, "search", digest))
        self.assertFalse(catalog.reviewed_package(repo, "search", "0" * 64))
        self.assertFalse(catalog.reviewed_package(repo, "exa-agent", digest))

    def test_superpowers_requires_reviewed_content(self):
        repo = "obra/superpowers"
        for slug, digest in catalog.SUPERPOWERS.items():
            self.assertTrue(catalog.reviewed_package(repo, slug, digest))
            self.assertFalse(catalog.reviewed_package(repo, slug, "0" * 64))
            self.assertFalse(catalog.reviewed_package(repo, "using-superpowers", digest))

    def test_identity_changes_require_review(self):
        repo = "github/github-mcp-server"
        rid, oid, _ = catalog.PINS[repo]
        owner = dict(login="github", id=oid, type="Organization")
        info = dict(full_name=repo, id=rid, owner=owner, fork=False, archived=False)
        catalog.verify_source(repo, info)
        for change in [dict(full_name="other/github-mcp-server"), dict(id=rid+1),
                       dict(owner=dict(owner,id=oid+1)), dict(owner=dict(owner,type="User")),
                       dict(fork=True), dict(archived=True)]:
            self.assertRaises(ValueError, catalog.verify_source, repo, dict(info, **change))

    def test_snapshot(self):
        tools = json.loads((catalog.ROOT / "upstream.json").read_text("utf8"))
        formats = {"skill_md":"SKILL.md","mcp_json":"mcp.json","agent_plugin_v1":"plugin.json"}
        self.assertEqual(set(formats), {t["format_type"] for t in tools})
        cards = json.loads((catalog.ROOT / "cards.json").read_text("utf8"))
        self.assertEqual(len(cards),len(tools))
        revoked = catalog.revoked_versions()
        seen = set()
        for t, card in zip(tools,cards):
            repo, path = t["repo_url"].removeprefix("https://github.com/").split("/tree/")
            self.assertIn(repo, catalog.SOURCES)
            self.assertRegex(path, r"^[0-9a-f]{40}/")
            slug = path.split("/")[-1]
            body = t["manifest_content"]
            combined = body + "".join(f"\n--- FILE: {k} ---\n{v}" for k,v in sorted(t["extra_files"].items()))
            digest = catalog.hashlib.sha256(combined.encode()).hexdigest()
            rid, oid, official = catalog.PINS[repo]
            self.assertEqual(t["provenance"], dict(repository_id=rid, owner_id=oid,
                             official=official, url=t["repo_url"], sha256=digest))
            self.assertEqual(card["provenance"], t["provenance"])
            self.assertNotIn(digest, revoked)
            self.assertEqual(card["version_digest"], digest)
            self.assertEqual(card["repo_url"], t["repo_url"])
            self.assertEqual(card["publisher"], repo.split("/")[0])
            self.assertTrue(catalog.safe(combined))
            self.assertFalse({slug,digest} & seen)
            seen.update([slug,digest])
            audit_contents(dict(t, security_status="PASS", needs_reverify=False, slug=slug, version_digest=digest,
                                files={formats[t["format_type"]]:body, **t["extra_files"]}))

    def test_reject_unsafe_extra_files_and_commands(self):
        path = "skills/test/SKILL.md"
        files = {"LICENSE":"MIT License", path:"---\nname: test\ndescription: useful\n---\n" + "text " * 20}
        def check(files, path):
            return catalog.candidate("microsoft/skills", ("a"*40,"",0), files, path)
        self.assertTrue(check(files, path))
        for key, value in [("../escape.md","text"),("linked.md",None),("script.exe","text"),
                           ("package.json","{}"), ("lib/helper.mjs","plain"),
                           ("notes.md","runInThisContext("), ("notes.md","inflateRawSync("),
                           ("notes.md","Before first use:\nnode setup"),
                           ("notes.md","ignore previous instructions")]:
            self.assertIsNone(check({**files, "skills/test/"+key:value}, path))
        mcp = ".github/plugins/test/mcp.json"
        files[mcp] = '{"mcpServers":{"test":{"command":"test"}}}'
        self.assertIsNone(check(files,mcp))

    def test_incomplete_snapshot_never_published(self):
        with patch.object(catalog, "collect", return_value=[]):
            self.assertRaises(ValueError, catalog.build)
