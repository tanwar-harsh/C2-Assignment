import math
from typing import Protocol


class Reranker(Protocol):
    def score(self, query: str, texts: list[str]) -> list[float]: ...


class CrossEncoderReranker:
    """sentence-transformers CrossEncoder; model loads lazily on first score()."""

    def __init__(self, model_name: str) -> None:
        self._model_name = model_name
        self._model = None

    def score(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        if self._model is None:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self._model_name)
        raw = self._model.predict([(query, t) for t in texts])
        return [1.0 / (1.0 + math.exp(-float(x))) for x in raw]
