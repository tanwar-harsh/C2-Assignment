import hashlib
import math
import re
from typing import TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class FakeEmbedder:
    """Deterministic hashed bag-of-words embedder, L2-normalised."""

    dim = 256

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for t in _tokens(text):
            v[int(hashlib.md5(t.encode()).hexdigest(), 16) % self.dim] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norm for x in v]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


class FakeReranker:
    """Fraction of query tokens present in the text, in [0, 1]."""

    def score(self, query: str, texts: list[str]) -> list[float]:
        q = set(_tokens(query))
        if not q:
            return [0.0 for _ in texts]
        return [len(q & set(_tokens(t))) / len(q) for t in texts]


class FakeChatModel:
    """Scriptable: queue() schema objects; complete_json pops the next one of that schema."""

    def __init__(self, error: Exception | None = None) -> None:
        self._queues: dict[type, list[BaseModel]] = {}
        self.calls: list[tuple[str, str, type]] = []
        self.error = error

    def queue(self, *items: BaseModel) -> None:
        for item in items:
            self._queues.setdefault(type(item), []).append(item)

    def complete_json(self, system: str, user: str, schema: type[T]) -> T:
        self.calls.append((system, user, schema))
        if self.error:
            raise self.error
        q = self._queues.get(schema)
        assert q, f"unexpected LLM call for {schema.__name__}"
        return q.pop(0)  # type: ignore[return-value]

    def calls_of(self, schema: type) -> int:
        return sum(1 for c in self.calls if c[2] is schema)
