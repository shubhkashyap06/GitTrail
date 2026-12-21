"""Turn code and queries into vectors with CodeRankEmbed (137M parameters, MIT, runs on CPU).

Vectors are cached by content hash, so a function that didn't change is never embedded twice.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from .indexer import Symbol

MODEL = "nomic-ai/CodeRankEmbed"
REVISION = "3c4b60807d71f79b43f3c4363786d9493691f8b1"
QUERY_PREFIX = "Represent this query for searching relevant code: "
MAX_TOKENS = 512  # longer functions are cut here


def symbol_text(s: Symbol) -> str:
    return f"# {s.path} {s.qualname}\n{s.text}"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:32]


class Embedder:
    def __init__(self, cache: str | Path):
        self.cache = Path(cache)
        self.vectors: dict[str, np.ndarray] = {}
        if self.cache.exists():
            with np.load(self.cache) as f:
                self.vectors = dict(zip(f["keys"].tolist(), f["vectors"]))
        self._model = None

    def _encode(self, texts: list[str]) -> np.ndarray:
        import torch
        from transformers import AutoModel, AutoTokenizer
        from transformers.utils import logging

        logging.disable_progress_bar()
        if self._model is None:
            self._tok = AutoTokenizer.from_pretrained(MODEL, revision=REVISION)
            self._model = AutoModel.from_pretrained(MODEL, revision=REVISION, dtype=torch.bfloat16).eval()
        batch = self._tok(texts, padding=True, truncation=True, max_length=MAX_TOKENS, return_tensors="pt")
        batch.pop("token_type_ids", None)
        with torch.inference_mode():
            first = self._model(**batch).last_hidden_state[:, 0].float()  # the model pools on [CLS]
        return torch.nn.functional.normalize(first, dim=1).numpy()

    def add(self, texts: list[str], batch: int = 16, log: bool = False) -> None:
        """Embed whatever isn't cached yet, similar lengths together to avoid padding."""
        todo = sorted({t for t in texts if digest(t) not in self.vectors}, key=len)
        for i in range(0, len(todo), batch):
            part = todo[i : i + batch]
            for t, v in zip(part, self._encode(part)):
                self.vectors[digest(t)] = v.astype(np.float16)
            if log and i // batch % 50 == 0:
                print(f"{i + len(part)}/{len(todo)}", flush=True)
            if i // batch % 200 == 199:
                self.save()
        if todo:
            self.save()

    def save(self) -> None:
        self.cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cache.with_suffix(".tmp.npz")
        np.savez(tmp, keys=np.array(list(self.vectors)), vectors=np.stack(list(self.vectors.values())))
        tmp.replace(self.cache)

    def similarity(self, query: str, symbols: dict[str, Symbol]) -> dict[str, float]:
        """Cosine similarity of the query to every symbol."""
        ids = list(symbols)
        q = QUERY_PREFIX + query
        self.add([q] + [symbol_text(symbols[i]) for i in ids])
        m = np.stack([self.vectors[digest(symbol_text(symbols[i]))] for i in ids]).astype(np.float32)
        return dict(zip(ids, (m @ self.vectors[digest(q)].astype(np.float32)).tolist()))
