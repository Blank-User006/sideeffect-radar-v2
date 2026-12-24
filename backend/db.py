"""SQLite storage and analytics queries for SideEffect Radar v2.

Privacy guarantee: no names, emails, phones, locations, IP addresses, or device IDs
are ever written to this database.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

DB_PATH = Path(__file__).resolve().parent / "sideeffect_radar.db"
ALLOWED_CHANNELS = ("web", "qr", "google_form", "synthetic")
DUPLICATE_WINDOW_MINUTES = 10


@contextmanager
def get_connection(db_path: Path = DB_PATH) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path = DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                consent INTEGER NOT NULL CHECK (consent = 1),
                medicine_raw TEXT NOT NULL,
                medicine_standard TEXT NOT NULL,
                medicine_source TEXT NOT NULL,
                text_raw TEXT NOT NULL,
                text_normalized TEXT NOT NULL,
                effects_json TEXT NOT NULL,
                negated_json TEXT NOT NULL,
                no_reaction INTEGER NOT NULL DEFAULT 0,
                recognised INTEGER NOT NULL DEFAULT 0,
                channel TEXT NOT NULL CHECK (channel IN ('web', 'qr', 'google_form', 'synthetic')),
                is_synthetic INTEGER NOT NULL DEFAULT 0,
                is_duplicate INTEGER NOT NULL DEFAULT 0,
                duplicate_of INTEGER REFERENCES reports(id),
                artifacts_removed_json TEXT NOT NULL DEFAULT '[]'
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_created_at ON reports(created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_medicine ON reports(medicine_standard)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_dup_lookup ON reports(text_normalized, medicine_standard, created_at)")
        conn.commit()


def format_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(value: str) -> datetime:
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "medicine_raw": row["medicine_raw"],
        "medicine_standard": row["medicine_standard"],
        "medicine_source": row["medicine_source"],
        "text_raw": row["text_raw"],
        "effects": json.loads(row["effects_json"]),
        "negated_effects": json.loads(row["negated_json"]),
        "no_reaction": bool(row["no_reaction"]),
        "recognised": bool(row["recognised"]),
        "channel": row["channel"],
        "is_synthetic": bool(row["is_synthetic"]),
        "is_duplicate": bool(row["is_duplicate"]),
        "duplicate_of": row["duplicate_of"],
        "artifacts_removed": json.loads(row["artifacts_removed_json"]),
    }


def _save_report_with_conn(
    conn: sqlite3.Connection,
    extracted: dict[str, Any],
    text_raw: str,
    channel: str,
    consent: bool = True,
    created_at: datetime | None = None,
    is_synthetic: bool = False,
) -> dict[str, Any]:
    if not consent:
        raise ValueError("18+ consent is required.")
    if channel not in ALLOWED_CHANNELS:
        raise ValueError(f"Invalid channel: {channel}")

    now_dt = created_at or datetime.now(timezone.utc)
    created_str = format_utc(now_dt)
    window_start = format_utc(now_dt - timedelta(minutes=DUPLICATE_WINDOW_MINUTES))

    dup_row = conn.execute(
        """
        SELECT id FROM reports
        WHERE text_normalized = ?
          AND medicine_standard = ?
          AND created_at >= ?
          AND created_at <= ?
        ORDER BY created_at ASC
        LIMIT 1
        """,
        (
            extracted["text_normalized"],
            extracted["medicine_standard"],
            window_start,
            created_str,
        ),
    ).fetchone()

    is_duplicate = 1 if dup_row else 0
    duplicate_of = int(dup_row["id"]) if dup_row else None

    cur = conn.execute(
        """
        INSERT INTO reports (
            created_at, consent, medicine_raw, medicine_standard, medicine_source,
            text_raw, text_normalized, effects_json, negated_json,
            no_reaction, recognised, channel, is_synthetic, is_duplicate,
            duplicate_of, artifacts_removed_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            created_str,
            1,
            extracted["medicine_raw"],
            extracted["medicine_standard"],
            extracted["medicine_source"],
            text_raw.strip(),
            extracted["text_normalized"],
            json.dumps(extracted["effects"], ensure_ascii=False),
            json.dumps(extracted["negated_effects"], ensure_ascii=False),
            1 if extracted["no_reaction"] else 0,
            1 if extracted["recognised"] else 0,
            channel,
            1 if is_synthetic or channel == "synthetic" else 0,
            is_duplicate,
            duplicate_of,
            json.dumps(extracted["artifacts_removed"], ensure_ascii=False),
        ),
    )
    new_id = cur.lastrowid
    row = conn.execute("SELECT * FROM reports WHERE id = ?", (new_id,)).fetchone()
    return _row_to_dict(row)


