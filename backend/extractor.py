"""Rule-based Hinglish side-effect and medicine extractor for SideEffect Radar v2.

Designed from general Hinglish vocabulary, common Indian medicine brands/generics,
and the synthetic dataset templates. Never claims causality or medical advice.
"""

from __future__ import annotations

import re

try:
    from . import medicine_list
except ImportError:
    import medicine_list  # type: ignore[no-redef]
from typing import Any

# ---------------------------------------------------------------------------
# Brand / generic / class medicine dictionary (lowercase keys -> standard name)
# Order of matching prefers longer phrases first.
# ---------------------------------------------------------------------------
MEDICINE_MAP: dict[str, str] = {
    # Pain & fever
    "dolo 650": "Paracetamol",
    "dolo-650": "Paracetamol",
    "dolo": "Paracetamol",
    "crocin": "Paracetamol",
    "calpol": "Paracetamol",
    "pacimol": "Paracetamol",
    "paracetamol": "Paracetamol",
    "acetaminophen": "Paracetamol",
    "pcm": "Paracetamol",
    "combiflam": "Ibuprofen + Paracetamol",
    "ibuprofen": "Ibuprofen",
    "brufen": "Ibuprofen",
    "diclofenac": "Diclofenac",
    "voveran": "Diclofenac",
    "aspirin": "Aspirin",
    "ecosprin": "Aspirin",
    # Blood pressure / cardiovascular
    "telma 40": "Telmisartan",
    "telma 20": "Telmisartan",
    "telma 80": "Telmisartan",
    "telma h": "Telmisartan + Hydrochlorothiazide",
    "telma": "Telmisartan",
    "telmisartan": "Telmisartan",
    "amlodipine": "Amlodipine",
    "amlokind": "Amlodipine",
    "stamlo": "Amlodipine",
    "losartan": "Losartan",
    "atorvastatin": "Atorvastatin",
    "atorva": "Atorvastatin",
    "bp ki dawai": "Blood pressure medicine (unspecified)",
    "bp ki dawa": "Blood pressure medicine (unspecified)",
    "bp ki goli": "Blood pressure medicine (unspecified)",
    "bp dawai": "Blood pressure medicine (unspecified)",
    "bp tablet": "Blood pressure medicine (unspecified)",
    "blood pressure ki dawai": "Blood pressure medicine (unspecified)",
    "blood pressure medicine": "Blood pressure medicine (unspecified)",
    "blood pressure tablet": "Blood pressure medicine (unspecified)",
    "hypertension medicine": "Blood pressure medicine (unspecified)",
    # Diabetes
    "glycomet gp": "Glimepiride + Metformin",
    "glycomet 500": "Metformin",
    "glycomet": "Metformin",
    "glucophage": "Metformin",
    "metformin": "Metformin",
    "glimepiride": "Glimepiride",
    "sugar ki dawai": "Diabetes medicine (unspecified)",
    "sugar ki dawa": "Diabetes medicine (unspecified)",
    "sugar ki goli": "Diabetes medicine (unspecified)",
    "diabetes ki dawai": "Diabetes medicine (unspecified)",
    "diabetes medicine": "Diabetes medicine (unspecified)",
    # Antibiotics
    "amoxyclav": "Amoxicillin + Clavulanic acid",
    "augmentin": "Amoxicillin + Clavulanic acid",
    "amoxicillin": "Amoxicillin",
    "amoxycillin": "Amoxicillin",
    "azithromycin": "Azithromycin",
    "azithral": "Azithromycin",
    "azee": "Azithromycin",
    "ciprofloxacin": "Ciprofloxacin",
    "ciplox": "Ciprofloxacin",
    "antibiotic": "Antibiotic (unspecified)",
    # Allergy / antihistamines
    "levocetirizine": "Levocetirizine",
    "levocet": "Levocetirizine",
    "cetirizine": "Cetirizine",
    "cetrizine": "Cetirizine",
    "cetzine": "Cetirizine",
    "okacet": "Cetirizine",
    "alerid": "Cetirizine",
    "montelukast": "Montelukast",
    "montair": "Montelukast",
    "fexofenadine": "Fexofenadine",
    "allegra": "Fexofenadine",
    # Gastro / acid reducers
    "pantoprazole": "Pantoprazole",
    "pantocid": "Pantoprazole",
    "pantop": "Pantoprazole",
    "pan 40": "Pantoprazole",
    "pan-40": "Pantoprazole",
    "pan d": "Pantoprazole + Domperidone",
    "omeprazole": "Omeprazole",
    "omez": "Omeprazole",
    "rabeprazole": "Rabeprazole",
    "razo": "Rabeprazole",
    "antacid": "Antacid",
    "digene": "Antacid",
    "gelusil": "Antacid",
    "gas ki dawai": "Antacid",
    "acidity ki dawai": "Antacid",
    "ors": "ORS (Oral Rehydration Salts)",
    "electral": "ORS (Oral Rehydration Salts)",
    # Cold & cough
    "cough syrup": "Cough syrup",
    "khansi ki dawai": "Cough syrup",
    "khansi ka syrup": "Cough syrup",
    "benadryl": "Cough syrup",
    "cold and flu tablet": "Cold and flu tablet",
    "cold & flu tablet": "Cold and flu tablet",
    "cold and flu": "Cold and flu tablet",
    "jukam ki dawai": "Cold and flu tablet",
    "sardi ki dawai": "Cold and flu tablet",
    "sinarest": "Cold and flu tablet",
    "wikoryl": "Cold and flu tablet",
    "cheston cold": "Cold and flu tablet",
    # Supplements
    "iron supplement": "Iron supplement",
    "iron tablet": "Iron supplement",
    "iron ki goli": "Iron supplement",
    "ferrous sulfate": "Iron supplement",
    "livogen": "Iron supplement",
    "calcium supplement": "Calcium supplement",
    "calcium tablet": "Calcium supplement",
    "calcium": "Calcium supplement",
    "shelcal": "Calcium supplement",
    "vitamin d tablet": "Vitamin D",
    "vitamin d3": "Vitamin D",
    "vitamin d": "Vitamin D",
    "vit d": "Vitamin D",
    "cholecalciferol": "Vitamin D",
    "calcirol": "Vitamin D",
    "multivitamin": "Multivitamin",
    "becosules": "Multivitamin",
    "b complex": "Multivitamin",
}

