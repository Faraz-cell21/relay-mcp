import io
import json
import unittest
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import httpx
from groq import Groq

from app.agent.orchestrator import MAX_TOOL_CALLS, MAX_TOOL_ROUNDS
from app.config import Settings
from app.llm.prompts import SYSTEM_PROMPT
from app.main import main
from app.tools.schemas import Tool, ToolArguments


def completion(content: str | None, *tool_calls: dict) -> httpx.Response:
    message = {"role": "assistant", "content": content}
    if tool_calls:
        message["tool_calls"] = list(tool_calls)
    return httpx.Response(200, json={
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "created": 0,
        "model": "test-model",
        "choices": [{
            "index": 0,
            "finish_reason": "tool_calls" if tool_calls else "stop",
            "message": message,
        }],
    })


def tool_call(name: str, arguments: str, call_id: str = "call_1") -> dict:
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": arguments},
    }


FIXTURE_SERVER = """
from mcp.server.mcpserver import MCPServer

server = MCPServer("Fixture")

@server.tool()
def double_number(value: int) -> dict[str, int]:
    return {"doubled": value * 2}

server.run(transport="stdio")
"""


class ChatCLITests(unittest.TestCase):
    def run_session(self, user_input, responses, *chat_args):
        requests = []
        responses = iter(responses)

        def handle_request(request):
            self.assertEqual(request.url.path, "/openai/v1/chat/completions")
            requests.append(json.loads(request.content))
            return next(responses)

        output, errors = io.StringIO(), io.StringIO()
        config = nullcontext() if chat_args else patch("app.main.load_mcp_config", return_value=[])
        with httpx.Client(transport=httpx.MockTransport(handle_request)) as http:
            client = Groq(
                api_key="test-key",
                base_url="https://api.groq.com",
                http_client=http,
                max_retries=0,
            )
            with (
                config,
                patch("app.main.load_settings", return_value=Settings("test-model", "test-key")),
                patch("groq.Groq", return_value=client),
                patch("sys.argv", ["relay-mcp", "chat", *chat_args]),
                patch("sys.stdin", io.StringIO(user_input)),
                redirect_stdout(output),
                redirect_stderr(errors),
            ):
                self.assertEqual(main(), 0, errors.getvalue())
            self.assertTrue(http.is_closed)
        return requests, output.getvalue(), errors.getvalue()

    def test_follow_up_sends_system_prompt_and_earlier_turn(self):
        requests, output, errors = self.run_session(
            "\nMy name is Faraz.\nWhat is my name?\n/exit\nDo not send this.\n",
            [completion("Nice to meet you, Faraz."), completion("Your name is Faraz.")],
        )
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0]["model"], "test-model")
        first_messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "My name is Faraz."},
        ]
        self.assertEqual(requests[0]["messages"], first_messages)
        self.assertEqual(requests[1]["messages"], [
            *first_messages,
            {"role": "assistant", "content": "Nice to meet you, Faraz."},
            {"role": "user", "content": "What is my name?"},
        ])
        self.assertIn("Relay: Your name is Faraz.", output)
        self.assertEqual(errors, "")

    def test_failed_turn_is_excluded_from_history_and_raw_error_is_hidden(self):
        requests, output, errors = self.run_session(
            "First question\nLost question\nFollow-up\n",
            [
                completion("First reply"),
                httpx.Response(429, json={"error": {"message": "private provider details"}}),
                completion("Follow-up reply"),
            ],
        )
        self.assertEqual(len(requests), 3)
        self.assertEqual(requests[2]["messages"], [
            *requests[0]["messages"],
            {"role": "assistant", "content": "First reply"},
            {"role": "user", "content": "Follow-up"},
        ])
        self.assertIn("Relay: Follow-up reply", output)
        self.assertIn("rate limit", errors)
        self.assertNotIn("private provider details", errors)

    def test_tool_calls_and_results_round_trip_and_stay_in_history(self):
        count = tool_call("count_words", '{"text":"one two three"}')
        time = tool_call("utc_time", "{}", "call_2")
        requests, output, errors = self.run_session(
            "Count words and give the time.\nWhat was the count?\n",
            [completion(None, count, time), completion("Three words."), completion("Three.")],
        )

        definitions = {item["function"]["name"]: item["function"] for item in requests[0]["tools"]}
        self.assertEqual(definitions["count_words"]["parameters"]["required"], ["text"])
        assistant, count_result, time_result = requests[1]["messages"][-3:]
        self.assertEqual(assistant["tool_calls"], [count, time])
        self.assertEqual(count_result["role"], "tool")
        self.assertEqual(count_result["tool_call_id"], "call_1")
        self.assertEqual(json.loads(count_result["content"]), {"result": 3})
        self.assertEqual(time_result["tool_call_id"], "call_2")
        self.assertTrue(json.loads(time_result["content"])["result"].endswith("+00:00"))
        self.assertEqual(requests[2]["messages"][:-2], requests[1]["messages"])
        self.assertIn("Relay: Three.", output)
        self.assertEqual(errors, "")

    def test_denied_tool_returns_error_without_invoking_handler(self):
        handler = Mock()
        denied = Tool("denied", "A tool requiring approval.", ToolArguments, handler)
        with patch("app.cli.commands.LOCAL_TOOLS", (denied,)):
            requests, output, errors = self.run_session(
                "Call the tool.\n",
                [completion(None, tool_call("denied", "{}")), completion("Tool denied.")],
            )
        handler.assert_not_called()
        result = requests[1]["messages"][-1]
        self.assertEqual(json.loads(result["content"]), {"error": "Tool execution denied."})
        self.assertIn("Relay: Tool denied.", output)
        self.assertEqual(errors, "")

    def test_round_limit_stops_execution_and_discards_unfinished_turn(self):
        handler = Mock(return_value=1)
        tool = Tool("example", "Example tool.", ToolArguments, handler, approved=True)
        repeated = [
            completion(None, tool_call("example", "{}", f"call_{index}"))
            for index in range(MAX_TOOL_ROUNDS + 1)
        ]
        with patch("app.cli.commands.LOCAL_TOOLS", (tool,)):
            requests, output, errors = self.run_session(
                "Run the tool.\nNext question.\n",
                [*repeated, completion("Next answer.")],
            )
        self.assertEqual(handler.call_count, MAX_TOOL_ROUNDS)
        self.assertEqual(requests[-1]["messages"][-1]["content"], "Next question.")
        self.assertEqual(len(requests[-1]["messages"]), 2)
        self.assertIn("tool execution limit", errors)
        self.assertIn("Relay: Next answer.", output)

    def test_oversized_tool_batch_executes_none_of_its_calls(self):
        handler = Mock()
        tool = Tool("example", "Example tool.", ToolArguments, handler, approved=True)
        calls = [
            tool_call("example", "{}", f"call_{index}")
            for index in range(MAX_TOOL_CALLS + 1)
        ]
        with patch("app.cli.commands.LOCAL_TOOLS", (tool,)):
            requests, _, errors = self.run_session("Run the tool.\n", [completion(None, *calls)])
        handler.assert_not_called()
        self.assertEqual(len(requests), 1)
        self.assertIn("tool execution limit", errors)

    def test_configured_server_exposes_and_runs_a_new_tool(self):
        name = "mcp_fixture_double_number"
        with TemporaryDirectory() as directory:
            config = Path(directory) / "mcp.json"
            config.write_text(json.dumps({"servers": [{
                "name": "fixture",
                "command": "{python}",
                "args": ["-c", FIXTURE_SERVER],
                "approved": True,
            }]}), encoding="utf-8")
            requests, output, errors = self.run_session(
                "Double 21.\n/exit\n",
                [
                    completion(None, tool_call(name, '{"value":"21"}')),
                    completion(None, tool_call(name, '{"value":21}', "call_2")),
                    completion("The answer is 42."),
                ],
                "--mcp-config", str(config),
            )

        definitions = {item["function"]["name"]: item["function"] for item in requests[0]["tools"]}
        self.assertIn("count_words", definitions)
        schema = definitions[name]["parameters"]
        self.assertEqual(schema["properties"]["value"]["type"], "integer")
        self.assertEqual(schema["required"], ["value"])
        self.assertEqual(json.loads(requests[1]["messages"][-1]["content"]), {
            "error": "Invalid tool arguments.",
        })
        result = requests[2]["messages"][-1]
        self.assertEqual(result["tool_call_id"], "call_2")
        self.assertEqual(json.loads(result["content"]), {"result": {"doubled": 42}})
        self.assertIn("Relay: The answer is 42.", output)
        self.assertEqual(errors, "")

    def test_chat_requires_key(self):
        errors = io.StringIO()
        with (
            patch("app.main.load_settings", return_value=Settings("test-model")),
            patch("sys.argv", ["relay-mcp", "chat"]),
            redirect_stderr(errors),
            self.assertRaises(SystemExit) as raised,
        ):
            main()
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("Set GROQ_API_KEY", errors.getvalue())
