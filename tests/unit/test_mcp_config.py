import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from app.mcp.config import load_mcp_config


class MCPConfigTests(unittest.TestCase):
    def test_valid_config_uses_current_python_and_defaults_to_denied(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "servers.json"
            path.write_text('{"servers":[{"name":"fixture","command":"{python}"}]}')
            server, = load_mcp_config(path)
        self.assertEqual(server.executable, sys.executable)
        self.assertEqual(server.args, [])
        self.assertFalse(server.approved)

    def test_invalid_config_is_rejected(self):
        valid = {"name": "fixture", "command": "{python}"}
        for servers in ([valid, valid], [{**valid, "approved": "true"}], [{**valid, "command": " "}]):
            with self.subTest(servers=servers), TemporaryDirectory() as directory:
                path = Path(directory) / "servers.json"
                path.write_text(json.dumps({"servers": servers}))
                with self.assertRaises(ValueError):
                    load_mcp_config(path)
