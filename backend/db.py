"""Dual-mode storage and analytics layer for SideEffect Radar v2.

- Uses local SQLite when DATABASE_URL is not set (laptop dev).
- Uses Supabase Postgres (psycopg[binary]) when DATABASE_URL is set (Render deploy).

Privacy guarantee: no names, emails, phones, locations, IP addresses, or device IDs
are ever written to the database.
"""

from __future__ import annotations

import json
import re
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

DB_PATH = Path(__file__).resolve().parent / "sideeffect_radar.db"
ALLOWED_CHANNELS = ("web", "qr", "google_form", "synthetic")
DUPLICATE_WINDOW_MINUTES = 10


def _database_url() -> str:
    raw = os.environ.get("DATABASE_URL", "").strip()
    if raw.startswith("postgres://"):
        raw = "postgresql://" + raw[len("postgres://") :]
    return raw


def db_schema() -> str:
    """Postgres schema for v2's tables. Default "v2", so v2 never touches v1's tables
    (v1 uses "public" in the same Supabase database). Override with DB_SCHEMA."""
    name = os.environ.get("DB_SCHEMA", "v2").strip().lower() or "v2"
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", name):
        raise ValueError(f"Invalid DB_SCHEMA {name!r}: use letters, numbers and underscores only.")
    return name


_schema_ready = False


def is_postgres() -> bool:
    return bool(_database_url())


def backend_name() -> str:
    return f"postgres (schema {db_schema()})" if is_postgres() else "sqlite"


def _ph() -> str:
    """SQL parameter placeholder for the active database engine."""
    return "%s" if is_postgres() else "?"


def _effects_len_sql() -> str:
    if is_postgres():
        return "jsonb_array_length(effects_json::jsonb)"
    return "json_array_length(effects_json)"


