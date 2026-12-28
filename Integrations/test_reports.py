import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import reports
from report_link import report_url

URL = "https://github.com/org/repo/tree/" + "a"*40 + "/demo"
D = "b"*64
TOOL = dict(name="<script>alert(1)</script>", format_type="skill_md", repo_url=URL,
            provenance=dict(sha256=D, owner_id=1, repository_id=2),
            manifest_content="demo", extra_files={"ref.md": "reference"})


class ReportTests(unittest.TestCase):
    def test_identity(self):
        link = report_url(URL, D)
        self.assertEqual(link, report_url(URL, D))
        self.assertNotEqual(link, report_url(URL+"2", D))
        self.assertNotEqual(link, report_url(URL, "a"*64))
        for url, digest in [(URL, D[:12]), (URL.replace("a"*40, "main"), D),
                            (URL+"/../x", D), ("javascript:demo", D)]:
            with self.assertRaises(ValueError):
                report_url(url, digest)

    def test_status(self):
        pin = URL, D
        state = dict(revoked=[], quarantined=[])
        self.assertEqual(reports.availability(pin, {pin}, state), "listed")
        self.assertEqual(reports.availability(pin, set(), state), "archived")
        self.assertEqual(reports.availability(pin, {pin}, None), "unverified")
        state["quarantined"].append(D)
        self.assertEqual(reports.availability(pin, {pin}, state), "quarantined")
        state["revoked"].append(D)
        self.assertEqual(reports.availability(pin, {pin}, state), "withdrawn")

    def test_review(self):
        item = reports.record(TOOL, "c"*40, 3, "archived", "today")
        self.assertEqual(len(item["files"]), 2)
        html = reports.detail(item)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("reference", html)
        self.assertIn("ARCHIVED", html)

    def test_script_scope(self):
        with patch.object(reports, "notice", return_value=dict(
                scripts=["helper.py"], risk="low", permissions="<read>")):
            item = reports.record(TOOL, "c"*40, 3, "listed", "today")
        self.assertIn("&lt;read&gt;", reports.detail(item))
        self.assertIn("helper.py", reports.detail(item))

    def test_unavailable(self):
        with TemporaryDirectory() as tmp, patch.object(reports, "history", return_value=[
                (TOOL, "c"*40, 3)]), patch.object(reports, "verified_tools", side_effect=ValueError):
            site = Path(tmp) / "site"
            self.assertFalse(reports.build(Path(tmp) / "state", site))
            row, = json.loads((site / "index.json").read_bytes())
            self.assertEqual(row["availability"], "unverified")
            folder = site / row["report_url"].split("/")[-2]
            self.assertTrue((folder / "report.json").exists())
            self.assertIn("UNVERIFIED", (folder / "index.html").read_text(encoding="utf8"))
            self.assertNotIn("<script>alert", (site / "index.html").read_text(encoding="utf8"))

    def test_shallow(self):
        with patch.object(reports, "git", return_value=b"true"):
            with self.assertRaises(ValueError):
                list(reports.history())
