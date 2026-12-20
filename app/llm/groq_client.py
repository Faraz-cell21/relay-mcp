"""Adapt Groq Chat Completions to Relay's chat provider interface."""

from collections.abc import Sequence

from groq import (
    APIConnectionError,
    APIError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    Groq,
    PermissionDeniedError,
    RateLimitError,
)
from groq.types.chat import ChatCompletionMessageParam

from app.llm.base import Message, ProviderError


class GroqChatProvider:
    def __init__(self, client: Groq, model: str) -> None:
        self._client = client
        self._model = model

    def complete(self, messages: Sequence[Message]) -> str:
        payload: list[ChatCompletionMessageParam] = []
        for message in messages:
            if message.role == "system":
                payload.append({"role": "system", "content": message.content})
            elif message.role == "user":
                payload.append({"role": "user", "content": message.content})
            else:
                payload.append({"role": "assistant", "content": message.content})

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=payload,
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

        content = response.choices[0].message.content if response.choices else None
        if not content or not content.strip():
            raise ProviderError("Groq returned an empty reply. Try again.")
        return content.strip()
