import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import sync


class SyncTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ready = self.root / "ready.json"
        self.rows = json.loads((sync.HERE / "reviews.json").read_bytes())
        tools = []
        self.evidence = []
        approvals = {}
        for row in self.rows:
            tools.append(dict(repo_url=row["repo_url"], format_type="skill_md",
                              extra_files=dict.fromkeys(row["files"][1:], ""),
                              provenance=dict(owner_id=1, repository_id=2)))
            self.evidence.append({k: row[k] for k in ("repo_url", "date", "sha256", "expectedContentHash", "skillId")})
            approvals["skills", row["skillId"].replace("/", "--") + ".json"] = {"skillId": row["skillId"]}
        for key, result in [
            ("adapter.api", {"login": "SerialNumber9"}),
            ("snapshot.download", "snapshot"),
            ("adapter.verified_tools", tools),
            ("adapter.convert", (approvals, self.evidence)),
            ("check_grade", None),
        ]:
            mock = patch("sync." + key, return_value=result)
            mock.start()
            self.addCleanup(mock.stop)

    def test_repeat_and_links(self):
        sync.refresh(self.root)
        first = self.ready.read_bytes()
        sync.refresh(self.root)
        self.assertEqual(first, self.ready.read_bytes())
        org = self.root / json.loads(first)["batch"] / "organization"
        reports = list((org / "reports").glob("*.md"))
        self.assertEqual(len(reports), 3)
        for report in reports:
            self.assertIn("https://serialnumber9.github.io/Lyrito-Registry/reports/", report.read_text())
            self.assertIn(report.name, (org / "REVIEWS.md").read_text())

    def test_wrong_account(self):
        sync.adapter.api.return_value = {"login": "wrong"}
        with self.assertRaises(ValueError):
            sync.refresh(self.root)
        sync.snapshot.download.assert_not_called()

    def test_hash_change_invalidates_old_batch(self):
        sync.refresh(self.root)
        self.evidence[0]["expectedContentHash"] = "0" * 12
        with self.assertRaises(ValueError):
            sync.refresh(self.root)
        self.assertFalse(self.ready.exists())

    def test_withdrawal_or_grade_change(self):
        for gate in (sync.adapter.convert, sync.check_grade):
            sync.refresh(self.root)
            gate.side_effect = ValueError("requires review")
            with self.assertRaises(ValueError):
                sync.refresh(self.root)
            self.assertFalse(self.ready.exists())
            gate.side_effect = None
