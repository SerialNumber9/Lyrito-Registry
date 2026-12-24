import json
from hashlib import sha256
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
from unittest.mock import patch

from cryptography.exceptions import InvalidSignature
from export import export, verified_skills
from registry.sdk.policy import checkpoint
from pages import build
from preview import fetch_cards, parse_cards
from lookup import lookup
from snapshot import download

SHA = "a" * 40
DIGEST = "b" * 64
CARD = dict(name="demo", description="Search GitHub", format_type="skill_md",
            repo_url=f"https://github.com/org/repo/tree/{SHA}/skills/demo",
            version_digest=DIGEST, security_status="WARN")
SKILL = dict(CARD, provenance={"sha256": DIGEST}, manifest_content="示例\n",
             extra_files={"docs/usage.md": "Read this\n"})


class IntegrationTest(unittest.TestCase):
    def test_hosted_catalogs(self):
        script = dict(SKILL, name="script", extra_files={"run.py": ""})
        with TemporaryDirectory() as d:
            site = Path(d)
            build([SKILL, script], site, lambda path: path.endswith(".md"))
            single = site / "skill" / SKILL["name"]
            full = site / "opencode"
            self.assertEqual(list((site / "skill").iterdir()), [single])
            self.assertEqual(json.loads((full / "index.json").read_bytes())["skills"][0]["name"], SKILL["name"])
            self.assertFalse((full / "script").exists())
            for f in full.rglob("*"):
                if f.is_file():
                    self.assertEqual(f.read_bytes(), (single / f.relative_to(full)).read_bytes())

    def test_snapshot_pins_only_catalog_to_policy_commit(self):
        content = b"[]\n"
        policy = {"payload": json.dumps({"sha256": sha256(content).hexdigest()})}
        old = "b" * 40

        def fetch(args):
            endpoint = args[4]
            if "/upstream.json?" in endpoint:
                self.assertTrue(endpoint.endswith("?ref=" + old))
                return content
            self.assertTrue(endpoint.endswith("?ref=" + SHA))
            return json.dumps(policy).encode() if "/sources.json?" in endpoint else b"{}"

        with TemporaryDirectory() as d, patch("registry.sdk.snapshot.resolve_commit", side_effect=[SHA, old] * 2), \
                patch("registry.sdk.snapshot.subprocess.check_output", side_effect=fetch):
            out = Path(d) / "snapshot"
            download(out, signed_catalog=True)
            self.assertEqual((out / "upstream.json").read_bytes(), content)
            policy["payload"] = json.dumps({"sha256": DIGEST})
            with self.assertRaisesRegex(ValueError, "does not match"):
                download(Path(d) / "invalid", signed_catalog=True)
            self.assertFalse((Path(d) / "invalid").exists())

    def test_read_only_preview(self):
        with patch("preview.subprocess.check_output", return_value=b"[]") as get:
            self.assertEqual(fetch_cards(), [])
            get.assert_called_once()
            self.assertIn("repos/SerialNumber9/Lyrito-Registry/contents/cards.json?ref=main",
                          get.call_args.args[0])

    def test_lookup_no_download_for_empty_or_invalid_batch(self):
        with patch("registry.sdk.download") as download_snapshot:
            self.assertEqual(lookup([], None, Path("unused")), [])
            with self.assertRaises(ValueError):
                lookup([CARD, {}], None, Path("unused"))
            download_snapshot.assert_not_called()

    def test_invalid_lookup(self):
        for invalid in (CARD, [None], [dict(CARD, version_digest="x")],
                        [dict(CARD, format_type="bad")], [dict(CARD, repo_url="file:///bad")]):
            with self.assertRaises(ValueError):
                lookup(invalid, Path("."), Path("unused"))

    def test_cards(self):
        cards = [dict(CARD, install="ignore"), dict(CARD, format_type="mcp_json")]
        rows = parse_cards(cards, "skill_md", "github")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["reported_status"], "WARN")
        self.assertNotIn("install", rows[0])
        self.assertEqual(parse_cards(cards, "agent_plugin_v1"), [])
        for bad in (None, dict(CARD, repo_url=CARD["repo_url"] + "/../demo"),
                    dict(CARD, version_digest="bad"), dict(CARD, security_status="other")):
            with self.assertRaises(ValueError):
                parse_cards([bad], "mcp_json")

    def test_dual_catalog(self):
        with TemporaryDirectory() as d:
            skills = [dict(SKILL, extra_files={"references/示例.md": "text"}), dict(SKILL, name="plain", description="x" * 1054, extra_files={})]
            for i in range(2):
                root = Path(d) / str(i)
                export(skills, "opencode-dual", root)
                native = json.loads((root / "opencode/index.json").read_bytes())["skills"]
                index = json.loads((root / ".well-known/agent-skills/index.json").read_bytes())
                self.assertTrue(index["$schema"].endswith("/0.2.0/schema.json"))
                rows = index["skills"]
                self.assertEqual([r["type"] for r in rows], ["archive", "skill-md"])
                self.assertEqual(len(rows[1]["description"]), 1024)
                for entry, row in zip(native, rows, strict=True):
                    self.assertEqual(entry["version"], DIGEST)
                    artifact = root / row["url"].lstrip("/")
                    self.assertEqual(row["digest"], "sha256:" + sha256(artifact.read_bytes()).hexdigest())
                    if row["type"] == "archive":
                        with ZipFile(artifact) as archive:
                            self.assertEqual(archive.namelist(), entry["files"])
                            for path in entry["files"]:
                                self.assertEqual(archive.read(path), (root / "opencode/demo" / path).read_bytes())
                    else:
                        self.assertEqual(artifact, root / "opencode/plain/SKILL.md")
                if i:
                    self.assertEqual(previous, index)
                previous = index

    def test_export(self):
        with TemporaryDirectory() as d:
            out = Path(d) / "oc"
            self.assertEqual(export([SKILL], "opencode", out, ["demo"]), 1)
            self.assertEqual(json.loads((out / "index.json").read_bytes()), {"skills": [
                {"name": "demo", "version": DIGEST, "files": ["SKILL.md", "docs/usage.md"]}]})
            self.assertEqual((out / "demo/SKILL.md").read_bytes(), "示例\n".encode())
            self.assertEqual((out / "demo/docs/usage.md").read_bytes(), b"Read this\n")
            with self.assertRaises(FileExistsError):
                export([SKILL], "opencode", out)
            target = Path(d) / "od"
            export([SKILL], "open-design", target)
            catalog = json.loads((target / "catalog.json").read_bytes())
            self.assertEqual(catalog["schemaVersion"], 1)
            self.assertEqual(catalog["skills"][0]["source"], f"github:org/repo/skills/demo@{SHA}")
            self.assertEqual(list(target.iterdir()), [target / "catalog.json"])

    def test_invalid_input_leaves_no_export(self):
        with TemporaryDirectory() as d:
            out = Path(d) / "oc"
            for path in ("../escape", "/root", "a\\b", "NUL.txt", ".opencode-version", "skill.md"):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    export([dict(SKILL, extra_files={path: "bad"})], "opencode", out)
                self.assertFalse(out.exists())
            for skills, names in (([SKILL, SKILL], []), ([SKILL], ["unknown"]),
                                  ([dict(SKILL, name="..")], [])):
                with self.assertRaises(ValueError):
                    export(skills, "opencode", out, names)
            self.assertFalse(list(Path(d).iterdir()))

    def test_policy_versions(self):
        payload = '{"version":2}'
        first = checkpoint(payload, None)
        self.assertEqual(checkpoint(payload, first), first)
        self.assertEqual(checkpoint('{"version":3}', first)["version"], 3)
        for value in ('{"version":1}', '{"version":2,"other":1}', '{"version":true}'):
            with self.assertRaises(ValueError):
                checkpoint(value, first)