def save_report(
    extracted: dict[str, Any],
    text_raw: str,
    channel: str,
    consent: bool = True,
    created_at: datetime | None = None,
    is_synthetic: bool = False,
    db_path: Path = DB_PATH,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    if conn is not None:
        return _save_report_with_conn(conn, extracted, text_raw, channel, consent, created_at, is_synthetic)
    with get_connection(db_path) as local_conn:
        return _save_report_with_conn(local_conn, extracted, text_raw, channel, consent, created_at, is_synthetic)


def list_reports(
    limit: int = 50,
    offset: int = 0,
    date: str | None = None,
    medicine: str | None = None,
    channel: str | None = None,
    include_duplicates: bool = True,
    db_path: Path = DB_PATH,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if date:
        clauses.append("substr(created_at, 1, 10) = ?")
        params.append(date)
    if medicine:
        clauses.append("medicine_standard = ?")
        params.append(medicine)
    if channel:
        clauses.append("channel = ?")
        params.append(channel)
    if not include_duplicates:
        clauses.append("is_duplicate = 0")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT * FROM reports
        {where_sql}
        ORDER BY created_at DESC, id DESC
        LIMIT ? OFFSET ?
    """
    params.extend([limit, offset])

    with get_connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_dict(r) for r in rows]


def list_medicines(db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                medicine_standard AS medicine,
                COUNT(*) AS report_count,
                SUM(CASE WHEN json_array_length(effects_json) > 0 THEN 1 ELSE 0 END) AS with_effects_count,
                SUM(CASE WHEN no_reaction = 1 THEN 1 ELSE 0 END) AS no_reaction_count,
                MAX(created_at) AS latest_report_at
            FROM reports
            WHERE is_duplicate = 0
            GROUP BY medicine_standard
            ORDER BY report_count DESC, medicine_standard ASC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def get_effects_last_30_days(
    medicine: str | None = None,
    reference_now: datetime | None = None,
    db_path: Path = DB_PATH,
) -> list[dict[str, Any]]:
    now = reference_now or datetime.now(timezone.utc)
    cutoff = format_utc(now - timedelta(days=30))

    clauses = ["is_duplicate = 0", "created_at >= ?"]
    params: list[Any] = [cutoff]
    if medicine:
        clauses.append("medicine_standard = ?")
        params.append(medicine)

    sql = f"SELECT medicine_standard, effects_json FROM reports WHERE {' AND '.join(clauses)}"
    counts: dict[tuple[str, str], int] = {}
    with get_connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    for row in rows:
        med = row["medicine_standard"]
        for eff in json.loads(row["effects_json"]):
            key = (med, eff["term"])
            counts[key] = counts.get(key, 0) + 1

    result = [
        {"medicine": med, "effect": term, "count_30d": cnt}
        for (med, term), cnt in counts.items()
    ]
    result.sort(key=lambda x: (-x["count_30d"], x["medicine"], x["effect"]))
    return result


def get_spike_alerts(
    reference_now: datetime | None = None,
    db_path: Path = DB_PATH,
) -> list[dict[str, Any]]:
    """Spike rule: >= 3 non-duplicate reports in last 24h AND > 2x daily avg of prev 14 days."""
    now = reference_now or datetime.now(timezone.utc)
    start_24h = format_utc(now - timedelta(hours=24))
    start_prev_14d = format_utc(now - timedelta(days=15))
    end_now = format_utc(now)

    counts_24h: dict[tuple[str, str], int] = {}
    counts_prev_14d: dict[tuple[str, str], int] = {}

    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT medicine_standard, effects_json, created_at
            FROM reports
            WHERE is_duplicate = 0
              AND medicine_standard != 'Unknown'
              AND created_at >= ?
              AND created_at <= ?
            """,
            (start_prev_14d, end_now),
        ).fetchall()

    for row in rows:
        ts = row["created_at"]
        med = row["medicine_standard"]
        effects = json.loads(row["effects_json"])
        for eff in effects:
            key = (med, eff["term"])
            if ts >= start_24h:
                counts_24h[key] = counts_24h.get(key, 0) + 1
            else:
                counts_prev_14d[key] = counts_prev_14d.get(key, 0) + 1

    alerts: list[dict[str, Any]] = []
    for (med, term), c24 in counts_24h.items():
        if c24 < 3:
            continue
        c14 = counts_prev_14d.get((med, term), 0)
        avg_daily = c14 / 14.0
        if c24 > 2.0 * avg_daily:
            ratio = round(c24 / avg_daily, 2) if avg_daily > 0 else None
            alerts.append(
                {
                    "medicine": med,
                    "effect": term,
                    "count_24h": c24,
                    "count_prev_14d": c14,
                    "avg_daily_prev_14d": round(avg_daily, 2),
                    "ratio": ratio,
                    "window_start": start_24h,
                    "window_end": end_now,
                    "note": "Pattern flagged for human expert review. Not medical advice.",
                }
            )

    alerts.sort(
        key=lambda a: (
            -a["count_24h"],
            -(a["ratio"] if a["ratio"] is not None else 9999.0),
            a["medicine"],
            a["effect"],
        )
    )
    return alerts


def get_channel_counts(db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    counts = {ch: 0 for ch in ALLOWED_CHANNELS}
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT channel, COUNT(*) AS cnt
            FROM reports
            WHERE is_duplicate = 0
            GROUP BY channel
            """
        ).fetchall()
    for row in rows:
        counts[row["channel"]] = int(row["cnt"])
    return [{"channel": ch, "count": counts[ch]} for ch in ALLOWED_CHANNELS]


def get_daily_counts(
    month: str | None = None,
    medicine: str | None = None,
    db_path: Path = DB_PATH,
) -> list[dict[str, Any]]:
    clauses = ["is_duplicate = 0"]
    params: list[Any] = []
    if month:
        clauses.append("substr(created_at, 1, 7) = ?")
        params.append(month)
    if medicine:
        clauses.append("medicine_standard = ?")
        params.append(medicine)

    sql = f"""
        SELECT substr(created_at, 1, 10) AS date, COUNT(*) AS count
        FROM reports
        WHERE {' AND '.join(clauses)}
        GROUP BY date
        ORDER BY date ASC
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [{"date": r["date"], "count": int(r["count"])} for r in rows]


def get_monthly_counts(
    medicine: str | None = None,
    db_path: Path = DB_PATH,
) -> list[dict[str, Any]]:
    clauses = ["is_duplicate = 0"]
    params: list[Any] = []
    if medicine:
        clauses.append("medicine_standard = ?")
        params.append(medicine)

    sql = f"""
        SELECT substr(created_at, 1, 7) AS month, COUNT(*) AS count
        FROM reports
        WHERE {' AND '.join(clauses)}
        GROUP BY month
        ORDER BY month ASC
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [{"month": r["month"], "count": int(r["count"])} for r in rows]


def get_summary(
    reference_now: datetime | None = None,
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_all,
                SUM(CASE WHEN is_duplicate = 0 THEN 1 ELSE 0 END) AS total_non_duplicate,
                SUM(CASE WHEN is_duplicate = 1 THEN 1 ELSE 0 END) AS duplicate_count,
                SUM(CASE WHEN is_duplicate = 0 AND json_array_length(effects_json) > 0 THEN 1 ELSE 0 END) AS with_effect_count,
                SUM(CASE WHEN is_duplicate = 0 AND no_reaction = 1 AND json_array_length(effects_json) = 0 THEN 1 ELSE 0 END) AS no_reaction_count,
                SUM(CASE WHEN is_duplicate = 0 AND recognised = 0 THEN 1 ELSE 0 END) AS unrecognised_count,
                SUM(CASE WHEN is_synthetic = 1 THEN 1 ELSE 0 END) AS synthetic_count,
                MAX(created_at) AS latest_report_at
            FROM reports
            """
        ).fetchone()

    total_non_dup = int(row["total_non_duplicate"] or 0)
    with_effect = int(row["with_effect_count"] or 0)
    no_reaction = int(row["no_reaction_count"] or 0)
    unrecognised = int(row["unrecognised_count"] or 0)
    dup_count = int(row["duplicate_count"] or 0)
    synthetic_count = int(row["synthetic_count"] or 0)

    recognised_effect_pct = round(100.0 * with_effect / total_non_dup, 1) if total_non_dup else 0.0
    classified_pct = round(100.0 * (with_effect + no_reaction) / total_non_dup, 1) if total_non_dup else 0.0

    alerts = get_spike_alerts(reference_now=reference_now, db_path=db_path)

    return {
        "total_reports": total_non_dup,
        "total_saved_including_duplicates": int(row["total_all"] or 0),
        "duplicate_count": dup_count,
        "with_effect_count": with_effect,
        "no_reaction_count": no_reaction,
        "unrecognised_count": unrecognised,
        "recognised_effect_pct": recognised_effect_pct,
        "classified_pct": classified_pct,
        "has_synthetic": synthetic_count > 0,
        "synthetic_count": synthetic_count,
        "latest_report_at": row["latest_report_at"],
        "alert_count": len(alerts),
        "top_alert": alerts[0] if alerts else None,
        "disclaimer": "Flags patterns for human expert review. Not medical advice.",
    }
