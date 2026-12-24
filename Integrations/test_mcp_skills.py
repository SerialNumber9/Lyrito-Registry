"""Optional tests: install the MCP dependencies first."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from importlib.util import find_spec

if not find_spec("mcp") or not find_spec("registry"):
    raise unittest.SkipTest("requires MCP SDK and installed Lyrito SDK")

import anyio
from mcp import Client, StdioServerParameters
from mcp.extensions.skills.client import SkillsClientExtension
from mcp_skills import build, Provider


def row(digit="a", **files):
    return dict(name="demo", extra_files=files,
                manifest_content=f"---\nname: demo\ndescription: Example\n---\n{digit}",
                provenance=dict(sha256=digit * 64, url="https://example.org/demo"))


class SkillsTest(unittest.TestCase):
    def test_whole_package(self):
        for path in ["setup.py", "../other.md", "nested/SKILL.md", "skill.md"]:
            self.assertFalse(build([row(**{path: "text"})]).files)
        self.assertFalse(build([row()], ["missing"]).files)
        with self.assertRaises(ValueError):
            build([row(), row("b")])

    def test_refresh(self):
        async def exercise():
            provider = Provider(None, None)
            provider.load = Mock(side_effect=[build([row()]), ValueError("invalid signature"),
                                              build([row("b")]), build([])])
            first = await provider.get(None)
            self.assertIs(first, await provider.get(None))
            provider.expires = 0
            with self.assertRaises(ValueError):
                await provider.get(None)
            second = await provider.get(None)
            self.assertTrue(first.resources.keys().isdisjoint(second.resources))
            provider.expires = 0
            self.assertFalse((await provider.get(None)).resources)
        anyio.run(exercise)

    @unittest.skipUnless(os.getenv("LYRITO_TEST_SNAPSHOT"), "requires signed snapshot")
    def test_stdio(self):
        async def exercise(state):
            params = StdioServerParameters(command=sys.executable,
                args=[str(Path(__file__).with_name("mcp_skills.py")), "--root",
                      os.environ["LYRITO_TEST_SNAPSHOT"], "--state", state],
                env={"PYTHONPATH": os.environ.get("PYTHONPATH", "")})
            async with Client(params, extensions=[SkillsClientExtension()],
                              read_timeout_seconds=90) as client:
                api = client.extension(SkillsClientExtension)
                entries = (await api.list_skills()).skills
                item = next(s for s in entries if len(s.resources) > 1)
                self.assertEqual((await api.get_skill(item.uri)).skill, item)
                await api.read_file(item)
                prefix = item.uri.removesuffix("SKILL.md")
                path = next(r.uri for r in item.resources if r.uri != item.uri)
                from urllib.parse import unquote
                await api.read_file(item, unquote(path.removeprefix(prefix)))
                self.assertIn(item.meta["serialnumber9.github.io/lyrito"]["packageSha256"], item.uri)
        with TemporaryDirectory() as tmp:
            anyio.run(exercise, str(Path(tmp) / "state.json"))


if __name__ == "__main__":
    unittest.main()
