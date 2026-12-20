import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import httpx
from groq import Groq

from app.config import Settings
from app.llm.prompts import SYSTEM_PROMPT
from app.main import main


def completion(content: str) -> httpx.Response:
    return httpx.Response(200, json={
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "created": 0,
        "model": "test-model",
        "choices": [{
            "index": 0,
            "finish_reason": "stop",
            "message": {"role": "assistant", "content": content},
        }],
    })


class ChatCLITests(unittest.TestCase):
    def run_session(self, user_input, responses):
        requests = []
        responses = iter(responses)

        def handle_request(request):
            self.assertEqual(request.url.path, "/openai/v1/chat/completions")
            requests.append(json.loads(request.content))
            return next(responses)

        output, errors = io.StringIO(), io.StringIO()
        with httpx.Client(transport=httpx.MockTransport(handle_request)) as http:
            client = Groq(
                api_key="test-key",
                base_url="https://api.groq.com",
                http_client=http,
                max_retries=0,
            )
            with (
                patch("app.main.load_settings", return_value=Settings("test-model", "test-key")),
                patch("groq.Groq", return_value=client),
                patch("sys.argv", ["relay-mcp", "chat"]),
                patch("sys.stdin", io.StringIO(user_input)),
                redirect_stdout(output),
                redirect_stderr(errors),
            ):
                self.assertEqual(main(), 0)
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
