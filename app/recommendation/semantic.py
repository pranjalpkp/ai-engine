from functools import lru_cache
from typing import Protocol


class SemanticScorer(Protocol):
    def score(self, candidate_text: str, internship_text: str) -> float:
        """Return semantic similarity normalized to [0, 1]."""


class DisabledSemanticScorer:
    """Explicitly disabled scorer for the initial local baseline."""

    def score(self, candidate_text: str, internship_text: str) -> float:
        return 0.0


class SentenceTransformerScorer:
    """Optional embedding-based semantic scorer.

    The model is loaded lazily on first use. For production, consider a batched
    scoring implementation so the model does not encode each pair separately.
    """

    def __init__(self, model_name: str) -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError(
                "Install the optional dependency with `pip install -e '.[ml]'` "
                "to enable semantic scoring."
            ) from exc
        self._model = SentenceTransformer(model_name)

    def score(self, candidate_text: str, internship_text: str) -> float:
        from sentence_transformers import util

        if not candidate_text.strip() or not internship_text.strip():
            return 0.0
        embeddings = self._model.encode(
            [candidate_text, internship_text],
            normalize_embeddings=True,
            convert_to_tensor=True,
        )
        cosine = float(util.cos_sim(embeddings[0], embeddings[1]).item())
        # Map cosine [-1, 1] to [0, 1] for the documented scoring contract.
        return max(0.0, min(1.0, (cosine + 1.0) / 2.0))


@lru_cache(maxsize=4)
def build_semantic_scorer(enabled: bool, model_name: str) -> SemanticScorer:
    if enabled:
        return SentenceTransformerScorer(model_name)
    return DisabledSemanticScorer()
