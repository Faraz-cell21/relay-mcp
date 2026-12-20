import json
import unittest
from unittest.mock import Mock

from app.tools.executor import ToolExecutor
from app.tools.local_tools import WordCountArguments
from app.tools.registry import ToolRegistry
from app.tools.schemas import Tool, ToolRequest


class ToolExecutorTests(unittest.TestCase):
    def setUp(self):
        self.handler = Mock(return_value=2)
        tool = Tool("counter", "Count words.", WordCountArguments, self.handler, approved=True)
        self.executor = ToolExecutor(ToolRegistry((tool,)))

    def test_valid_arguments_reach_handler(self):
        result = self.executor.execute(ToolRequest("call", "counter", '{"text":"one two"}'))
        self.handler.assert_called_once_with(text="one two")
        self.assertEqual(result.call_id, "call")
        self.assertEqual(json.loads(result.content), {"result": 2})

    def test_invalid_arguments_never_reach_handler(self):
        for arguments in ("{", "[]", "{}", '{"text":3}', '{"text":"ok","extra":true}'):
            with self.subTest(arguments=arguments):
                result = self.executor.execute(ToolRequest("call", "counter", arguments))
                self.assertEqual(json.loads(result.content), {"error": "Invalid tool arguments."})
        self.handler.assert_not_called()

    def test_unknown_tool_returns_an_error(self):
        result = self.executor.execute(ToolRequest("call", "missing", "{}"))
        self.assertEqual(json.loads(result.content), {"error": "Unknown tool."})
        self.handler.assert_not_called()

    def test_handler_exception_returns_generic_error(self):
        self.handler.side_effect = RuntimeError("private details")
        result = self.executor.execute(ToolRequest("call", "counter", '{"text":"ok"}'))
        self.assertEqual(json.loads(result.content), {"error": "Tool execution failed."})
