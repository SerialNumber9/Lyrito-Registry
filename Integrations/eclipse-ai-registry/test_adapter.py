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
        self.assertEqual(approvals, {("skills", "io.github.acme--demo.json"): expected})
        self.assertEqual(evidence[0]["expectedContentHash"], hashlib.sha256(b"SKILL.mdabc").hexdigest()[:12])
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "draft"
            stage(output, approvals, evidence)
            org = output / "organization"
            self.assertEqual(json.loads((org / "organization.json").read_bytes())["id"], "lyrito")
            self.assertEqual(json.loads((org / "skills/io.github.acme--demo.json").read_bytes()), expected)
            saved = json.loads((output / "evidence.json").read_bytes())
            self.assertRegex(saved[0].pop("reportUrl"), r"^https://serialnumber9\.github\.io/Lyrito-Registry/reports/[a-f0-9]{64}/$")
            self.assertEqual(saved, evidence)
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

    def manifest(self, fmt, filename, obj):
        data = json.dumps(obj)
        self.skill.update(format_type=fmt, manifest_content=data)
        self.tree["tree"] = [blob(filename, data.encode())]

    def test_plugin_checks_manifest_and_bundled_files(self):
        self.manifest("agent_plugin_v1", "plugin.json", {"name": "demo"})
        self.skill["extra_files"]["mcp.json"] = "{}"
        self.tree["tree"].append(blob("mcp.json", b"{}"))
        approvals, evidence = self.run_conversion()
        expected = {"pluginId": "io.github.acme/demo", "date": self.row["date"],
                    "source": {"url": "https://github.com/acme/tools.git",
                               "path": "skills/demo", "ref": self.ref}}
        self.assertEqual(approvals, {("plugins", "io.github.acme--demo.json"): expected})
        data = b"mcp.json{}plugin.json" + self.skill["manifest_content"].encode()
        self.assertEqual(evidence[0]["expectedContentHash"], hashlib.sha256(data).hexdigest()[:12])
        self.tree["tree"][1] = blob("mcp.json", b"changed")
        with self.assertRaises(ValueError):
            self.run_conversion()

    def test_plugin_identity_mismatch(self):
        self.manifest("agent_plugin_v1", "plugin.json", {"name": "different"})
        with self.assertRaises(ValueError):
            self.run_conversion()
        self.github.repository.assert_not_called()

    def setup_stdio(self, config):
        self.manifest("mcp_json", "mcp.json", {"mcpServers": {"demo": config}})
        self.row["serverId"] = "io.example/local"

    @patch("adapter.subprocess.Popen", side_effect=AssertionError("unexpected process"))
    def test_stdio_preserves_invocation_without_running_it(self, process):
        for config in (
            {"command": "demo-server"},
            {"type": "stdio", "command": "npx", "args": ["-y", "@example/demo@1.2.3",
             "--prebuilt=<database>", "--dir", "<folder>"], "env": {"API_KEY": "${DEMO_KEY}"},
             "cwd": "${PLUGIN_DATA}/cache"},
            {"command": "uvx", "args": ["demo-server==1.2.0"], "cwd": "./demo"},
            {"command": "node", "args": ["server.js"], "cwd": "${PLUGIN_ROOT}"},
            {"command": "python", "args": ["-m", "demo"], "cwd": "tools/demo"},
        ):
            with self.subTest(config=config):
                self.setup_stdio(config)
                approvals, evidence = self.run_conversion()
                expected = {"date": self.row["date"], "serverId": "io.example/local",
                            "config": {"type": "stdio", "serverKey": "demo", **config}}
                self.assertEqual(approvals, {("mcp", "io.example--local.json"): expected})
                self.assertEqual(evidence, [self.row])
        process.assert_not_called()

    def test_stdio_rejects_unsafe_or_ambiguous_config(self):
        for change in (
            {"command": None}, {"command": ""}, {"command": "npx demo"}, {"command": "/bin/demo"},
            {"command": "cmd.exe"}, {"command": "bash", "args": ["-c", "demo"]},
            {"command": "node", "args": ["-e", "demo"]}, {"type": None}, {"type": "sse"},
            {"url": "https://example.org"}, {"headers": {}}, {"shell": False},
            {"args": "--help"}, {"args": [1]}, {"args": ["${TOKEN}"]}, {"args": ["a\nb"]},
            {"args": ["--api-key=literal"]}, {"args": ["--token", "secret"]},
            {"args": ["../server.js"]}, {"args": ["--dir=/tmp"]},
            {"command": "npx"}, {"command": "npx", "args": ["-y", "demo@latest"]},
            {"command": "uvx", "args": ["demo"]},
            {"env": []}, {"env": {"KEY": "literal"}}, {"env": {"KEY": "${KEY:-secret}"}},
            {"env": {"A": "${A}", "a": "${A}"}}, {"env": {"BAD KEY": "${A}"}},
            {"cwd": None}, {"cwd": "/tmp"}, {"cwd": "C:\\local"}, {"cwd": "../escape"},
            {"cwd": "${HOME}"}, {"cwd": "${PLUGIN_DATA}/../escape"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.setup_stdio({"type": "stdio", "command": "demo", **change})
                self.run_conversion()

    def test_stdio_requires_exact_reviewed_blob(self):
        self.setup_stdio({"command": "demo"})
        self.tree["tree"][0]["sha"] = "0" * 40
        with self.assertRaises(ValueError):
            self.run_conversion()

    def setup_mcp(self, **changes):
        config = {"type": "streamable-http", "url": "https://demo.example/mcp",
                  "headers": {"x-mcp-toolset": "CostManagement", "Authorization": "Bearer ${TOKEN}"},
                  **changes}
        self.manifest("mcp_json", "mcp.json", {"mcpServers": {"demo": config}})
        self.row["serverId"] = "io.example/remote"
        return config

    def test_mcp_only_approves_config(self):
        for transport in ("streamable-http", "sse"):
            config = self.setup_mcp(type=transport)
            self.tree["tree"].append(blob("other.txt", b"not in scope"))
            approvals, evidence = self.run_conversion()
            expected = {"date": self.row["date"], "serverId": "io.example/remote",
                        "config": {"serverKey": "demo", **config}}
            self.assertEqual(approvals, {("mcp", "io.example--remote.json"): expected})
            self.assertEqual(evidence, [self.row])
            with tempfile.TemporaryDirectory() as temp:
                out = Path(temp) / "out"
                stage(out, approvals, evidence)
                file = out / "organization/mcp/io.example--remote.json"
                self.assertEqual(json.loads(file.read_bytes()), expected)

    def test_mcp_requires_explicit_unique_server_id(self):
        self.setup_mcp()
        for identifier in (None, "demo", "io.example/../bad", "io.example/a/b"):
            row = {**self.row, "serverId": identifier}
            if identifier is None:
                del row["serverId"]
            with self.subTest(identifier=identifier), self.assertRaises(ValueError):
                convert([self.skill], [row], self.github)
        self.github.repository.assert_not_called()
        with self.assertRaises(ValueError):
            convert([self.skill], [self.row, {**self.row, "serverId": "io.example/alias"}], self.github)

    def test_mcp_rejects_unsupported_options_and_literal_credentials(self):
        for change in ({"type": "stdio"}, {"type": "ws"}, {"command": "demo"},
                       {"url": "http://demo.example"}, {"url": "https://user@demo.example"},
                       {"url": "https://demo.example/?key=secret"}, {"url": "https://a..b"},
                       {"url": "https://demo.example:65536"}, {"headers": {"Authorization": "Bearer secret"}},
                       {"headers": {"X-Key": "${TOKEN}", "x-key": "${TOKEN}"}}):
            self.setup_mcp(**change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.run_conversion()

    def test_mcp_rejects_ambiguous_or_changed_source(self):
        config = self.setup_mcp()
        original = self.tree["tree"][0]
        for entries in ([], [blob("mcp.json", b"changed")], [{**original, "mode": "120000"}]):
            self.tree["tree"] = entries
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                self.run_conversion()
        self.manifest("mcp_json", "mcp.json", {"mcpServers": {"demo": config, "extra": config}})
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
