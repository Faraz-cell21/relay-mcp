import unittest

from app.tools.local_tools import LOCAL_TOOLS
from app.tools.registry import ToolRegistry


class ToolRegistryTests(unittest.TestCase):
    def test_lookup_and_list_registered_tools(self):
        registry = ToolRegistry(LOCAL_TOOLS)
        self.assertEqual(registry.available(), LOCAL_TOOLS)
        self.assertIs(registry.get("count_words"), LOCAL_TOOLS[0])
        self.assertIsNone(registry.get("missing"))

    def test_duplicate_registration_preserves_original_tool(self):
        registry = ToolRegistry(LOCAL_TOOLS)
        with self.assertRaisesRegex(ValueError, "already registered"):
            registry.register(LOCAL_TOOLS[0])
        self.assertEqual(registry.available(), LOCAL_TOOLS)
