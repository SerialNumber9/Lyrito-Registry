from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import stat
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from cryptography.exceptions import InvalidSignature
from Integrations.langbot import LangBotSkills, ReviewCache, review_cache

URL = "https://github.com/example/repo/tree/" + "a" * 40 + "/skills/demo"
ITEM = dict(type="skill", repository=URL, author="owner", name="demo",
            latest_version="1", version_digest="b" * 64)
FILES = {"SKILL.md": "hello", "docs/a.md": "ok"}
TOOL = dict(format_type="skill_md", repo_url=URL, provenance={"sha256": ITEM["version_digest"]},
            manifest_content="hello", extra_files={"docs/a.md": "ok"})


def archive(files, prefix=""):
    buf = BytesIO()
    with ZipFile(buf, "w", ZIP_DEFLATED) as z:
        for path, text in files.items():
            z.writestr(prefix + path if isinstance(path, str) else path, text)
    return buf.getvalue()


class AdapterTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.expires = int(time.time()) + 5000
        (self.root / "sources.json").write_text(json.dumps(
            {"payload": json.dumps({"expires": self.expires})}))
        for key, value in [("verified_tools", [TOOL]), ("notice", None), ("tool_tier", "S0-test")]:
            mock = patch.object(review_cache, key, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)
        self.cache = ReviewCache(self.root / "state")
        self.api = LangBotSkills(self.cache)
        self.cache.refresh(self.root)

    def test_binding(self):
        repo = URL.split("/tree")[0]
        raw = dict(ITEM, repository=repo, version_digest="untrusted")
        mapping = {("owner", "demo", "1", repo): (URL, ITEM["version_digest"])}
        self.assertEqual(self.api.bind(raw, mapping), ITEM)
        for k in ("author", "name", "latest_version", "repository"):
            item = self.api.bind(dict(raw, **{k: "other"}), mapping)
            self.assertEqual(self.api.preview(item), {"status": "no_match"})
        wrong = {next(iter(mapping)): (URL.replace("example", "other"), ITEM["version_digest"])}
        self.assertNotIn("version_digest", self.api.bind(raw, wrong))

    def test_ambiguous(self):
        review_cache.verified_tools.return_value = [dict(TOOL, extra_files={"write/SKILL.md": "x"})]
        self.assertEqual(self.cache.refresh(self.root), 0)
        self.assertEqual(self.api.preview(ITEM), {"status": "no_match"})

    def test_preview(self):
        with patch.object(review_cache, "download", side_effect=AssertionError):
            self.assertEqual(self.api.preview(ITEM)["status"], "record_match")
            for fields, status in [
                (dict(type="plugin"), "unsupported"), (dict(version_digest=None), "no_match"),
                (dict(repository=URL.split("/tree")[0]), "no_match"),
                (dict(repository=URL + "2"), "no_match"),
                (dict(version_digest="wrong"), "mismatch"),
            ]:
                self.assertEqual(self.api.preview(dict(ITEM, **fields)), {"status": status})

    def test_install(self):
        for prefix in ("", "demo/"):
            data = archive(FILES, prefix)
            for item in (ITEM, dict(ITEM, version_digest=None)):
                self.assertEqual(self.api.verify_install(item, item.copy(), data)["status"], "files_match")
            for key in ITEM:
                self.assertEqual(self.api.verify_install(ITEM, dict(ITEM, **{key: "other"}), data),
                                 {"status": "changed"})

    def test_mismatch(self):
        link = ZipInfo("docs/a.md")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for data in [None, b"bad", archive(FILES, "a/b/"), archive(FILES, "../"),
                     archive({"SKILL.md": "hello", link: "ok"}), archive({"SKILL.md": "hello"}),
                     *[archive({**FILES, k: "x"}) for k in
                       ("SKILL.md", "docs/a.md", "run.py", "skill.md", "../x", "/x", "other\\a.md")]]:
            self.assertEqual(self.api.verify_zip(ITEM, data), {"status": "mismatch"})

    def test_size(self):
        with patch("Integrations.langbot.adapter.MAX_BYTES", 500):
            self.assertEqual(self.api.verify_zip(ITEM, archive({"SKILL.md": "x"*2000})),
                             {"status": "mismatch"})

    def test_expiration(self):
        for clock, now in [("time", self.expires), ("monotonic", time.monotonic()+4000)]:
            with patch.object(review_cache.time, clock, return_value=now):
                self.assertEqual(self.api.preview(ITEM), {"status": "unavailable"})

    def test_refresh_failure(self):
        review_cache.verified_tools.side_effect = ValueError
        with self.assertRaises(ValueError):
            self.cache.refresh(self.root)
        self.assertEqual(self.api.preview(ITEM), {"status": "unavailable"})

    def test_withdrawn_mid_read(self):
        def withdraw(*args):
            review_cache.verified_tools.return_value = []
            self.cache.refresh(self.root)
            return True

        with patch("Integrations.langbot.adapter._matches", side_effect=withdraw):
            self.assertEqual(self.api.verify_zip(ITEM, archive(FILES)), {"status": "no_match"})

    def test_script(self):
        review_cache.tool_tier.return_value = "S1-test"
        self.assertEqual(self.cache.refresh(self.root), 0)
        review_cache.notice.return_value = dict(scripts=["run.py"], permissions=[], risk="low")
        self.cache.refresh(self.root)
        self.api.preview(ITEM)["script_review"]["permissions"].append("bad")
        self.assertEqual(self.api.preview(ITEM)["script_review"]["permissions"], [])


@unittest.skipUnless(os.getenv("LYRITO_TEST_SNAPSHOT"), "provide a signed SDK snapshot")
class SnapshotTest(unittest.TestCase):
    def test_signed_roundtrip(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            shutil.copytree(os.environ["LYRITO_TEST_SNAPSHOT"], root)
            cache = ReviewCache(Path(tmp) / "checkpoint")
            count = cache.refresh(root)
            self.assertGreater(count, 0)
            api = LangBotSkills(cache)
            checked = 0
            for tool in review_cache.verified_tools(root, cache.state):
                if tool["format_type"] != "skill_md":
                    continue
                listing = dict(type="skill", repository=tool["repo_url"],
                               version_digest=tool["provenance"]["sha256"])
                if api.preview(listing)["status"] != "record_match":
                    continue
                data = archive({"SKILL.md": tool["manifest_content"], **tool["extra_files"]})
                self.assertEqual(api.verify_zip(listing, data)["status"], "files_match", listing)
                checked += 1
            self.assertEqual(checked, count)
            feed = root / "public/feed.json"
            envelope = json.loads(feed.read_bytes())
            envelope["payload"] += " "
            feed.write_bytes(json.dumps(envelope).encode())
            with self.assertRaises((ValueError, InvalidSignature)):
                cache.refresh(root)
            self.assertEqual(api.preview(listing), {"status": "unavailable"})
            print("Verified Skill fixtures:", checked)
