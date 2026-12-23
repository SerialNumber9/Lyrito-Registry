import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from adapter import GitHub, convert, stage


def blob(name, data):
    header = f"blob {len(data)}\0".encode()
    return {"path": "skills/demo/" + name, "type": "blob", "mode": "100644",
            "sha": hashlib.sha1(header + data).hexdigest()}


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.github = Mock()
        self.repo = {"full_name": "acme/tools", "id": 1, "owner": {"id": 2}}
        self.github.repository.return_value = self.repo
        self.tree = {"truncated": False, "tree": [blob("SKILL.md", b"abc")]}
        self.github.tree.return_value = self.tree
        self.ref = "a" * 40
        url = f"https://github.com/acme/tools/tree/{self.ref}/skills/demo"
        self.skill = {
            "repo_url": url, "name": "demo", "manifest_content": "abc",
            "extra_files": {"LICENSE-upstream.txt": "x"}, "format_type": "skill_md",
            "provenance": {"url": url, "repository_id": 1, "owner_id": 2, "sha256": "b" * 64},
        }
        self.row = {"repo_url": url, "sha256": "b" * 64, "date": "2024-02-29"}

    def run_conversion(self):
        return convert([self.skill], [self.row], self.github)

    def test_pinned_approval_separate_local_evidence_and_no_overwrite(self):
        approvals, evidence = self.run_conversion()
        self.github.tree.assert_called_once_with("acme/tools", self.ref)
        expected = {"skillId": "io.github.acme/demo", "date": "2024-02-29",
                    "source": {"url": "https://github.com/acme/tools.git",
                               "path": "skills/demo", "ref": self.ref}}
        self.assertEqual(approvals, {"io.github.acme/demo": expected})
        self.assertEqual(evidence[0]["expectedContentHash"], hashlib.sha256(b"SKILL.mdabc").hexdigest()[:12])
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "draft"
            stage(output, approvals, evidence)
            org = output / "organization"
            self.assertEqual(json.loads((org / "organization.json").read_bytes())["id"], "lyrito")
            self.assertEqual(json.loads((org / "skills/io.github.acme--demo.json").read_bytes()), expected)
            self.assertEqual(json.loads((output / "evidence.json").read_bytes()), evidence)
            self.assertFalse((org / "evidence.json").exists())
            with self.assertRaises(FileExistsError):
                stage(output, approvals, evidence)

    def test_sorted_nested_files_and_in_directory_license(self):
        self.skill["extra_files"]["docs/help.md"] = "说明\r\n"
        data = "说明\r\n".encode()
        self.tree["tree"] += [blob("docs/help.md", data), blob("LICENSE-upstream.txt", b"x")]
        _, evidence = self.run_conversion()
        digest = hashlib.sha256(b"LICENSE-upstream.txtxSKILL.mdabcdocs/help.md" + data)
        self.assertEqual(evidence[0]["expectedContentHash"], digest.hexdigest()[:12])

    def test_bad_selection_rejected_before_lookup(self):
        for rows in ([], [{**self.row, "date": "2023-02-29"}], [{**self.row, "date": "9999-01-01"}],
                     [{**self.row, "sha256": "c" * 64}], [{**self.row, "unreviewed": True}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                convert([self.skill], rows, self.github)
        self.github.repository.assert_not_called()

    def test_no_implicit_or_duplicate_approvals(self):
        with self.assertRaises(ValueError):
            convert([], [self.row], self.github)
        with self.assertRaises(ValueError):
            convert([self.skill], [self.row, self.row], self.github)
        for fmt in ("agent_plugin_v1", "mcp_json"):
            self.skill["format_type"] = fmt
            with self.assertRaises(ValueError):
                self.run_conversion()

    def test_mutable_ref_and_hidden_path(self):
        for url in (self.row["repo_url"].replace(self.ref, "main"), self.row["repo_url"].replace("/skills/", "/.skills/")):
            self.row["repo_url"] = self.skill["repo_url"] = self.skill["provenance"]["url"] = url
            with self.assertRaises(ValueError):
                self.run_conversion()

    def test_identity_change(self):
        for change in ({"id": 3}, {"owner": {"id": 4}}, {"full_name": "acme/moved"}):
            self.github.repository.return_value = {**self.repo, **change}
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.run_conversion()
        self.github.tree.assert_not_called()

    def test_incomplete_or_changed_tree(self):
        original = blob("SKILL.md", b"abc")
        for entries in ([], [blob("SKILL.md", b"changed")], [original, blob("unexpected", b"x")],
                        [original, original], [original, blob(".hidden", b"x")],
                        [{**original, "mode": "120000"}], [{**original, "type": "commit", "mode": "160000"}]):
            self.tree["tree"] = entries
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                self.run_conversion()
        self.tree.update(tree=[original], truncated=True)
        with self.assertRaises(ValueError):
            self.run_conversion()

    @patch("adapter.api", return_value={"login": "other"})
    def test_wrong_account(self, api):
        with self.assertRaises(ValueError):
            GitHub()
        api.assert_called_once_with("user")


if __name__ == "__main__":
    unittest.main()
