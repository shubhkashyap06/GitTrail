"""Download the embedding model. `python -m gittrail.model` puts it in ./model, for bundling with the site."""
from __future__ import annotations

import hashlib
import os
import tempfile
import urllib.request
from pathlib import Path

BUNDLED = Path(__file__).resolve().parents[1] / "model"
_HF = "https://huggingface.co"
FILES = {  # name: (address at a fixed revision, sha256)
    "model.onnx": (f"{_HF}/mrsladoje/CodeRankEmbed-onnx-int8/resolve/e74f446dc6e67e29fcee77213472c142f73a6bbb/onnx/model.onnx", "4eae31d09b1843103a1ebd5e2b2e24b5a5cad441a33906b35b12b1e2ed91d1db"),
    "tokenizer.json": (f"{_HF}/nomic-ai/CodeRankEmbed/resolve/3c4b60807d71f79b43f3c4363786d9493691f8b1/"
                       "tokenizer.json", "91f1def9b9391fdabe028cd3f3fcc4efd34e5d1f08c3bf2de513ebb5911a1854"),
}


def download(folder: Path) -> None:
    """Fetch whatever is missing. A file whose checksum doesn't match is never kept."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, (url, sha) in FILES.items():
        path = folder / name
        if path.exists():
            continue
        tmp, h = path.with_suffix(f".{os.getpid()}.part"), hashlib.sha256()
        with urllib.request.urlopen(url, timeout=60) as r, tmp.open("wb") as f:
            while chunk := r.read(1 << 20):
                h.update(chunk)
                f.write(chunk)
        if h.hexdigest() != sha:
            tmp.unlink()
            raise RuntimeError(f"{name} did not match its checksum")
        tmp.replace(path)


def model_folder() -> Path:
    """Where the model is, downloading it on first use."""
    if all((BUNDLED / name).exists() for name in FILES):
        return BUNDLED
    folder = Path.home() / ".cache/gittrail/model"
    if os.environ.get("VERCEL"):  # only the temp folder is writable there
        folder = Path(tempfile.gettempdir()) / "gittrail-model"
    download(folder)
    return folder


if __name__ == "__main__":
    download(BUNDLED)
    print("Model ready in", BUNDLED)
