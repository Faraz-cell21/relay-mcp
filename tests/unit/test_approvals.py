import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from app.approvals.manager import ApprovalManager
from app.approvals.policies import ApprovalDecision, load_approval_policies
from app.tools.executor import ToolExecutor
from app.tools.local_tools import WordCountArguments
from app.tools.registry import ToolRegistry
from app.tools.schemas import Tool, ToolRequest


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.policy_path = Path(directory.name) / "approvals.yaml"
        self.handler = Mock(return_value=2)

    def policies(self, yaml):
        self.policy_path.write_text(yaml, encoding="utf-8")
        return load_approval_policies(self.policy_path)

    def executor(self, rule, confirm, approved=True, ask_by_default=False):
        tool = Tool(
            "counter", "Count words.", WordCountArguments, self.handler,
            approved=approved, ask_by_default=ask_by_default,
        )
        policies = self.policies(f"counter: {rule}\n" if rule else "{}")
        return ToolExecutor(ToolRegistry((tool,)), ApprovalManager(policies, confirm))

    def test_allow_runs_without_prompt(self):
        confirm = Mock()
        executor = self.executor("allow", confirm, ask_by_default=True)
        result = executor.execute(ToolRequest("call", "counter", '{"text":"one two"}'))
        self.assertEqual(json.loads(result.content), {"result": 2})
        self.handler.assert_called_once_with(text="one two")
        confirm.assert_not_called()

    def test_deny_and_server_trust_gate_take_effect_without_prompt(self):
        confirm = Mock()
        for rule, approved in (("deny", True), ("allow", False), ("ask", False)):
            with self.subTest(rule=rule, approved=approved):
                executor = self.executor(rule, confirm, approved)
                result = executor.execute(ToolRequest("call", "counter", '{"text":"one"}'))
                self.assertEqual(json.loads(result.content), {"error": "Tool execution denied."})
        confirm.assert_not_called()
        self.handler.assert_not_called()

    def test_ask_validates_then_requests_fresh_confirmation_for_each_call(self):
        confirm = Mock(side_effect=[True, False])
        executor = self.executor("ask", confirm)
        result = executor.execute(ToolRequest("call", "counter", '{"text":1}'))
        self.assertEqual(json.loads(result.content), {"error": "Invalid tool arguments."})
        confirm.assert_not_called()

        request = ToolRequest("call", "counter", '{"text":"one two"}')
        self.assertEqual(json.loads(executor.execute(request).content), {"result": 2})
        self.assertEqual(
            json.loads(executor.execute(request).content), {"error": "Tool execution denied."}
        )
        self.assertEqual(confirm.call_count, 2)
        confirm.assert_called_with("counter", {"text": "one two"})
        self.handler.assert_called_once_with(text="one two")

    def test_default_ask_fails_closed_without_confirmation(self):
        for confirm in (None, Mock(side_effect=EOFError)):
            with self.subTest(confirm=confirm):
                executor = self.executor(None, confirm, ask_by_default=True)
                result = executor.execute(ToolRequest("call", "counter", '{"text":"one"}'))
                self.assertEqual(json.loads(result.content), {"error": "Tool execution denied."})
        self.handler.assert_not_called()

    def test_invalid_policies_are_rejected(self):
        for raw in ("", "[]", "counter: yes", "counter: [allow]", "counter: [",
                    "counter: deny\ncounter: allow", "bad tool: allow"):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "approval policies"):
                self.policies(raw)

    def test_bundled_policy_decisions(self):
        policy = load_approval_policies()
        for name, decision in (
            ("mcp_research_search_wikipedia", ApprovalDecision.ALLOW),
            ("mcp_filesystem_write_file", ApprovalDecision.ASK),
            ("mcp_time_convert_time", ApprovalDecision.DENY),
        ):
            with self.subTest(name=name):
                tool = Tool(name, "", WordCountArguments, self.handler, approved=True)
                self.assertIs(policy.decision_for(tool), decision)
