from typing import Protocol

import httpx
import ollama

from ska.agent.llm import LLMUnavailableError


class Embedder(Protocol):
    dim: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class OllamaEmbedder:
    def __init__(self, base_url: str, model: str) -> None:
        self._client = ollama.Client(host=base_url)
        self._model = model
        self.dim = 0

    def _embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), 64):
            try:
                resp = self._client.embed(model=self._model, input=texts[i : i + 64])
            except (ConnectionError, ollama.ResponseError, httpx.HTTPError, OSError) as ex:
                raise LLMUnavailableError(type(ex).__name__) from ex
            out.extend([list(map(float, e)) for e in resp["embeddings"]])
        if out and not self.dim:
            self.dim = len(out[0])
        return out

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed([f"search_document: {t}" for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._embed([f"search_query: {text}"])[0]
