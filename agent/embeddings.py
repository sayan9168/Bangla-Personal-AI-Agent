"""Text embeddings used by the vector memory.

`local` needs no network and no model download: it hashes words and character
n-grams, so it matches on spelling (including Bangla) but not on meaning.
`openai` and `ollama` give real semantic search.
"""
import re
import unicodedata
import zlib
from typing import List

import httpx
import numpy as np
from openai import OpenAI

from config import settings


class LocalEmbedder:
    name = "local:hash-1024"
    min_score = 0.12
    dim = 1024

    def embed(self, texts: List[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype="float32")
        for row, text in zip(out, texts):
            for feature, weight in self._features(text):
                h = zlib.crc32(feature.encode("utf-8"))
                row[h % self.dim] += weight if h & 0x80000000 else -weight
        return _normalize(out)

    @staticmethod
    def _features(text: str):
        text = unicodedata.normalize("NFKC", text).lower()
        # \w alone would split Bangla words at vowel signs.
        for word in re.findall(r"[\w\u0980-\u09ff]+", text):
            if len(word) < 2 and not word.isdigit():
                continue
            yield word, 1.0
            padded = f"<{word}>"
            for i in range(len(padded) - 2):
                yield padded[i : i + 3], 0.4


class OpenAIEmbedder:
    min_score = 0.25

    def __init__(self):
        if not settings.openai_api_key:
            raise RuntimeError("EMBEDDING_PROVIDER=openai needs OPENAI_API_KEY")
        self.model = settings.embedding_model or "text-embedding-3-small"
        self.name = f"openai:{self.model}"
        self.client = OpenAI(api_key=settings.openai_api_key, timeout=30.0)

    def embed(self, texts: List[str]) -> np.ndarray:
        data = self.client.embeddings.create(model=self.model, input=texts).data
        return _normalize(np.array([d.embedding for d in data], dtype="float32"))


class OllamaEmbedder:
    min_score = 0.4

    def __init__(self):
        self.model = settings.embedding_model or "bge-m3"  # multilingual, knows Bangla
        self.name = f"ollama:{self.model}"

    def embed(self, texts: List[str]) -> np.ndarray:
        r = httpx.post(
            f"{settings.ollama_base_url.rstrip('/')}/api/embed",
            json={"model": self.model, "input": texts},
            timeout=60.0,
        )
        r.raise_for_status()
        return _normalize(np.array(r.json()["embeddings"], dtype="float32"))


def _normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.maximum(norms, 1e-9)


def get_embedder():
    provider = settings.embedding_provider
    if provider == "auto":
        provider = (
            "openai" if settings.llm_provider == "openai" and settings.openai_api_key else "local"
        )
    return {"local": LocalEmbedder, "openai": OpenAIEmbedder, "ollama": OllamaEmbedder}[provider]()
