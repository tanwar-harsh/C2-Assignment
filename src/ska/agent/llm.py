from typing import Protocol, TypeVar

import httpx
import ollama
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMUnavailableError(Exception):
    """Ollama is unreachable or the model is missing."""


class ChatModel(Protocol):
    def complete_json(self, system: str, user: str, schema: type[T]) -> T: ...


class OllamaChatModel:
    def __init__(self, base_url: str, model: str) -> None:
        self._client = ollama.Client(host=base_url, timeout=120)
        self._model = model

    def complete_json(self, system: str, user: str, schema: type[T]) -> T:
        try:
            resp = self._client.chat(
                model=self._model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                format=schema.model_json_schema(),
                options={"temperature": 0},
                think=False,
            )
        except (ConnectionError, ollama.ResponseError, httpx.HTTPError, OSError) as e:
            raise LLMUnavailableError(type(e).__name__) from e
        try:
            return schema.model_validate_json(resp["message"]["content"])
        except (ValueError, KeyError, TypeError) as e:  # pydantic ValidationError is a ValueError
            raise LLMUnavailableError("invalid model output") from e