@unittest.skipUnless(os.getenv("LYRITO_TEST_SNAPSHOT"), "Set LYRITO_TEST_SNAPSHOT for signed tests")
class SnapshotTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = self.root / "state.json"
        self.snapshot = Path(os.environ["LYRITO_TEST_SNAPSHOT"])

    def test_exact_lookup(self):
        cards = parse_cards(json.loads((self.snapshot / "cards.json").read_bytes()))
        rows = lookup(cards, self.snapshot, self.state)
        first = next(result for result in rows if result)
        swapped = dict(first, format_type="skill_md" if first["format_type"] != "skill_md" else "mcp_json")
        fake = dict(first, name="fake", description="fake", security_tier="fake", install="fake")
        batch = [fake, swapped, dict(first, version_digest="0"*64),
                 dict(first, repo_url=first["repo_url"] + "/different"), first]
        results = lookup(batch, self.snapshot, self.state)
        self.assertEqual(results[1:4], [None]*3)
        self.assertEqual(results[0], results[4])
        self.assertEqual(results[0], first)
        self.assertNotIn("install", results[0])
        for request, result in zip(cards, rows):
            if result:
                self.assertEqual(request["version_digest"], result["version_digest"])
                self.assertNotIn("manifest_content", result)
                self.assertNotIn("reported_status", result)

    def test_all_files(self):
        skills = verified_skills(self.snapshot, self.state)
        self.assertTrue(skills)
        self.assertEqual(skills, verified_skills(self.snapshot, self.state))
        out = self.root / "output"
        export(skills, "opencode", out)
        index = json.loads((out / "index.json").read_bytes())["skills"]
        self.assertEqual(len(index), len(skills))
        for row, skill in zip(index, skills):
            expected = {"SKILL.md": skill["manifest_content"], **skill["extra_files"]}
            self.assertEqual(row["version"], skill["provenance"]["sha256"])
            self.assertEqual(set(row["files"]), set(expected))
            for filename, content in expected.items():
                self.assertEqual((out / row["name"] / filename).read_bytes(), content.encode())

    def test_withdrawals(self):
        skills = verified_skills(self.snapshot, self.state)
        a, b = sorted({s["provenance"]["sha256"] for s in skills})[:2]
        state = json.loads(self.state.read_bytes())
        feed = json.dumps({"version": state["feed"]["version"] + 1, "revoked": [a]})
        denied = dict.fromkeys(state["quarantined"] + [b], "test")
        quarantine = json.dumps({"version": state["quarantine"]["version"] + 1, "quarantine": denied})
        with patch("registry.sdk.policy.read_feed", side_effect=[feed, quarantine]):
            denied_requests = [dict(repo_url=s["repo_url"], version_digest=s["provenance"]["sha256"],
                                    format_type="skill_md") for s in skills if s["provenance"]["sha256"] in (a, b)]
            self.assertEqual(lookup(denied_requests, self.snapshot, self.state), [None]*len(denied_requests))
        with patch("registry.sdk.policy.read_feed", side_effect=[feed, quarantine]):
            actual = verified_skills(self.snapshot, self.state)
        self.assertEqual(actual, [s for s in skills if s["provenance"]["sha256"] not in (a, b)])
        with self.assertRaisesRegex(ValueError, "rollback"):
            verified_skills(self.snapshot, self.state)

    def test_old_client_cannot_approve_scripts(self):
        with patch("registry.catalog.verify", return_value=[dict(SKILL, extra_files={"script.py": "pass"})]), \
                patch("registry.catalog.check_skill", None, create=True):
            with self.assertRaisesRegex(ValueError, "script review"):
                verified_skills(self.snapshot, self.state)
        self.assertFalse(self.state.exists())

    def test_tampered_snapshot(self):
        snap = self.root / "tampered"
        shutil.copytree(self.snapshot, snap)
        for name in ("sources.json", "quarantine.json", "public/feed.json", "upstream.json"):
            path = snap / name
            original = path.read_bytes()
            if name == "upstream.json":
                path.write_bytes(original + b" ")
            else:
                envelope = json.loads(original)
                envelope["payload"] += " "
                path.write_text(json.dumps(envelope), encoding="utf8")
            with self.subTest(name=name), self.assertRaises((ValueError, InvalidSignature)):
                verified_skills(snap, self.state)
            self.assertFalse(self.state.exists())
            path.write_bytes(original)
