"""Exercise discovery, metadata and verified reads against a running loopback server."""
import anyio
from mcp import Client
from mcp.extensions.skills.client import SkillsClientExtension


async def check():
    async with Client("http://127.0.0.1:8000/mcp", extensions=[SkillsClientExtension()],
                      read_timeout_seconds=180) as client:
        api = client.extension(SkillsClientExtension)
        rows = (await api.list_skills()).skills
        if not rows:
            raise ValueError("No matching compatible Skills")
        entry = (await api.get_skill(rows[0].uri)).skill
        if entry != rows[0]:
            raise ValueError("Discovery and lookup differ")
        await api.read_file(entry)
        print(len(rows), entry.uri, entry.meta)


if __name__ == "__main__":
    anyio.run(check)
