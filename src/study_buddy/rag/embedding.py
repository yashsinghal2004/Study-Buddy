"""Optional dense embeddings via fastembed (`pip install study-buddy[dense]`)."""

from __future__ import annotations

from study_buddy.exceptions import ConfigurationError


class FastEmbedEmbedder:
    def __init__(self, model_name: str) -> None:
        try:
            from fastembed import TextEmbedding
        except ImportError as exc:
            raise ConfigurationError(
                "EMBEDDING_MODEL is set but fastembed is not installed: pip install '.[dense]'"
            ) from exc
        self._model = TextEmbedding(model_name=model_name)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(x) for x in vec] for vec in self._model.embed(texts)]
