import json
import unittest
from unittest.mock import patch

import catalog
from registry.agents import audit_contents


class CatalogTest(unittest.TestCase):
    def test_script_requires_review_of_complete_package(self):
        import hashlib
        repo, sha = "obsidianmd/obsidian-skills", "a"*40
        path = "skills/demo/SKILL.md"
        body = "---\nname: demo\ndescription: Local photo helper\n---\n" + "Rename selected photos locally. " * 4
        files = {path: body, "LICENSE": "MIT License", "skills/demo/photo.py": "print(1)"}
        combined = body + "\n--- FILE: LICENSE-upstream.txt ---\nMIT License\n--- FILE: photo.py ---\nprint(1)"
        review = dict(repo_url=f"https://github.com/{repo}/tree/{sha}/skills/demo",
                      version_digest=hashlib.sha256(combined.encode()).hexdigest(),
                      risk="low", scripts=["photo.py"], reviewer="test", permissions="Local rename")
        def candidate():
            return catalog.candidate(repo, (sha, "2026-01-01", 11), files, path)
        self.assertIsNone(candidate())
        with patch("registry.script_review.REVIEWS", [review]):
            self.assertEqual(candidate()["extra_files"]["photo.py"], "print(1)")
            files["skills/demo/photo.py"] = "print(2)"
            self.assertIsNone(candidate())

    def test_exact_version(self):
        url, digest = next(iter(catalog.PACKAGES.items()))
        self.assertTrue(catalog.reviewed_package(url, digest))
        self.assertFalse(catalog.reviewed_package(url, "0" * 64))
        self.assertFalse(catalog.reviewed_package(url + "/other", digest))
        self.assertFalse(catalog.reviewed_package(url.replace("/tree/", "/tree/0"), digest))

    def test_identity_changes_require_review(self):
        repo = "github/github-mcp-server"
        rid, oid, _ = catalog.PINS[repo]
        owner = dict(login="github", id=oid, type="Organization")
        info = dict(full_name=repo, id=rid, owner=owner, disabled=False, visibility="public", fork=False, archived=False)
        catalog.verify_source(repo, info)
        for change in [dict(full_name="other/github-mcp-server"), dict(id=rid+1),
                       dict(owner=dict(owner,id=oid+1)), dict(owner=dict(owner,type="User")),
                       dict(fork=True), dict(archived=True), dict(disabled=True), dict(visibility="private")]:
            self.assertRaises(ValueError, catalog.verify_source, repo, dict(info, **change))

    def test_snapshot(self):
        tools = json.loads((catalog.ROOT / "candidates" / "upstream.json").read_text("utf8"))
        self.assertEqual({t["repo_url"]: t["provenance"]["sha256"] for t in tools}, catalog.PACKAGES)
        formats = {"skill_md":"SKILL.md","mcp_json":"mcp.json","agent_plugin_v1":"plugin.json"}
        self.assertEqual(catalog.required_formats(catalog.revoked_versions()), {t["format_type"] for t in tools})
        cards = json.loads((catalog.ROOT / "candidates" / "cards.json").read_text("utf8"))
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
            self.assertEqual(card, catalog.card_for(t))
            family = {"skill_md": "S", "agent_plugin_v1": "P", "mcp_json": "M"}[t["format_type"]]
            self.assertRegex(card["security_tier"], rf"^{family}[012]-")
            if family == "S":
                risk = (card.get("script_review") or {}).get("risk")
                self.assertEqual(card["security_tier"][:2], {None: "S0", "low": "S1", "sensitive": "S2"}[risk])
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

    def test_withdrawn_services_can_be_removed(self):
        revoked = {rule["source"]["sha256"] for rule in catalog.RULES.values()}
        self.assertEqual(catalog.required_formats(revoked), {"skill_md"})

    def test_incomplete_snapshot_never_published(self):
        with patch.object(catalog, "collect", return_value=[]):
            self.assertRaises(ValueError, catalog.build)