UNKNOWN_MEDICINE_VALUES = {
    "",
    "don't know",
    "dont know",
    "do not know",
    "pata nahi",
    "nahi pata",
    "nhi pata",
    "unknown",
    "yaad nahi",
    "not sure",
    "none",
    "n/a",
    "na",
}

# Known generator artifacts in synthetic_responses_raw.tsv
SYNTHETIC_ARTIFACTS: list[re.Pattern[str]] = [
    re.compile(r"\bkoi\s+symptom\s+tha\s+hi\s+nahi\.?", re.IGNORECASE),
]

# "Don't know" accidentally pasted into free text in synthetic rows
DONT_KNOW_TEXT_PATTERN = re.compile(r"\bdon['’]?t\s+know\b", re.IGNORECASE)

# ---------------------------------------------------------------------------
# Hinglish side-effect dictionary (standard term -> list of regex patterns)
# Patterns support general Hinglish spelling variants and optional mild qualifiers.
# ---------------------------------------------------------------------------
QUAL = r"(?:thoda|thodi|thode|halka|halki|bahut|bohot|bht|zyada|jyada|mild|slight|severe|tez|kafi|kaafi)?"

SIDE_EFFECT_PATTERNS: list[tuple[str, list[str]]] = [
    (
        "Dizziness",
        [
            r"\b(?:chakkar|chakar|chakr|chkkr|chakkaar|chakkr)\b",
            r"\b(?:sir|sar)\s+(?:ghoom|ghum)(?:na|ne|raha|rahi|gaya|gayi)?\b",
            r"\b(?:dizzy|dizziness|vertigo|light[\s-]?headed(?:ness)?)\b",
        ],
    ),
    (
        "Headache",
        [
            r"\b(?:sar|sir)\s*(?:mein|me|m)?\s*" + QUAL + r"\s*(?:dard|pain|bharipan)\b",
            r"\b(?:sardard|sirdard)\b",
            r"\b(?:head\s*ache|head\s+pain|migraine)\b",
        ],
    ),
    (
        "Abdominal discomfort",
        [
            r"\b(?:pet|stomach|tummy)\s+(?:mein|me|m)?\s*"
            + QUAL
            + r"\s*(?:kharab|khraab|gadbad|gadbadi|dard|pain|upset|discomfort|ache|cramp|cramps|marod)\b",
            r"\b(?:pet\s*dard|upset\s+stomach|stomach\s+upset|abdominal\s+(?:pain|discomfort)|gastric\s+discomfort)\b",
        ],
    ),
    (
        "Bloating",
        [
            r"\b(?:pet|stomach)\s+(?:mein|me|m)?\s*"
            + QUAL
            + r"\s*(?:bloated|bloating|phool(?:a|i|na|gaya|gayi)?|phul(?:a|i|na)?|bhari)\b",
            r"\b(?:bloated|bloating|flatulence|gas\s+ban(?:na|rahi|raha)?)\b",
        ],
    ),
    (
        "Nausea",
        [
            r"\b(?:ji|jee|dil|mann|man)\s+(?:sa|thoda|halka)?\s*(?:michla|machla|ghabra\s*ke\s*ulti)\w*\b",
            r"\b(?:matli|ubkai|nausea|nauseous|queasy)\b",
            r"\bulti\s+(?:jaisa|jaisi|jaise|aane\s+jaisa)\b",
        ],
    ),
    (
        "Vomiting",
        [
            r"\b(?:ultiyan|vomiting|vomit|threw\s+up|throw\s+up|puke)\b",
            r"\bulti\b(?!\s+(?:jaisa|jaisi|jaise|aane\s+jaisa))",
        ],
    ),
    (
        "Diarrhea",
        [
            r"\b(?:loose\s+motions?|diarrh(?:ea|oea)|patle\s+dast|dast|pet\s+chal\w*)\b",
        ],
    ),
    (
        "Constipation",
        [
            r"\b(?:kabz|qabz|constipation|constipated)\b",
        ],
    ),
    (
        "Acidity / Heartburn",
        [
            r"\b(?:acidity(?!\s+ki\s+dawai)|heart\s*burn|acid\s+reflux|gerd|khatti\s+dakar|dakar)\b",
            r"\b(?:seene|chhati|pet|gale)\s+(?:mein|me|m)?\s*" + QUAL + r"\s*jalan\b",
            r"\bjalan\b",
        ],
    ),
    (
        "Itching",
        [
            r"\b(?:khujli|khujali|khujla\w*|khjli|kharish|itch(?:ing|y|iness)?|pruritus)\b",
        ],
    ),
    (
        "Skin rash",
        [
            r"\b(?:rash(?:es)?|hives|urticaria|laal\s+daane|lal\s+dane|chakaate|chakatte|skin\s+redness)\b",
            r"\b(?:skin|twacha|body)\s+(?:par|pe|p)\s+(?:laal|lal)\s+(?:daane|dane|nishan)\b",
        ],
    ),
    (
        "Fatigue / Weakness",
        [
            r"\b(?:weakness|kamzori|kamjori|thakan|thakaan|thakavat|fatigue|tired(?:ness)?|low\s+energy)\b",
        ],
    ),
    (
        "Drowsiness",
        [
            r"\b(?:drowsy|drowsiness|sleepy|sleepiness|susti|lethargy|lethargic|sedation|jhapki|jhamki)\b",
            r"\b(?:neend|nind)\b(?!\s+(?:nahi|nahin|nai|nhi|na)\s*(?:aa|aayi|aai|aati|lagi))",
        ],
    ),
    (
        "Insomnia",
        [
            r"\b(?:insomnia|sleeplessness)\b",
            r"\b(?:neend|nind)\s+(?:nahi|nahin|nai|nhi|na)\s*(?:aa|aayi|aai|aati|lagi)\w*\b",
        ],
    ),
    (
        "Dry mouth",
        [
            r"\b(?:mouth\s+dry|dry\s+mouth)\b",
            r"\b(?:muh|munh|mooh|gala)\s+(?:bahut|thoda)?\s*(?:sukh|sookh|dry)\w*\b",
        ],
    ),
    (
        "Altered taste",
        [
            r"\b(?:taste|swad|swaad)\s+(?:thoda|bahut|kuch)?\s*(?:different|kharab|ajeeb|kadwa|kadva|bitter|metallic|bad|change)\w*\b",
            r"\b(?:different|bitter|metallic|bad|kadwa|kadva)\s+(?:taste|swad|swaad)\b",
            r"\b(?:dysgeusia)\b",
        ],
    ),
    (
        "Restlessness",
        [
            r"\b(?:bechaini|bechain|ghabrahat|ghabrahut|restless(?:ness)?|uneasy|uneasiness|anxiety|anxious)\b",
        ],
    ),
    (
        "Fever",
        [
            r"\b(?:bukhar|bukhaar|fever|high\s+temperature)\b",
        ],
    ),
    (
        "Body ache",
        [
            r"\b(?:badan\s+dard|body\s+(?:ache|pain)|joint\s+pain|jodo\s+mein\s+dard|muscle\s+pain)\b",
        ],
    ),
    (
        "Cough",
        [
            r"\b(?:sukhi\s+khansi|khansi(?!\s+(?:ki\s+dawai|ka\s+syrup|syrup))|khaansi(?!\s+(?:ki\s+dawai|ka\s+syrup|syrup))|dry\s+cough|cough(?!\s+(?:syrup|drops?|tablet|medicine|lozenge)))\b",
        ],
    ),
    (
        "Shortness of breath",
        [
            r"\b(?:saans|sans)\s+(?:lene\s+mein\s+dikkat|phool\w*|ful\w*|takleef)\b",
            r"\b(?:shortness\s+of\s+breath|breathless(?:ness)?)\b",
        ],
    ),
    (
        "Swelling",
        [
            r"\b(?:sujan|soojan|swelling|swollen)\b",
        ],
    ),
    (
        "Palpitations",
        [
            r"\b(?:palpitations?|dil\s+ki\s+dhadkan\s+tez|dhadkan\s+tez|racing\s+heart)\b",
        ],
    ),
    (
        "Sweating",
        [
            r"\b(?:pasina|paseena|sweat(?:ing)?)\b",
        ],
    ),
    (
        "Loss of appetite",
        [
            r"\b(?:bhookh?|bhook)\s+(?:kam|nahi|nahin|nai|nhi|lagna\s+band)\w*\b",
            r"\b(?:loss\s+of\s+appetite|low\s+appetite)\b",
        ],
    ),
]