@contextmanager
def get_connection(db_path: Path = DB_PATH) -> Iterator[Any]:
    url = _database_url()
    if url:
        import psycopg
        from psycopg.rows import dict_row

        global _schema_ready
        conn = psycopg.connect(url, row_factory=dict_row, connect_timeout=15)
        schema = db_schema()
        if not _schema_ready:
            conn.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
            conn.commit()
            _schema_ready = True
        conn.execute(f'SET search_path TO "{schema}"')
        conn.commit()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    else:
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
        if is_postgres():
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS reports (
                    id BIGSERIAL PRIMARY KEY,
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
                    duplicate_of BIGINT REFERENCES reports(id),
                    artifacts_removed_json TEXT NOT NULL DEFAULT '[]',
                    extractor TEXT
                )
                """
            )
            # Safe migration for existing tables created before MuRIL was added
            conn.execute("ALTER TABLE reports ADD COLUMN IF NOT EXISTS extractor TEXT")
        else:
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
                    artifacts_removed_json TEXT NOT NULL DEFAULT '[]',
                    extractor TEXT
                )
                """
            )
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(reports)").fetchall()}
            if "extractor" not in cols:
                conn.execute("ALTER TABLE reports ADD COLUMN extractor TEXT")

        id_type = "BIGSERIAL PRIMARY KEY" if is_postgres() else "INTEGER PRIMARY KEY AUTOINCREMENT"
        ref_type = "BIGINT" if is_postgres() else "INTEGER"
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS report_photos (
                id {id_type},
                report_id {ref_type} NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
                storage_key TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                width INTEGER NOT NULL,
                height INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                delete_after TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_photos_report ON report_photos(report_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_photos_delete_after ON report_photos(delete_after)")

        conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_created_at ON reports(created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_medicine ON reports(medicine_standard)")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_reports_dup_lookup ON reports(text_normalized, medicine_standard, created_at)"
        )


def clear_all_reports(db_path: Path = DB_PATH) -> None:
    """Remove all report rows (used by admin reseed / --reset)."""
    with get_connection(db_path) as conn:
        if is_postgres():
            conn.execute("TRUNCATE TABLE report_photos, reports RESTART IDENTITY")
        else:
            conn.execute("DELETE FROM report_photos")
            conn.execute("DELETE FROM reports")
            conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('reports', 'report_photos')")


def count_reports(db_path: Path = DB_PATH) -> int:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM reports").fetchone()
        return int(row["cnt"] or 0)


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


def _row_to_dict(row: Any) -> dict[str, Any]:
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
        "extractor": row["extractor"] if "extractor" in row.keys() else None,
    }


def _save_report_with_conn(
    conn: Any,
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

    p = _ph()
    now_dt = created_at or datetime.now(timezone.utc)
    created_str = format_utc(now_dt)
    window_start = format_utc(now_dt - timedelta(minutes=DUPLICATE_WINDOW_MINUTES))

    dup_row = conn.execute(
        f"""
        SELECT id FROM reports
        WHERE text_normalized = {p}
          AND medicine_standard = {p}
          AND created_at >= {p}
          AND created_at <= {p}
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
    extractor_name = extracted.get("extractor") or "dictionary"

    params = (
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
        json.dumps(extracted.get("artifacts_removed", []), ensure_ascii=False),
        extractor_name,
    )

    if is_postgres():
        row = conn.execute(
            f"""
            INSERT INTO reports (
                created_at, consent, medicine_raw, medicine_standard, medicine_source,
                text_raw, text_normalized, effects_json, negated_json,
                no_reaction, recognised, channel, is_synthetic, is_duplicate,
                duplicate_of, artifacts_removed_json, extractor
            ) VALUES ({', '.join([p] * 17)})
            RETURNING *
            """,
            params,
        ).fetchone()
        return _row_to_dict(row)

    cur = conn.execute(
        f"""
        INSERT INTO reports (
            created_at, consent, medicine_raw, medicine_standard, medicine_source,
            text_raw, text_normalized, effects_json, negated_json,
            no_reaction, recognised, channel, is_synthetic, is_duplicate,
            duplicate_of, artifacts_removed_json, extractor
        ) VALUES ({', '.join([p] * 17)})
        """,
        params,
    )
    new_id = cur.lastrowid
    row = conn.execute(f"SELECT * FROM reports WHERE id = {p}", (new_id,)).fetchone()
    return _row_to_dict(row)


def save_report(
    extracted: dict[str, Any],
    text_raw: str,
    channel: str,
    consent: bool = True,
    created_at: datetime | None = None,
    is_synthetic: bool = False,
    db_path: Path = DB_PATH,
    conn: Any | None = None,
) -> dict[str, Any]:
    if conn is not None:
        return _save_report_with_conn(conn, extracted, text_raw, channel, consent, created_at, is_synthetic)
    with get_connection(db_path) as local_conn:
        return _save_report_with_conn(local_conn, extracted, text_raw, channel, consent, created_at, is_synthetic)


def bulk_insert_reports(rows: list[tuple[Any, ...]], db_path: Path = DB_PATH) -> int:
    """Bulk-insert pre-processed report tuples using executemany."""
    if not rows:
        return 0
    p = _ph()
    sql = f"""
        INSERT INTO reports (
            created_at, consent, medicine_raw, medicine_standard, medicine_source,
            text_raw, text_normalized, effects_json, negated_json,
            no_reaction, recognised, channel, is_synthetic, is_duplicate,
            duplicate_of, artifacts_removed_json, extractor
        ) VALUES ({', '.join([p] * 17)})
    """
    with get_connection(db_path) as conn:
        if is_postgres():
            with conn.cursor() as cur:
                cur.executemany(sql, rows)
        else:
            conn.executemany(sql, rows)
    return len(rows)


def list_reports(
    limit: int = 50,
    offset: int = 0,
    date: str | None = None,
    medicine: str | None = None,
    channel: str | None = None,
    include_duplicates: bool = True,
    db_path: Path = DB_PATH,
) -> list[dict[str, Any]]:
    p = _ph()
    clauses: list[str] = []
    params: list[Any] = []

    if date:
        clauses.append(f"substr(created_at, 1, 10) = {p}")
        params.append(date)
    if medicine:
        clauses.append(f"medicine_standard = {p}")
        params.append(medicine)
    if channel:
        clauses.append(f"channel = {p}")
        params.append(channel)
    if not include_duplicates:
        clauses.append("is_duplicate = 0")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT * FROM reports
        {where_sql}
        ORDER BY created_at DESC, id DESC
        LIMIT {p} OFFSET {p}
    """
    params.extend([limit, offset])

    with get_connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
        return _attach_photo_counts(conn, [_row_to_dict(r) for r in rows])


REVIEW_KINDS = {
    # Side effect not read: no effect found and not a "no reaction" report
    "effect": "recognised = 0",
    # Medicine typed in the form but not found in the medicine list
    "medicine": "medicine_source = 'not_in_list'",
}


def list_review_queue(kind: str, limit: int = 20, db_path: Path = DB_PATH) -> dict[str, Any]:
    """Reports the extractor could not fully read, for reviewers to update the dictionary."""
    condition = REVIEW_KINDS[kind]
    p = _ph()
    with get_connection(db_path) as conn:
        count_row = conn.execute(
            f"SELECT COUNT(*) AS n FROM reports WHERE is_duplicate = 0 AND {condition}"
        ).fetchone()
        rows = conn.execute(
            f"""
            SELECT * FROM reports
            WHERE is_duplicate = 0 AND {condition}
            ORDER BY created_at DESC, id DESC
            LIMIT {p}
            """,
            [limit],
        ).fetchall()
        items = _attach_photo_counts(conn, [_row_to_dict(r) for r in rows])
    return {"kind": kind, "count": int(count_row["n"] or 0), "items": items}


# ---------------------------------------------------------------------------
# Report photos (files live in photo storage; the database keeps a reference)
# ---------------------------------------------------------------------------
def photo_retention_days() -> int:
    try:
        return max(1, int(os.environ.get("PHOTO_RETENTION_DAYS", "90")))
    except ValueError:
        return 90


def add_photo(
    report_id: int, storage_key: str, size_bytes: int, width: int, height: int, db_path: Path = DB_PATH
) -> int:
    now = datetime.now(timezone.utc)
    p = _ph()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            f"""
            INSERT INTO report_photos (report_id, storage_key, size_bytes, width, height, created_at, delete_after)
            VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p})
            {"RETURNING id" if is_postgres() else ""}
            """,
            [report_id, storage_key, size_bytes, width, height, format_utc(now),
             format_utc(now + timedelta(days=photo_retention_days()))],
        )
        return int(cur.fetchone()["id"]) if is_postgres() else int(cur.lastrowid)


def list_photos(report_id: int, db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    p = _ph()
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"""SELECT id, report_id, size_bytes, width, height, created_at, delete_after
                FROM report_photos WHERE report_id = {p} ORDER BY id""",
            [report_id],
        ).fetchall()
    return [dict(r) for r in rows]


def get_photo(photo_id: int, db_path: Path = DB_PATH) -> dict[str, Any] | None:
    p = _ph()
    with get_connection(db_path) as conn:
        row = conn.execute(f"SELECT * FROM report_photos WHERE id = {p}", [photo_id]).fetchone()
    return dict(row) if row else None


def expired_photos(db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    p = _ph()
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT id, storage_key FROM report_photos WHERE delete_after < {p}",
            [format_utc(datetime.now(timezone.utc))],
        ).fetchall()
    return [dict(r) for r in rows]


def all_photo_keys(db_path: Path = DB_PATH) -> list[str]:
    with get_connection(db_path) as conn:
        try:
            rows = conn.execute("SELECT storage_key FROM report_photos").fetchall()
        except Exception:
            return []
    return [r["storage_key"] for r in rows]


def delete_photo_rows(photo_ids: list[int], db_path: Path = DB_PATH) -> None:
    if not photo_ids:
        return
    p = _ph()
    with get_connection(db_path) as conn:
        conn.execute(
            f"DELETE FROM report_photos WHERE id IN ({', '.join([p] * len(photo_ids))})", photo_ids
        )


def _attach_photo_counts(conn: Any, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not items:
        return items
    p = _ph()
    ids = [it["id"] for it in items]
    rows = conn.execute(
        f"""SELECT report_id, COUNT(*) AS n FROM report_photos
            WHERE report_id IN ({', '.join([p] * len(ids))}) GROUP BY report_id""",
        ids,
    ).fetchall()
    counts = {int(r["report_id"]): int(r["n"]) for r in rows}
    for it in items:
        it["photo_count"] = counts.get(int(it["id"]), 0)
    return items


def list_medicines(db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    eff_len = _effects_len_sql()
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT
                medicine_standard AS medicine,
                COUNT(*) AS report_count,
                SUM(CASE WHEN {eff_len} > 0 THEN 1 ELSE 0 END) AS with_effects_count,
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
    p = _ph()
    now = reference_now or datetime.now(timezone.utc)
    cutoff = format_utc(now - timedelta(days=30))

    clauses = ["is_duplicate = 0", f"created_at >= {p}"]
    params: list[Any] = [cutoff]
    if medicine:
        clauses.append(f"medicine_standard = {p}")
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
    p = _ph()
    now = reference_now or datetime.now(timezone.utc)
    start_24h = format_utc(now - timedelta(hours=24))
    start_prev_14d = format_utc(now - timedelta(days=15))
    end_now = format_utc(now)

    counts_24h: dict[tuple[str, str], int] = {}
    counts_prev_14d: dict[tuple[str, str], int] = {}

    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT medicine_standard, effects_json, created_at
            FROM reports
            WHERE is_duplicate = 0
              AND medicine_standard != 'Unknown'
              AND created_at >= {p}
              AND created_at <= {p}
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
    p = _ph()
    clauses = ["is_duplicate = 0"]
    params: list[Any] = []
    if month:
        clauses.append(f"substr(created_at, 1, 7) = {p}")
        params.append(month)
    if medicine:
        clauses.append(f"medicine_standard = {p}")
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
    p = _ph()
    clauses = ["is_duplicate = 0"]
    params: list[Any] = []
    if medicine:
        clauses.append(f"medicine_standard = {p}")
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
    eff_len = _effects_len_sql()
    with get_connection(db_path) as conn:
        row = conn.execute(
            f"""
            SELECT
                COUNT(*) AS total_all,
                SUM(CASE WHEN is_duplicate = 0 THEN 1 ELSE 0 END) AS total_non_duplicate,
                SUM(CASE WHEN is_duplicate = 1 THEN 1 ELSE 0 END) AS duplicate_count,
                SUM(CASE WHEN is_duplicate = 0 AND {eff_len} > 0 THEN 1 ELSE 0 END) AS with_effect_count,
                SUM(CASE WHEN is_duplicate = 0 AND no_reaction = 1 AND {eff_len} = 0 THEN 1 ELSE 0 END) AS no_reaction_count,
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
