"""Download the compressed MuRIL ONNX model files from Hugging Face.

Uses only the Python standard library (urllib.request). Safe to run during Render
builds and locally on Windows:
    py -3.12 backend/download_model.py

Skips files that already exist and are non-empty.
"""

from __future__ import annotations

import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_REPO = "anu1234radha/sideeffect-muril-onnx"
REQUIRED_FILES = (
    "model_int8.onnx",
    "id_map.npy",
    "tokenizer.json",
    "radar_config.json",
)
MODEL_DIR = Path(__file__).resolve().parent / "model"


def download_file(url: str, dest: Path, timeout: int = 180) -> int:
    """Stream url to a temporary file then atomically rename to dest."""
    tmp_path = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "sideeffect-radar-v2-downloader/1.0"},
    )
    total = 0
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                raise RuntimeError(f"HTTP {resp.status} for {url}")
            with tmp_path.open("wb") as out:
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    total += len(chunk)
        if total <= 0:
            raise RuntimeError(f"Downloaded file is empty: {dest.name}")
        tmp_path.replace(dest)
        return total
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def ensure_model_files(repo: str = DEFAULT_REPO, target_dir: Path = MODEL_DIR) -> dict[str, int]:
    target_dir.mkdir(parents=True, exist_ok=True)
    sizes: dict[str, int] = {}
    for filename in REQUIRED_FILES:
        dest = target_dir / filename
        if dest.exists() and dest.stat().st_size > 0:
            size = dest.stat().st_size
            print(f"[skip] {filename} already exists ({size:,} bytes)")
            sizes[filename] = size
            continue
        url = f"https://huggingface.co/{repo}/resolve/main/{filename}"
        print(f"[download] {url} -> {dest}")
        size = download_file(url, dest)
        print(f"[done] {filename} ({size:,} bytes)")
        sizes[filename] = size
    return sizes


def main() -> int:
    repo = os.environ.get("MURIL_HF_REPO", DEFAULT_REPO).strip() or DEFAULT_REPO
    try:
        sizes = ensure_model_files(repo=repo, target_dir=MODEL_DIR)
        for name, size in sizes.items():
            if size <= 0:
                raise RuntimeError(f"File {name} is empty")
        print(f"All {len(sizes)} model files ready in {MODEL_DIR}")
        return 0
    except (urllib.error.URLError, RuntimeError, OSError) as exc:
        print(f"ERROR: Failed to download model files: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
