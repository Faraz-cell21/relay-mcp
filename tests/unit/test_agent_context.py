import json
import unittest
from unittest.mock import patch

from app.agent.orchestrator import MAX_TOOL_RESULT_CHARS, tool_result_for_model
from app.agent.state import Conversation
from app.llm.base import Message
from app.tools.schemas import ToolRequest


class ConversationTests(unittest.TestCase):
    def test_eviction_keeps_whole_turns_and_the_system_message(self):
        conversation = Conversation("system instructions")
        conversation.record_turn("old question", "old answer")
        call = Message("assistant", None, (ToolRequest("call", "read", "{}"),))
        result = Message("tool", '{"result":"data"}', tool_call_id="call")
        reply = Message("assistant", "read the data")
        with patch("app.agent.state.MAX_HISTORY_TURNS", 1):
            conversation.record_messages("read it", (call, result, reply))

        self.assertEqual(conversation.messages_for("follow-up"), (
            Message("system", "system instructions"), Message("user", "read it"),
            call, result, reply, Message("user", "follow-up"),
        ))

    def test_history_size_counts_tool_arguments(self):
        conversation = Conversation("system instructions")
        call = Message("assistant", None, (ToolRequest("call", "write", "x" * 200),))
        result = Message("tool", '{"result":"saved"}', tool_call_id="call")
        with patch("app.agent.state.MAX_HISTORY_CHARS", 100):
            conversation.record_messages("save it", (call, result))

        self.assertEqual(conversation.messages_for("next"), (
            Message("system", "system instructions"), Message("user", "next"),
        ))

    def test_oversized_tool_result_is_bounded_and_marked_as_a_preview(self):
        content = json.dumps({"result": "\\\"" * MAX_TOOL_RESULT_CHARS})
        clipped = tool_result_for_model(content)
        self.assertLessEqual(len(clipped), MAX_TOOL_RESULT_CHARS)
        decoded = json.loads(clipped)
        self.assertTrue(decoded["truncated"])
        self.assertTrue(content.startswith(decoded["preview"]))
        self.assertTrue(decoded["preview"])
