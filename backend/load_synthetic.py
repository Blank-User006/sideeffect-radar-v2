"""Load synthetic_responses_raw.tsv into SQLite or Postgres using bulk executemany.

All loaded and demo-spike rows are strictly marked channel='synthetic' and is_synthetic=1.
Old/synthetic demo rows use extractor='dictionary'.

Run on Windows (from project root or inside backend/):
    py -3.12 -m backend.load_synthetic --reset
    py -3.12 load_synthetic.py --reset
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    from . import db
    from .extractor import extract_report
except ImportError:
    import db  # type: ignore[no-redef]
    from extractor import extract_report  # type: ignore[no-redef]

TSV_PATH = Path(__file__).resolve().parent.parent / "synthetic_responses_raw.tsv"

DEMO_SPIKE_ROWS: list[tuple[float, str, str]] = [
    (20.0, "Telma", "SYNTHETIC DEMO: Telma lene ke thodi der baad skin par halki itching mehsoos hui."),
    (16.0, "Telma", "SYNTHETIC DEMO: Telma tablet ke baad haath par khujli jaisa laga."),
    (11.5, "Telma", "SYNTHETIC DEMO: Telma lene se mild itching aur khujli notice hui."),
    (6.2, "Telma", "SYNTHETIC DEMO: Blood pressure dawai Telma ke baad skin par khujli ho rahi thi."),
    (2.1, "Telma", "SYNTHETIC DEMO: Telma dose ke baad skin pe itching notice ki."),
]


def load_synthetic_data(tsv_path: Path = TSV_PATH, db_path: Path = db.DB_PATH, reset: bool = False) -> dict:
    db.init_db(db_path)
    if reset:
        # Remove stored photo files too, not just their database rows
        try:
            try:
                from . import photos
            except ImportError:
                import photos  # type: ignore[no-redef]
            photos.delete_stored(db.all_photo_keys(db_path))
        except Exception as exc:  # never block a reseed because of photo storage
            print(f"Warning: could not delete stored photos: {exc}")
        db.clear_all_reports(db_path)

    if not tsv_path.is_file():
        return {
            "tsv_rows": 0,
            "inserted_from_tsv": 0,
            "skipped_no_consent": 0,
            "duplicates_flagged": 0,
            "artifacts_stripped": 0,
            "dont_know_in_text_rows": 0,
            "demo_spike_rows_added": 0,
            "original_range": "n/a",
            "shifted_range": "n/a",
            "total_saved": 0,
            "total_non_duplicate": 0,
            "recognised_effect_pct": 0.0,
            "classified_pct": 0.0,
            "unrecognised_count": 0,
            "top_alert": None,
        }

    with tsv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, delimiter="\t")
        headers = next(reader, None)
        if not headers or len(headers) < 4:
            raise ValueError("Unexpected TSV format; expected at least 4 columns.")
        raw_rows = [row for row in reader if len(row) >= 4]

    parsed_rows: list[tuple[datetime, str, str, str]] = []
    for row in raw_rows:
        ts_str, consent_str, medicine_str, text_str = (
            row[0].strip(),
            row[1].strip(),
            row[2].strip(),
            row[3].strip(),
        )
        ts = datetime.strptime(ts_str, "%m/%d/%Y %H:%M:%S").replace(tzinfo=timezone.utc)
        parsed_rows.append((ts, consent_str, medicine_str, text_str))

    parsed_rows.sort(key=lambda r: r[0])
    max_ts = parsed_rows[-1][0]
    min_ts = parsed_rows[0][0]

    now_utc = datetime.now(timezone.utc)
    target_end = now_utc - timedelta(hours=25)
    shift_delta = target_end - max_ts

    skipped_no_consent = 0
    duplicates = 0
    artifacts_stripped = 0
    dont_know_resolved = 0
    seen_recent: dict[tuple[str, str], datetime] = {}
    bulk_rows: list[tuple] = []

    def _build_tuple(ts: datetime, med_raw: str, text_raw: str) -> tuple:
        nonlocal duplicates, artifacts_stripped, dont_know_resolved
        extracted = extract_report(text_raw, med_raw)
        if extracted["artifacts_removed"]:
            artifacts_stripped += 1
        if med_raw.lower() == "don't know" and "don't know" in text_raw.lower():
            dont_know_resolved += 1

        dup_key = (extracted["text_normalized"], extracted["medicine_standard"])
        prev_ts = seen_recent.get(dup_key)
        is_dup = 1 if (prev_ts is not None and (ts - prev_ts).total_seconds() <= db.DUPLICATE_WINDOW_MINUTES * 60) else 0
        if is_dup:
            duplicates += 1
        else:
            seen_recent[dup_key] = ts

        effects_with_source = [
            {"term": e["term"], "matched_text": e["matched_text"], "found_by": "dictionary"}
            for e in extracted["effects"]
        ]

        return (
            db.format_utc(ts),
            1,
            extracted["medicine_raw"],
            extracted["medicine_standard"],
            extracted["medicine_source"],
            text_raw.strip(),
            extracted["text_normalized"],
            json.dumps(effects_with_source, ensure_ascii=False),
            json.dumps(extracted["negated_effects"], ensure_ascii=False),
            1 if extracted["no_reaction"] else 0,
            1 if extracted["recognised"] else 0,
            "synthetic",
            1,
            is_dup,
            None,
            json.dumps(extracted["artifacts_removed"], ensure_ascii=False),
            "dictionary",
        )

    for orig_ts, consent_str, med_raw, text_raw in parsed_rows:
        if not consent_str.lower().startswith("yes"):
            skipped_no_consent += 1
            continue
        bulk_rows.append(_build_tuple(orig_ts + shift_delta, med_raw, text_raw))

    tsv_inserted = len(bulk_rows)
    for hours_ago, med_raw, text_raw in DEMO_SPIKE_ROWS:
        bulk_rows.append(_build_tuple(now_utc - timedelta(hours=hours_ago), med_raw, text_raw))

    db.bulk_insert_reports(bulk_rows, db_path=db_path)

    summary = db.get_summary(reference_now=now_utc, db_path=db_path)
    return {
        "database": db.backend_name(),
        "tsv_rows": len(raw_rows),
        "inserted_from_tsv": tsv_inserted,
        "skipped_no_consent": skipped_no_consent,
        "duplicates_flagged": duplicates,
        "artifacts_stripped": artifacts_stripped,
        "dont_know_in_text_rows": dont_know_resolved,
        "demo_spike_rows_added": len(DEMO_SPIKE_ROWS),
        "original_range": f"{min_ts.strftime('%Y-%m-%d')} to {max_ts.strftime('%Y-%m-%d')}",
        "shifted_range": f"{(min_ts + shift_delta).strftime('%Y-%m-%d')} to {(max_ts + shift_delta).strftime('%Y-%m-%d')}",
        "total_saved": summary["total_saved_including_duplicates"],
        "total_non_duplicate": summary["total_reports"],
        "recognised_effect_pct": summary["recognised_effect_pct"],
        "classified_pct": summary["classified_pct"],
        "unrecognised_count": summary["unrecognised_count"],
        "top_alert": summary["top_alert"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Load synthetic TSV data into SQLite or Postgres.")
    parser.add_argument("--reset", action="store_true", help="Clear existing reports before loading.")
    args = parser.parse_args()

    stats = load_synthetic_data(reset=args.reset)
    print(f"Synthetic Data Load Complete [{stats['database']}] (ALL rows marked channel='synthetic'):")
    print(f"  TSV rows read:            {stats['tsv_rows']}")
    print(f"  Inserted from TSV:        {stats['inserted_from_tsv']}")
    print(f"  Skipped (no consent):     {stats['skipped_no_consent']}")
    print(f"  Duplicates flagged:       {stats['duplicates_flagged']}")
    print(f"  Artifact phrases cleaned: {stats['artifacts_stripped']}")
    print(f"  'Don't know' in text:     {stats['dont_know_in_text_rows']}")
    print(f"  Demo spike rows (24h):    {stats['demo_spike_rows_added']}")
    print(f"  Original TSV date range:  {stats['original_range']}")
    print(f"  Shifted date range:       {stats['shifted_range']}")
    print(f"  Total saved in DB:        {stats['total_saved']} ({stats['total_non_duplicate']} non-duplicate)")
    print(f"  Side effect recognised %: {stats['recognised_effect_pct']}% (incl. no-reaction: {stats['classified_pct']}%)")
    print(f"  Unrecognised reports:     {stats['unrecognised_count']}")
    top = stats["top_alert"]
    if top:
        baseline = f"{top['avg_daily_prev_14d']}/day"
        ratio_txt = f"{top['ratio']}x" if top["ratio"] is not None else "new (0 baseline)"
        print(
            f"  Top spike alert:          {top['medicine']} -> {top['effect']} "
            f"({top['count_24h']} in 24h vs {baseline}, {ratio_txt})"
        )
    else:
        print("  Top spike alert:          None")


if __name__ == "__main__":
    main()