def _collapse_repeats(text: str) -> str:
    """Collapse repeated letters (e.g. 'khujlii' -> 'khujli', 'chakkaar' -> 'chakkar')."""
    return re.sub(r"([a-zA-Z])\1+", r"\1", text)


# Pre-compile patterns (both standard and repeat-collapsed for spelling elongation variants)
COMPILED_EFFECTS: list[tuple[str, list[re.Pattern[str]]]] = [
    (term, [re.compile(p, re.IGNORECASE) for p in pats])
    for term, pats in SIDE_EFFECT_PATTERNS
]
COMPILED_EFFECTS_COLLAPSED: list[tuple[str, list[re.Pattern[str]]]] = [
    (term, [re.compile(_collapse_repeats(p), re.IGNORECASE) for p in pats])
    for term, pats in SIDE_EFFECT_PATTERNS
]

# Pre-compile medicine keys longest-first so "dolo 650" wins over "dolo"
SORTED_MEDICINE_KEYS = sorted(MEDICINE_MAP.keys(), key=len, reverse=True)
COMPILED_MEDICINES: list[tuple[str, str, re.Pattern[str]]] = [
    (key, MEDICINE_MAP[key], re.compile(rf"(?<!\w){re.escape(key)}(?!\w)", re.IGNORECASE))
    for key in SORTED_MEDICINE_KEYS
]

