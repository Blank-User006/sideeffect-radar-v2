"""Build the compact medicine index from the Indian medicine dataset.

Source: Indian Medicine Dataset (MIT license), about 254,000 Indian brands
https://github.com/junioralive/Indian-Medicine-Dataset  (DATA/indian_medicine_data.csv)

Run once after downloading the CSV into backend/data/:
    py -3.12 backend/build_medicine_list.py

Writes backend/data/medicine_index.json.gz (small, committed to git). The large CSV
itself is not needed by the running app and is ignored by git.
"""

from __future__ import annotations

import csv
import gzip
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
CSV_PATH = DATA_DIR / "indian_medicine_data.csv"
OUT_PATH = DATA_DIR / "medicine_index.json.gz"
TEXT_STOPWORDS_PATH = DATA_DIR / "text_stopwords.txt"  # English words that are also brand names

# Words that describe the form or pack, not the brand
FORM_WORDS = {
    "tablet", "tablets", "tab", "capsule", "capsules", "cap", "syrup", "suspension",
    "injection", "inj", "drop", "drops", "cream", "gel", "ointment", "lotion", "solution",
    "spray", "powder", "sachet", "granules", "inhaler", "rotacap", "rotacaps", "respules",
    "infusion", "vial", "kit", "soap", "shampoo", "oral", "dt", "md", "kid", "kids",
    "paediatric", "pediatric", "film", "coated", "chewable", "dispersible", "effervescent",
    "eye", "ear", "nasal", "topical", "liquid", "expectorant", "linctus", "mouthwash",
    "strip", "of", "and", "with", "sugar", "free", "flavour", "flavor", "mint", "orange",
    "strawberry", "mango", "new", "plus",
}

# Single words that must never be treated as a medicine on their own (Hinglish and English)
STOP_WORDS = {
    "the", "for", "and", "pet", "sar", "dard", "baad", "aur", "liya", "lene", "khane", "khaane",
    "maine", "mujhe", "bahut", "thoda", "kuch", "nahi", "hua", "hui", "raha", "rahi", "tha",
    "thi", "the", "din", "raat", "subah", "sham", "goli", "dawai", "dawa", "medicine", "tablet",
    "body", "head", "pain", "fever", "cold", "cough", "acid", "relief", "care", "forte",
    "ultra", "super", "active", "fast", "life", "cure", "gold", "star", "max", "pro", "plus",
    "neo", "bio", "ace", "zero", "one", "dr", "baby", "women", "men", "mom", "skin", "hair",
    "liver", "heart", "sleep", "calm", "joint", "bone", "vita", "multi", "natural", "herbal",
    "khujli", "ulti", "chakkar", "neend", "jalan", "gas", "ghabrahat", "thakaan", "kamzori",
    "dast", "kabz", "bukhar", "khansi", "zukam", "daane", "sujan", "aankh", "kaan", "naak",
    "muh", "munh", "gala", "seena", "kamar", "haath", "pair", "dil", "khoon", "pani", "doodh",
    "chai", "khana", "roti", "dal", "chawal", "lekin", "phir", "abhi", "kal", "aaj", "bas",
    "sab", "normal", "theek", "accha", "bura", "jaisa", "laga", "lagi", "lag", "gaya", "gayi",
}

STRENGTH_RE = re.compile(r"\(.*?\)")
TOKEN_RE = re.compile(r"[a-z0-9]+")


def clean_name(name: str) -> list[str]:
    """'Allegra 120mg Tablet' -> ['allegra', '120']"""
    s = name.lower().replace("-", " ").replace("/", " ")
    s = re.sub(r"(\d+(?:\.\d+)?)\s*(mg|mcg|gm|g|ml|iu|%)\b", r"\1", s)
    return [t for t in TOKEN_RE.findall(s) if t not in FORM_WORDS]


def generic_name(comp1: str, comp2: str) -> str:
    """'Amoxycillin  (500mg)' + 'Clavulanic Acid (125mg)' -> 'Amoxycillin + Clavulanic Acid'"""
    parts: list[str] = []
    for comp in (comp1, comp2):
        for piece in (comp or "").split("+"):
            p = re.sub(r"\s+", " ", STRENGTH_RE.sub("", piece)).strip()
            if p and p.lower() not in {x.lower() for x in parts}:
                parts.append(p)
    return " + ".join(parts)


