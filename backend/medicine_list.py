"""Large Indian medicine list (about 254,000 brands) used after the curated dictionary.

Loaded once from backend/data/medicine_index.json.gz (built by build_medicine_list.py).
If the file is missing, lookups simply return None and the curated dictionary still works.
"""

from __future__ import annotations

import gzip
import json
import logging
import re
from pathlib import Path

logger = logging.getLogger("sideeffect_radar.medicines")

INDEX_PATH = Path(__file__).resolve().parent / "data" / "medicine_index.json.gz"
TOKEN_RE = re.compile(r"[a-z0-9]+")
UNIT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|mcg|gm|g|ml|iu|%)\b")

_index: dict[str, str] | None = None
_text_safe: frozenset[str] = frozenset()
_text_block: frozenset[str] = frozenset()
_status = "not loaded"


def load() -> str:
    global _index, _text_safe, _text_block, _status
    if _index is not None:
        return _status
    try:
        with gzip.open(INDEX_PATH, "rt", encoding="utf-8") as f:
            data = json.load(f)
        generics = data["generics"]
        _index = {k: generics[i] for k, i in data["index"].items()}
        _text_safe = frozenset(data["text_safe"])
        _text_block = frozenset(data.get("text_block", []))
        _status = f"loaded ({len(_index):,} names)"
    except FileNotFoundError:
        _index = {}
        _status = "missing"
        logger.warning("Medicine list %s not found. Using the curated dictionary only.", INDEX_PATH.name)
    except Exception as exc:  # never break report handling because of the list
        _index = {}
        _status = f"failed: {str(exc)[:60]}"
        logger.warning("Medicine list failed to load (%s). Using the curated dictionary only.", exc)
    return _status


def status() -> str:
    return _status


def _tokens(text: str) -> list[str]:
    s = UNIT_RE.sub(r"\1", text.lower().replace("-", " ").replace("/", " "))
    return TOKEN_RE.findall(s)


def lookup_field(medicine_raw: str) -> str | None:
    """Medicine typed in the form field: 'Allegra 120', 'zerodol sp', 'Augmentin 625 Duo'."""
    if _index is None:
        load()
    toks = _tokens(medicine_raw)
    if not toks:
        return None
    for n in range(len(toks), 0, -1):  # longest match first
        key = " ".join(toks[:n])
        if n == 1 and (len(key) < 3 or key.isdigit()):
            break
        hit = _index.get(key)
        if hit:
            return hit
    return None


def lookup_text(text: str) -> str | None:
    """Medicine mentioned inside the free text, used only when the form field gave nothing."""
    if _index is None:
        load()
    toks = _tokens(text)
    for i in range(len(toks) - 1):  # two-word brand names first ('meftal spas')
        first = toks[i]
        if len(first) < 4 or first.isdigit() or first in _text_block:
            continue
        hit = _index.get(f"{first} {toks[i + 1]}")
        if hit:
            return hit
    for t in toks:
        if t in _text_safe:
            return _index.get(t)
    return None
