"""Adapt Groq Chat Completions to Relay's chat provider interface."""

from collections.abc import Sequence

from groq import (
    NOT_GIVEN,
    APIConnectionError,
    APIError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    Groq,
    PermissionDeniedError,
    RateLimitError,
)
from groq.types.chat import ChatCompletionMessageParam, ChatCompletionToolParam

from app.llm.base import Message, ProviderError
from app.tools.schemas import Tool, ToolRequest


class GroqChatProvider:
    def __init__(self, client: Groq, model: str) -> None:
        self._client = client
        self._model = model

    def complete(self, messages: Sequence[Message]) -> str:
        reply = self.complete_with_tools(messages, ())
        if not reply.content:
            raise ProviderError("Groq returned an empty reply. Try again.")
        return reply.content

    def complete_with_tools(
        self, messages: Sequence[Message], tools: Sequence[Tool]
    ) -> Message:
        payload: list[ChatCompletionMessageParam] = []
        for message in messages:
            if message.role == "system":
                payload.append({"role": "system", "content": message.content or ""})
            elif message.role == "user":
                payload.append({"role": "user", "content": message.content or ""})
            elif message.role == "tool":
                payload.append({
                    "role": "tool",
                    "content": message.content or "",
                    "tool_call_id": message.tool_call_id or "",
                })
            elif message.tool_calls:
                payload.append({
                    "role": "assistant",
                    "content": message.content,
                    "tool_calls": [
                        {
                            "id": call.id,
                            "type": "function",
                            "function": {"name": call.name, "arguments": call.arguments},
                        }
                        for call in message.tool_calls
                    ],
                })
            else:
                payload.append({"role": "assistant", "content": message.content})

        definitions: list[ChatCompletionToolParam] = [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.arguments.model_json_schema(),
                },
            }
            for tool in tools
        ]

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=payload,
                tools=definitions or NOT_GIVEN,
                max_completion_tokens=4096,
            )
        except AuthenticationError:
            raise ProviderError("Groq rejected GROQ_API_KEY. Check your key.") from None
        except PermissionDeniedError:
            raise ProviderError(
                "Groq denied access. Check your account and model permissions."
            ) from None
        except RateLimitError:
            raise ProviderError("Groq's rate limit was reached. Try again shortly.") from None
        except APITimeoutError:
            raise ProviderError("The Groq request timed out. Try again.") from None
        except APIConnectionError:
            raise ProviderError("Could not connect to Groq. Check your connection.") from None
        except APIStatusError as error:
            if error.status_code >= 500:
                raise ProviderError("Groq is temporarily unavailable. Try again.") from None
            raise ProviderError(
                f"Groq rejected the request (HTTP {error.status_code}). "
                "Check GROQ_MODEL or try a shorter conversation."
            ) from None
        except APIError:
            raise ProviderError("Groq returned an invalid response. Try again.") from None

        if not response.choices:
            raise ProviderError("Groq returned an empty reply. Try again.")
        reply = response.choices[0].message
        content = reply.content.strip() if reply.content else None
        calls = tuple(
            ToolRequest(call.id, call.function.name, call.function.arguments)
            for call in reply.tool_calls or ()
        )
        if not content and not calls:
            raise ProviderError("Groq returned an empty reply. Try again.")
        return Message("assistant", content, calls)
