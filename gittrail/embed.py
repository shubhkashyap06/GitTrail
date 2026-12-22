"""Turn code and queries into vectors with CodeRankEmbed (137M parameters, MIT licence), on the CPU.

Uses an 8-bit ONNX export (138 MB) through onnxruntime, so PyTorch is not needed.
Vectors are cached by content hash, so a function that didn't change is never embedded twice.
"""
from __future__ import annotations

import hashlib
import threading
from collections.abc import Callable
from pathlib import Path

import numpy as np

from .indexer import Symbol
from .model import model_folder

QUERY_PREFIX = "Represent this query for searching relevant code: "
MAX_TOKENS = 512  # longer functions are cut here
_lock = threading.Lock()


def symbol_text(s: Symbol) -> str:
    return f"# {s.path} {s.qualname}\n{s.text}"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:32]


class Embedder:
    def __init__(self, cache: str | Path | None = None, max_vectors: int | None = None):
        """`cache` keeps vectors on disk. `max_vectors` drops the oldest ones past that many."""
        self.cache = Path(cache) if cache else None
        self.max_vectors = max_vectors
        self.vectors: dict[str, np.ndarray] = {}
        if self.cache and self.cache.exists():
            with np.load(self.cache) as f:
                self.vectors = dict(zip(f["keys"].tolist(), f["vectors"]))
        self._session = None

    def load(self) -> None:
        """Download the model if needed and open it."""
        import onnxruntime
        from tokenizers import Tokenizer

        with _lock:
            if self._session is None:
                onnxruntime.disable_telemetry_events()
                folder = model_folder()
                self._tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
                self._tok.enable_truncation(MAX_TOKENS)
                self._session = onnxruntime.InferenceSession(
                    str(folder / "model.onnx"), providers=["CPUExecutionProvider"])

    def _encode(self, text: str) -> np.ndarray:
        if self._session is None:
            self.load()
        ids = np.array([self._tok.encode(text).ids], dtype=np.int64)
        out = self._session.run(["token_embeddings"], {"input_ids": ids, "attention_mask": np.ones_like(ids)})
        first = out[0][0, 0]  # the model pools on [CLS]
        return first / np.linalg.norm(first)

    def add(self, texts: list[str], progress: Callable[[int, int], None] | None = None) -> None:
        """Embed whatever isn't cached yet, one at a time: 8-bit results shift slightly inside a batch."""
        todo = [t for t in dict.fromkeys(texts) if digest(t) not in self.vectors]
        for n, t in enumerate(todo, 1):
            self.vectors[digest(t)] = self._encode(t).astype(np.float16)
            if progress:
                progress(n, len(todo))
            if n % 3000 == 0:
                self.save()
        if todo:
            self.save()

    def trim(self) -> None:
        if self.max_vectors:
            for k in list(self.vectors)[: max(0, len(self.vectors) - self.max_vectors)]:
                del self.vectors[k]

    def save(self) -> None:
        if not self.cache:
            return
        self.cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cache.with_suffix(".tmp.npz")
        np.savez(tmp, keys=np.array(list(self.vectors)), vectors=np.stack(list(self.vectors.values())))
        tmp.replace(self.cache)

    def similarity(self, query: str, symbols: dict[str, Symbol],
                   progress: Callable[[int, int], None] | None = None) -> dict[str, float]:
        """Cosine similarity of the query to every symbol."""
        ids = list(symbols)
        keys = [digest(symbol_text(symbols[i])) for i in ids]
        q = QUERY_PREFIX + query
        self.add([q] + [symbol_text(symbols[i]) for i in ids], progress)
        m = np.stack([self.vectors[k] for k in keys]).astype(np.float32)
        out = dict(zip(ids, (m @ self.vectors[digest(q)].astype(np.float32)).tolist()))
        self.trim()
        return out
