"""Load synthetic_responses_raw.tsv into SQLite with shifted dates and a 24h demo spike.

All loaded and demo-spike rows are strictly marked channel='synthetic' and is_synthetic=1.
Run on Windows:
    py -m backend.load_synthetic --reset
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import db
from .extractor import extract_report

TSV_PATH = Path(__file__).resolve().parent.parent / "synthetic_responses_raw.tsv"

# Clearly-synthetic demo spike rows placed inside the last 24 hours so reviewers
# can inspect the spike alert workflow immediately on first run.
DEMO_SPIKE_ROWS: list[tuple[float, str, str]] = [
    (20.0, "Telma", "SYNTHETIC DEMO: Telma lene ke thodi der baad skin par halki itching mehsoos hui."),
    (16.0, "Telma", "SYNTHETIC DEMO: Telma tablet ke baad haath par khujli jaisa laga."),
    (11.5, "Telma", "SYNTHETIC DEMO: Telma lene se mild itching aur khujli notice hui."),
    (6.2, "Telma", "SYNTHETIC DEMO: Blood pressure dawai Telma ke baad skin par khujli ho rahi thi."),
    (2.1, "Telma", "SYNTHETIC DEMO: Telma dose ke baad skin pe itching notice ki."),
]


def load_synthetic_data(tsv_path: Path = TSV_PATH, db_path: Path = db.DB_PATH, reset: bool = False) -> dict:
    if reset:
        for suffix in ("", "-wal", "-shm"):
            p = Path(f"{db_path}{suffix}")
            if p.exists():
                p.unlink()
    db.init_db(db_path)

    with tsv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, delimiter="\t")
        headers = next(reader, None)
        if not headers or len(headers) < 4:
            raise ValueError("Unexpected TSV format; expected at least 4 columns.")
        raw_rows = [row for row in reader if len(row) >= 4]

    parsed_rows: list[tuple[datetime, str, str, str]] = []
    for row in raw_rows:
        ts_str, consent_str, medicine_str, text_str = row[0].strip(), row[1].strip(), row[2].strip(), row[3].strip()
        ts = datetime.strptime(ts_str, "%m/%d/%Y %H:%M:%S").replace(tzinfo=timezone.utc)
        parsed_rows.append((ts, consent_str, medicine_str, text_str))

    parsed_rows.sort(key=lambda r: r[0])
    max_ts = parsed_rows[-1][0]
    min_ts = parsed_rows[0][0]

    # Shift timestamps so the latest synthetic row lands yesterday (strictly before the 24h spike window).
    now_utc = datetime.now(timezone.utc)
    target_end = now_utc - timedelta(hours=25)
    shift_delta = target_end - max_ts

    inserted = 0
    skipped_no_consent = 0
    duplicates = 0
    artifacts_stripped = 0
    dont_know_resolved = 0

    with db.get_connection(db_path) as conn:
        for orig_ts, consent_str, med_raw, text_raw in parsed_rows:
            if not consent_str.lower().startswith("yes"):
                skipped_no_consent += 1
                continue
            shifted_ts = orig_ts + shift_delta
            extracted = extract_report(text_raw, med_raw)
            if extracted["artifacts_removed"]:
                artifacts_stripped += 1
            if med_raw.lower() == "don't know" and "don't know" in text_raw.lower():
                dont_know_resolved += 1

            saved = db.save_report(
                extracted=extracted,
                text_raw=text_raw,
                channel="synthetic",
                consent=True,
                created_at=shifted_ts,
                is_synthetic=True,
                conn=conn,
            )
            inserted += 1
            if saved["is_duplicate"]:
                duplicates += 1

        # Add synthetic demo spike in the last 24 hours
        spike_inserted = 0
        for hours_ago, med_raw, text_raw in DEMO_SPIKE_ROWS:
            spike_ts = now_utc - timedelta(hours=hours_ago)
            extracted = extract_report(text_raw, med_raw)
            db.save_report(
                extracted=extracted,
                text_raw=text_raw,
                channel="synthetic",
                consent=True,
                created_at=spike_ts,
                is_synthetic=True,
                conn=conn,
            )
            spike_inserted += 1

    summary = db.get_summary(reference_now=now_utc, db_path=db_path)
    return {
        "tsv_rows": len(raw_rows),
        "inserted_from_tsv": inserted,
        "skipped_no_consent": skipped_no_consent,
        "duplicates_flagged": duplicates,
        "artifacts_stripped": artifacts_stripped,
        "dont_know_in_text_rows": dont_know_resolved,
        "demo_spike_rows_added": spike_inserted,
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
    parser = argparse.ArgumentParser(description="Load synthetic TSV data into SQLite.")
    parser.add_argument("--reset", action="store_true", help="Delete existing DB before loading.")
    args = parser.parse_args()

    stats = load_synthetic_data(reset=args.reset)
    print("Synthetic Data Load Complete (ALL rows marked channel='synthetic'):")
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
