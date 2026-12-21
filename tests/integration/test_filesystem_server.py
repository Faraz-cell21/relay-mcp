import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import Client, StdioServerParameters


class FilesystemServerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.parent = Path(directory.name)
        self.root = self.parent / "reports"
        self.root.mkdir()

    def connect(self, root=None):
        server = StdioServerParameters(command=sys.executable, args=[
            "-m", "app.mcp.servers.filesystem_server", "--root", str(root or self.root),
        ])
        return Client(server, mode="legacy", read_timeout_seconds=10)

    async def test_create_and_replace_a_nested_utf8_report(self):
        nested = self.root / "nested"
        nested.mkdir()
        async with self.connect() as client:
            tools = await client.list_tools()
            self.assertEqual([tool.name for tool in tools.tools], ["write_file"])
            for content in ("# Original\n", "# Café ☕\n"):
                result = await client.call_tool(
                    "write_file", {"path": "nested/report.md", "content": content}
                )
                self.assertFalse(result.is_error, result.content)
                self.assertEqual(result.structured_content, {"path": "nested/report.md"})
                self.assertEqual((nested / "report.md").read_text(encoding="utf-8"), content)
        self.assertEqual(list(nested.iterdir()), [nested / "report.md"])

    async def test_rejects_absolute_paths_traversal_and_symlinks(self):
        outside = self.parent / "outside.md"
        outside.write_text("original", encoding="utf-8")
        (self.root / "link.md").symlink_to(outside)
        (self.root / "linkdir").symlink_to(self.parent, target_is_directory=True)
        (self.root / "dangling.md").symlink_to(self.parent / "new.md")
        async with self.connect() as client:
            for path in (
                str(outside), "../outside.md", "link.md", "linkdir/outside.md",
                "dangling.md", "missing/report.md", ".", "report.md/",
            ):
                with self.subTest(path=path):
                    result = await client.call_tool("write_file", {"path": path, "content": "changed"})
                    self.assertTrue(result.is_error, result.content)
        self.assertEqual(outside.read_text(encoding="utf-8"), "original")
        self.assertFalse((self.parent / "new.md").exists())
        self.assertEqual(
            {item.name for item in self.root.iterdir()}, {"link.md", "linkdir", "dangling.md"}
        )

    async def test_rejects_a_symlink_as_the_configured_root(self):
        link = self.parent / "root-link"
        link.symlink_to(self.root, target_is_directory=True)
        async with self.connect(link) as client:
            result = await client.call_tool("write_file", {"path": "new.md", "content": "changed"})
            self.assertTrue(result.is_error, result.content)
        self.assertEqual(list(self.root.iterdir()), [])