# Phrases indicating explicitly no side effect / no reaction
NO_REACTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(
        r"\bkoi\s+(?:bhi\s+)?(?:side\s*effect|reaction|noticeable\s+change|symptom|dikkat|problem|pareshani|asar|issue|takleef)\s+(?:feel\s+)?(?:nahi|nahin|nai|nhi|na)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bno\s+(?:(?:noticeable|unusual|major|adverse|significant|serious)\s+)?(?:side\s*effects?|reactions?|symptoms?|issues?|problems?|changes?)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bkuch\s+(?:bhi\s+)?(?:nahi|nahin|nai|nhi)\s+hua\b", re.IGNORECASE),
    re.compile(r"\bnothing\s+(?:happened|noticed|unusual)\b", re.IGNORECASE),
    re.compile(r"\bkoi\s+change\s+(?:nahi|nahin|nai|nhi)\b", re.IGNORECASE),
]

# Clause splitters — keep "skin par" / "pet par" / "body par" intact by excluding
# postpositional "par" after body-part nouns.
CLAUSE_SPLIT_RE = re.compile(
    r"(?:[.;!?\n,]+|\b(?:bas|lekin|magar|but|however|sirf|fakat|whereas|except|jabki)\b|"
    r"(?<!\bskin)(?<!\bbody)(?<!\bpet)(?<!\bface)(?<!\bchehre)(?<!\bhaath)(?<!\bhath)(?<!\bpair)(?<!\bgale)(?<!\bdose)(?<!\btime)\s+\bpar\b)",
    re.IGNORECASE,
)

