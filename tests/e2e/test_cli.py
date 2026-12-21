import io
import json
import unittest
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from importlib.util import find_spec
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

RESEARCH_FIXTURE = """
from unittest.mock import AsyncMock, patch

from app.integrations.wikipedia import SearchHit
from app.mcp.servers.research_server import server

search = AsyncMock(return_value=[
    SearchHit(title="Example", snippet="A research snippet.", url="https://example.org")
])
with patch("app.integrations.wikipedia.search_wikipedia", search):
    server.run(transport="stdio")
"""


class ChatCLITests(unittest.TestCase):
    def run_session(self, user_input, responses, *chat_args, interactive=False):
        requests = []
        responses = iter(responses)

        def handle_request(request):
            self.assertEqual(request.url.path, "/openai/v1/chat/completions")
            requests.append(json.loads(request.content))
            return next(responses)

        output, errors = io.StringIO(), io.StringIO()
        stdin = io.StringIO(user_input)
        stdin.isatty = lambda: interactive
        config = (
            nullcontext()
            if "--mcp-config" in chat_args
            else patch("app.main.load_mcp_config", return_value=[])
        )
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
                patch("sys.stdin", stdin),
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

    def test_custom_policy_can_deny_an_approved_tool(self):
        handler = Mock()
        counter = Tool("counter", "A tool approved by default.", ToolArguments, handler, approved=True)
        with TemporaryDirectory() as directory:
            policy = Path(directory) / "policy.yaml"
            policy.write_text("counter: deny\n", encoding="utf-8")
            with patch("app.cli.commands.LOCAL_TOOLS", (counter,)):
                requests, _, errors = self.run_session(
                    "Run the counter.\n",
                    [completion(None, tool_call("counter", "{}")), completion("Tool denied.")],
                    "--approval-policies", str(policy),
                )
        handler.assert_not_called()
        self.assertEqual(
            json.loads(requests[1]["messages"][-1]["content"]), {"error": "Tool execution denied."}
        )
        self.assertEqual(errors, "")

    def test_round_limit_stops_execution_and_keeps_completed_tool_results(self):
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
        prior_messages = requests[-1]["messages"]
        self.assertEqual(prior_messages[:-2], requests[-2]["messages"])
        self.assertIn("tool execution limit", prior_messages[-2]["content"])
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

    def phase_six_config(self, root, *, include_time=False):
        config_name = "mcp_servers_with_time.json" if include_time else "mcp_servers.json"
        config = json.loads((Path("configs") / config_name).read_text(encoding="utf-8"))
        servers = {server["name"]: server for server in config["servers"]}
        servers["research"]["args"] = ["-c", RESEARCH_FIXTURE]
        servers["filesystem"]["args"][-1] = str(root)
        config_path = root.parent / "mcp.json"
        config_path.write_text(json.dumps(config), encoding="utf-8")
        return "--mcp-config", str(config_path)

    def test_selected_prompt_replans_after_resource_failure(self):
        def plan(*steps):
            return json.dumps({"steps": [
                {"description": description, "status": status} for description, status in steps
            ]})

        with TemporaryDirectory() as directory:
            root = Path(directory) / "reports"
            root.mkdir()
            requests, output, errors = self.run_session(
                '/prompts research\n/prompt research research_brief {"topic":"Example"}\n'
                "What happened?\n",
                [
                    completion(
                        None,
                        tool_call("update_plan", plan(
                            ("Read the report guide", "pending"),
                            ("Research Example", "pending"),
                            ("Check a second source", "pending"),
                        ), "plan"),
                        tool_call("relay_mcp_resource_list_research", "{}", "list"),
                    ),
                    completion(None, tool_call(
                        "relay_mcp_resource_read_research", '{"uri":"relay://research/missing"}', "missing"
                    )),
                    completion(
                        None,
                        tool_call(
                            "relay_mcp_resource_read_research",
                            '{"uri":"relay://research/report-guide"}',
                            "guide",
                        ),
                        tool_call("mcp_research_search_wikipedia", '{"query":"Example"}', "search"),
                    ),
                    completion(None, tool_call("update_plan", plan(
                        ("Read the report guide", "completed"),
                        ("Research Example", "completed"),
                        ("Check a second source", "blocked"),
                    ), "replan")),
                    completion("Prepared a brief using the available source."),
                    completion("One source was used."),
                ],
                *self.phase_six_config(root),
            )

        self.assertIn('"name": "research_brief"', output)
        self.assertIn('"name": "topic"', output)
        self.assertEqual(requests[0]["messages"][-1]["role"], "user")
        self.assertIn("Prepare a research brief on this topic: 'Example'", requests[0]["messages"][-1]["content"])
        exposed = {tool["function"]["name"] for tool in requests[0]["tools"]}
        self.assertNotIn("relay_mcp_prompt_get_research", exposed)
        def result(request, message=-1):
            return json.loads(requests[request]["messages"][message]["content"])

        self.assertEqual(result(1)["result"]["resources"][0]["uri"], "relay://research/report-guide")
        self.assertEqual(result(2), {"error": "Tool execution failed."})
        self.assertIn("short summary", result(3, -2)["result"]["contents"][0]["text"])
        self.assertEqual(result(3)["result"]["results"][0]["title"], "Example")
        self.assertEqual(result(4)["result"]["steps"][-1]["status"], "blocked")
        self.assertIn("Unfinished steps\n- Check a second source (blocked)", output)
        self.assertEqual(output.count("Unfinished steps"), 1)
        self.assertIn("Check a second source (blocked)", requests[5]["messages"][-2]["content"])
        self.assertEqual(errors, "")

    def test_context_operations_obey_tool_approval_policies(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / "reports"
            root.mkdir()
            policy = root.parent / "policy.yaml"
            policy.write_text(
                "relay_mcp_prompt_list_research: deny\n"
                "relay_mcp_prompt_get_research: ask\n"
                "relay_mcp_resource_read_research: deny\n",
                encoding="utf-8",
            )
            requests, _, errors = self.run_session(
                '/prompts research\n/prompt research research_brief {"topic":"Example"}\nRead the guide.\n',
                [
                    completion(None, tool_call(
                        "relay_mcp_resource_read_research", '{"uri":"relay://research/report-guide"}', "read"
                    )),
                    completion("Reading the guide was denied."),
                ],
                *self.phase_six_config(root),
                "--approval-policies", str(policy),
            )

        self.assertEqual(errors.count("Tool execution denied."), 2)
        self.assertEqual(requests[0]["messages"][-1]["content"], "Read the guide.")
        self.assertEqual(
            json.loads(requests[1]["messages"][-1]["content"]), {"error": "Tool execution denied."}
        )

    def test_research_can_be_saved_after_terminal_approval(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / "reports"
            root.mkdir()
            report = "# Example\n\nA research snippet. https://example.org\n"
            requests, output, errors = self.run_session(
                "Research Example and save the report.\nyes\n/exit\n",
                [
                    completion(None, tool_call("mcp_research_search_wikipedia", '{"query":"Example"}')),
                    completion(None, tool_call("mcp_filesystem_write_file", json.dumps({
                        "path": "report.md", "content": report,
                    }), "write")),
                    completion("Saved report.md."),
                ],
                *self.phase_six_config(root),
                interactive=True,
            )
            self.assertEqual((root / "report.md").read_text(encoding="utf-8"), report)

        researched = json.loads(requests[1]["messages"][-1]["content"])
        self.assertEqual(researched["result"]["results"][0]["snippet"], "A research snippet.")
        self.assertEqual(requests[2]["messages"][-1]["tool_call_id"], "write")
        self.assertEqual(
            json.loads(requests[2]["messages"][-1]["content"]), {"result": {"path": "report.md"}}
        )
        self.assertIn("Run this tool? [y/N]", output)
        self.assertIn('"path": "report.md"', output)
        self.assertIn("Saved report.md.", output)
        self.assertEqual(errors, "")

    def test_rejected_writes_leave_existing_and_new_paths_unchanged(self):
        for interactive, response in ((True, "n\n"), (False, "")):
            with self.subTest(interactive=interactive), TemporaryDirectory() as directory:
                root = Path(directory) / "reports"
                root.mkdir()
                existing = root / "existing.md"
                existing.write_bytes(b"original\r\n")
                tools = [
                    tool_call("mcp_filesystem_write_file", json.dumps({
                        "path": name, "content": "changed",
                    }), name)
                    for name in ("existing.md", "new.md")
                ]
                requests, output, errors = self.run_session(
                    f"Write two reports.\n{response * 2}/exit\n",
                    [completion(None, *tools), completion("Writes were denied.")],
                    *self.phase_six_config(root),
                    interactive=interactive,
                )
                self.assertEqual(existing.read_bytes(), b"original\r\n")
                self.assertEqual(list(root.iterdir()), [existing])
                for result in requests[1]["messages"][-2:]:
                    self.assertEqual(json.loads(result["content"]), {"error": "Tool execution denied."})
                self.assertEqual(output.count("Run this tool?"), 2 if interactive else 0)
                self.assertEqual(errors, "")

    @unittest.skipUnless(find_spec("mcp_server_time"), "Install the time-server extra")
    def test_routes_to_the_external_time_server_and_enforces_its_rules(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / "reports"
            root.mkdir()
            requests, _, errors = self.run_session(
                "Get local time and look up Example.\n/exit\n",
                [
                    completion(
                        None,
                        tool_call("mcp_time_get_current_time", '{"timezone":"Asia/Karachi"}', "time"),
                        tool_call("mcp_research_search_wikipedia", '{"query":"Example"}', "research"),
                        tool_call("mcp_time_convert_time", "{}", "denied"),
                    ),
                    completion("Finished."),
                ],
                *self.phase_six_config(root, include_time=True),
            )
        results = {
            item["tool_call_id"]: json.loads(item["content"])
            for item in requests[1]["messages"][-3:]
        }
        self.assertEqual(results["time"]["result"]["timezone"], "Asia/Karachi")
        self.assertEqual(results["research"]["result"]["results"][0]["title"], "Example")
        self.assertEqual(results["denied"], {"error": "Tool execution denied."})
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