def pick(counter: Counter, min_share: float) -> str | None:
    total = sum(counter.values())
    name, n = counter.most_common(1)[0]
    return name if n / total >= min_share else None


def build() -> dict:
    if not CSV_PATH.is_file():
        sys.exit(f"Missing {CSV_PATH}. Download indian_medicine_data.csv into backend/data/ first.")

    full: dict[str, Counter] = defaultdict(Counter)   # 'allegra 120' -> generics
    two: dict[str, Counter] = defaultdict(Counter)    # 'augmentin 625'
    one: dict[str, Counter] = defaultdict(Counter)    # 'augmentin'
    generics: set[str] = set()
    rows = 0

    with CSV_PATH.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            g = generic_name(row.get("short_composition1", ""), row.get("short_composition2", ""))
            toks = clean_name(row.get("name", ""))
            if not g or not toks:
                continue
            rows += 1
            full[" ".join(toks)][g] += 1
            if len(toks) >= 2:
                two[" ".join(toks[:2])][g] += 1
            one[toks[0]][g] += 1
            for ing in g.split(" + "):
                generics.add(ing)

    # First words of multi-word ingredients ('calcium', 'vitamin', 'sodium') are not brands
    ingredient_words = {ing.split(" ")[0].lower() for ing in generics if " " in ing}

    index: dict[str, str] = {}
    # Brand prefixes first (weakest), then two-word, then full names (strongest) overwrite
    single_keys: set[str] = set()
    for k, c in one.items():
        if len(k) >= 3 and not k.isdigit() and k not in STOP_WORDS and k not in ingredient_words:
            g = pick(c, 0.6)
            if g:
                index[k] = g
                single_keys.add(k)
    for k, c in two.items():
        g = pick(c, 0.6)
        if g:
            index[k] = g
    for k, c in full.items():
        if len(k) >= 3 and k not in STOP_WORDS:
            g = pick(c, 0.5)
            if g:
                index[k] = g
    # Generic ingredient names map to themselves
    for ing in generics:
        k = " ".join(TOKEN_RE.findall(ing.lower()))
        if len(k) >= 4 and k not in STOP_WORDS:
            index.setdefault(k, ing)

    # Drop longer names that give the same answer as their shorter prefix (saves memory)
    for k in sorted(index, key=lambda x: -x.count(" ")):
        toks = k.split(" ")
        for n in range(len(toks) - 1, 0, -1):
            shorter = index.get(" ".join(toks[:n]))
            if shorter is not None:
                if shorter == index[k]:
                    del index[k]
                break

    # Single words that are also safe to look for inside free text (long, unambiguous,
    # and not an ordinary English word like "morning" or "effect")
    english = set()
    if TEXT_STOPWORDS_PATH.is_file():
        english = {w.strip() for w in TEXT_STOPWORDS_PATH.read_text(encoding="utf-8").splitlines()
                   if w.strip() and not w.startswith("#")}
    text_safe = sorted(k for k in single_keys
                       if k in index and len(k) >= 5 and k not in english and pick(one[k], 0.8))

    # Store each generic name once; keys point to it by number
    generic_list = sorted(set(index.values()))
    pos = {g: i for i, g in enumerate(generic_list)}

    print(f"Read {rows:,} products -> {len(index):,} lookup keys, {len(text_safe):,} text-safe brand words")
    return {"source": "Indian Medicine Dataset (MIT), github.com/junioralive/Indian-Medicine-Dataset",
            "generics": generic_list,
            "index": {k: pos[g] for k, g in index.items()},
            "text_safe": text_safe,
            "text_block": sorted(english | STOP_WORDS)}


if __name__ == "__main__":
    data = build()
    with gzip.open(OUT_PATH, "wt", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
    print(f"Wrote {OUT_PATH} ({OUT_PATH.stat().st_size / 1e6:.1f} MB)")