# Negation markers within a clause
PRE_NEG_RE = re.compile(
    r"\b(?:no|not|without|never|zero|bina|bilkul\s+nahi|didn['’]?t\s+(?:have|get|feel|notice)|did\s+not\s+(?:have|get|feel|notice)|koi\s+bhi\s+nahi)\b",
    re.IGNORECASE,
)
POST_NEG_RE = re.compile(
    r"\b(?:nahi|nahin|nai|nhi|ni)\b(?:\s+(?:aaya|aayi|aaye|aya|ayi|hua|hui|hue|laga|lagi|tha|thi|the|raha|rahi|rehta|rehti|feel|notice|mile|mila))?",
    re.IGNORECASE,
)
# Terms where "nahi" is part of the symptom itself (e.g., Insomnia, Loss of appetite)
SELF_NEGATED_TERMS = {"Insomnia", "Loss of appetite"}


def normalize_text(text: str) -> str:
    """Normalize text for duplicate detection and rule matching."""
    cleaned = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _strip_artifacts(text: str) -> tuple[str, list[str]]:
    """Remove known synthetic generator artifacts without touching real complaints."""
    artifacts: list[str] = []
    cleaned = text
    for pat in SYNTHETIC_ARTIFACTS:
        if pat.search(cleaned):
            artifacts.append(pat.pattern)
            cleaned = pat.sub(" ", cleaned)
    if DONT_KNOW_TEXT_PATTERN.search(cleaned):
        cleaned = DONT_KNOW_TEXT_PATTERN.sub("medicine", cleaned)
    # Collapse duplicate adjacent words created by template noise (e.g. "feel hua feel hua")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned, artifacts


def resolve_medicine(medicine_raw: str, text: str) -> tuple[str, str]:
    """Resolve raw medicine input (and fallback text scan) to (standard_name, source).

    Returns source in {"field", "text", "not_in_list", "unknown"}.
    """
    raw_norm = normalize_text(medicine_raw).lower()
    if raw_norm and raw_norm not in UNKNOWN_MEDICINE_VALUES:
        for _key, standard, pat in COMPILED_MEDICINES:
            if pat.search(raw_norm):
                return standard, "field"
        # Not in the curated dictionary: try the large Indian medicine list
        listed = medicine_list.lookup_field(raw_norm)
        if listed:
            return listed, "field"
        # Not in either list: keep the user's label and mark it for the review queue
        return normalize_text(medicine_raw), "not_in_list"

    # Fallback: scan report text for a medicine mention
    text_norm = normalize_text(text)
    text_clean = DONT_KNOW_TEXT_PATTERN.sub(" ", text_norm)
    for _key, standard, pat in COMPILED_MEDICINES:
        if pat.search(text_clean):
            return standard, "text"
    listed = medicine_list.lookup_text(text_clean)
    if listed:
        return listed, "text"

    return "Unknown", "unknown"


def _is_negated_in_clause(clause: str, start: int, end: int, term: str) -> bool:
    """Check whether a symptom match at [start, end) inside `clause` is negated."""
    if term in SELF_NEGATED_TERMS:
        return False

    before = clause[max(0, start - 32) : start]
    after = clause[end : min(len(clause), end + 38)]

    # Pre-match negation (e.g., "no headache", "bina chakkar", "nahi hua dard")
    if PRE_NEG_RE.search(before):
        return True
    if re.search(r"\b(?:nahi|nahin|nai|nhi)\b\s*$", before.strip(), re.IGNORECASE):
        return True

    # Post-match negation (e.g., "chakkar nahi aaya", "sar dard bilkul nahi tha")
    after_words = after.strip().split()
    after_window = " ".join(after_words[:5])
    if POST_NEG_RE.search(after_window):
        # Guard against "dard hua aur kuch nahi" or "nahi pata"
        if not re.search(r"^\s*(?:exact|yaad|pata|sure|confirm|samajh)\b", after_window, re.IGNORECASE):
            if not re.search(r"\b(?:yaad|pata|sure|confirm)\s+(?:nahi|nahin|nai|nhi)\b", after_window, re.IGNORECASE):
                return True

    return False


