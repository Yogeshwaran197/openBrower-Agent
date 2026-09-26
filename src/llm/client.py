from __future__ import annotations

from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq

from src.config import Settings


class LLMClient:
    """Wrapper around Groq's LLM API.

    Provides structured output generation via with_structured_output()
    and simple text generation for prompts.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._chat = ChatGroq(
            model=settings.groq_model,
            api_key=settings.groq_api_key,
            temperature=0.1,
            max_tokens=settings.groq_max_tokens,
        )

    def with_structured_output(self, schema: type) -> Any:
        """Return an LLM bound to produce output matching the given Pydantic model.

        Usage:
            structured_llm = client.with_structured_output(MyModel)
            result = await structured_llm.ainvoke(messages)
            # result is guaranteed to be an instance of MyModel
        """
        return self._chat.with_structured_output(schema)

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Simple text generation without structured output."""
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
        response = await self._chat.ainvoke(messages)
        return response.content