def _match_patterns_in_clause(clause: str) -> list[tuple[str, str, int, int]]:
    """Return (term, matched_text, start, end) matches within a clause.

    Matches against original clause first, then a repeat-collapsed fallback pass
    to catch casual elongations like 'khujlii' or 'chakkaar'.
    """
    matches: list[tuple[str, str, int, int]] = []
    seen_terms: set[str] = set()

    for term, patterns in COMPILED_EFFECTS:
        for pat in patterns:
            m = pat.search(clause)
            if m:
                matches.append((term, m.group(0).strip(), m.start(), m.end()))
                seen_terms.add(term)
                break

    # Secondary pass for repeated-letter spelling variants (e.g. khujlii -> khujli)
    # Build character index map from collapsed string back to original clause.
    collapsed_chars: list[str] = []
    orig_indices: list[int] = []
    prev_alpha: str | None = None
    for idx, ch in enumerate(clause):
        low = ch.lower()
        if ch.isalpha() and low == prev_alpha:
            continue
        collapsed_chars.append(ch)
        orig_indices.append(idx)
        prev_alpha = low if ch.isalpha() else None
    collapsed = "".join(collapsed_chars)

    if collapsed != clause:
        for term, collapsed_patterns in COMPILED_EFFECTS_COLLAPSED:
            if term in seen_terms:
                continue
            for collapsed_pat in collapsed_patterns:
                m = collapsed_pat.search(collapsed)
                if m and m.start() < len(orig_indices):
                    orig_start = orig_indices[m.start()]
                    end_idx = m.end() - 1
                    orig_end = orig_indices[end_idx] + 1 if end_idx < len(orig_indices) else len(clause)
                    matched_orig = clause[orig_start:orig_end].strip()
                    # Expand right slightly if trailing repeated letter was collapsed
                    while orig_end < len(clause) and clause[orig_end].isalpha():
                        matched_orig += clause[orig_end]
                        orig_end += 1
                    matches.append((term, matched_orig.strip(), orig_start, orig_end))
                    seen_terms.add(term)
                    break

    return matches


def extract_report(text: str, medicine_raw: str = "") -> dict[str, Any]:
    """Extract medicine and side effects from a Hinglish report."""
    raw_clean = normalize_text(text)
    cleaned_for_match, artifacts = _strip_artifacts(raw_clean)

    medicine_standard, medicine_source = resolve_medicine(medicine_raw, raw_clean)

    clauses = [c.strip() for c in CLAUSE_SPLIT_RE.split(cleaned_for_match) if c.strip()]

    positive: dict[str, str] = {}
    negated: dict[str, str] = {}
    for clause in clauses:
        for term, matched_text, start, end in _match_patterns_in_clause(clause):
            if _is_negated_in_clause(clause, start, end, term):
                if term not in positive and term not in negated:
                    negated[term] = matched_text
            else:
                if term not in positive:
                    positive[term] = matched_text
                # If a term was negated earlier but reported positively in another clause, keep positive
                negated.pop(term, None)

    effects_list = [{"term": k, "matched_text": v} for k, v in positive.items()]
    negated_list = [{"term": k, "matched_text": v} for k, v in negated.items()]

    # Detect "no reaction" when no positive side effect was matched
    no_reaction_matched = any(p.search(cleaned_for_match) for p in NO_REACTION_PATTERNS)
    # If the generator artifact was stripped and a real symptom exists, do not mark no_reaction
    no_reaction = bool(no_reaction_matched and not effects_list)

    recognised = bool(effects_list or no_reaction)

    return {
        "medicine_raw": normalize_text(medicine_raw) or "Don't know",
        "medicine_standard": medicine_standard,
        "medicine_source": medicine_source,
        "text_normalized": raw_clean.lower(),
        "effects": effects_list,
        "negated_effects": negated_list,
        "no_reaction": no_reaction,
        "recognised": recognised,
        "artifacts_removed": ["koi symptom tha hi nahi"] if artifacts else [],
    }


def list_dictionary_summary() -> dict[str, Any]:
    """Return medicine and side-effect dictionary entries (useful for /api/about or docs)."""
    return {
        "medicines": sorted(
            [{"input": k, "standard": v} for k, v in MEDICINE_MAP.items()],
            key=lambda x: (x["standard"], x["input"]),
        ),
        "side_effects": [term for term, _ in SIDE_EFFECT_PATTERNS],
    }
