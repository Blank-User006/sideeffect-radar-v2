"""FastAPI backend for SideEffect Radar v2.

Run on Windows:
    py -m uvicorn backend.main:app --reload --port 8000

Privacy rules:
- Consent (18+) is strictly required on report submission.
- No names, emails, phones, locations, IP addresses, or device IDs are stored or logged.
- Per-device rate limiting uses an in-memory HMAC digest with an ephemeral startup salt.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections import deque
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from . import db
from .extractor import extract_report, list_dictionary_summary

# Ephemeral in-memory rate-limit state (never written to disk, DB, or logs)
_RATE_LIMIT_SALT = secrets.token_bytes(32)
_RATE_LIMIT_WINDOW_SEC = 60.0
_RATE_LIMIT_MAX_REQUESTS = 15
_rate_buckets: dict[str, deque[float]] = {}


def _record_and_check_bucket(raw_key: str, now: float, cutoff: float) -> bool:
    """Return True if request is allowed for this hashed key (without recording on deny)."""
    bucket_key = hmac.new(_RATE_LIMIT_SALT, raw_key.encode("utf-8"), hashlib.sha256).hexdigest()
    dq = _rate_buckets.get(bucket_key)
    if dq is None:
        dq = deque()
        _rate_buckets[bucket_key] = dq
    while dq and dq[0] < cutoff:
        dq.popleft()
    return len(dq) < _RATE_LIMIT_MAX_REQUESTS


def _record_bucket(raw_key: str, now: float) -> None:
    bucket_key = hmac.new(_RATE_LIMIT_SALT, raw_key.encode("utf-8"), hashlib.sha256).hexdigest()
    dq = _rate_buckets.get(bucket_key)
    if dq is None:
        dq = deque()
        _rate_buckets[bucket_key] = dq
    dq.append(now)


def _check_rate_limit(request: Request) -> None:
    """Enforce per-IP AND per-device sliding-window rate limits purely in memory.

    Rotating or omitting X-Device-Id cannot bypass the limit because the salted hash
    of the client IP is always checked independently. Neither the IP nor the device ID
    is ever stored, logged, or returned.
    """
    now = time.monotonic()
    cutoff = now - _RATE_LIMIT_WINDOW_SEC

    # Occasional cleanup of stale buckets so memory stays bounded
    if len(_rate_buckets) > 2000:
        stale_keys = [k for k, dq in _rate_buckets.items() if not dq or dq[-1] < cutoff]
        for k in stale_keys:
            _rate_buckets.pop(k, None)

    client_host = request.client.host if request.client else "unknown"
    keys = [f"ip:{client_host}"]

    device_id = request.headers.get("x-device-id", "").strip()
    if device_id:
        keys.append(f"dev:{device_id}")

    for raw_key in keys:
        if not _record_and_check_bucket(raw_key, now, cutoff):
            raise HTTPException(
                status_code=429,
                detail="Too many reports submitted from this device or network. Please wait a minute and try again.",
            )

    for raw_key in keys:
        _record_bucket(raw_key, now)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    yield


app = FastAPI(
    title="SideEffect Radar v2 API",
    version="2.0.0",
    description=(
        "Anonymous Hinglish medicine side-effect reporting and pattern-flagging API. "
        "Flags patterns for human expert review. Not medical advice."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-Device-Id"],
)


class ReportCreate(BaseModel):
    consent: bool = Field(..., description="Must be true (18+ anonymous research consent).")
    medicine: str = Field(default="Don't know", max_length=120)
    text: str = Field(..., min_length=1, max_length=2000)
    channel: Literal["web", "qr", "google_form", "synthetic"] = "web"

    @field_validator("consent")
    @classmethod
    def consent_must_be_true(cls, v: bool) -> bool:
        if v is not True:
            raise ValueError("You must confirm you are 18+ and consent to anonymous reporting.")
        return v

    @field_validator("text")
    @classmethod
    def text_min_length(cls, v: str) -> str:
        stripped = v.strip()
        if len(stripped) < 8:
            raise ValueError("Please enter at least 8 characters describing what happened.")
        return stripped


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "sideeffect-radar-v2"}


@app.post("/api/reports", status_code=201)
def create_report(payload: ReportCreate, request: Request) -> dict:
    _check_rate_limit(request)
    extracted = extract_report(payload.text, payload.medicine)
    saved = db.save_report(
        extracted=extracted,
        text_raw=payload.text,
        channel=payload.channel,
        consent=payload.consent,
        is_synthetic=(payload.channel == "synthetic"),
    )
    return {
        "report": saved,
        "disclaimer": "Anonymous report saved. Flags patterns for human expert review. Not medical advice.",
    }


@app.get("/api/reports")
def get_reports(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    date: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    medicine: str | None = Query(default=None),
    channel: Literal["web", "qr", "google_form", "synthetic"] | None = Query(default=None),
    include_duplicates: bool = Query(default=True),
) -> dict:
    items = db.list_reports(
        limit=limit,
        offset=offset,
        date=date,
        medicine=medicine,
        channel=channel,
        include_duplicates=include_duplicates,
    )
    return {"items": items, "count": len(items)}


@app.get("/api/medicines")
def get_medicines() -> dict:
    items = db.list_medicines()
    return {"items": items, "count": len(items)}


@app.get("/api/effects")
def get_effects(medicine: str | None = Query(default=None)) -> dict:
    items = db.get_effects_last_30_days(medicine=medicine)
    return {"window_days": 30, "medicine": medicine, "items": items}


@app.get("/api/medicines/{medicine_name}/effects")
def get_medicine_effects(medicine_name: str) -> dict:
    items = db.get_effects_last_30_days(medicine=medicine_name)
    return {"window_days": 30, "medicine": medicine_name, "items": items}


@app.get("/api/alerts")
def get_alerts() -> dict:
    items = db.get_spike_alerts()
    return {
        "rule": ">= 3 non-duplicate reports in last 24h and > 2x daily average of previous 14 days",
        "count": len(items),
        "items": items,
        "disclaimer": "Flags patterns for human expert review. Never indicates a medicine is unsafe. Not medical advice.",
    }


@app.get("/api/stats/channels")
def get_channel_stats() -> dict:
    return {"items": db.get_channel_counts()}


@app.get("/api/stats/daily")
def get_daily_stats(
    month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    medicine: str | None = Query(default=None),
) -> dict:
    return {"month": month, "medicine": medicine, "items": db.get_daily_counts(month=month, medicine=medicine)}


@app.get("/api/stats/monthly")
def get_monthly_stats(medicine: str | None = Query(default=None)) -> dict:
    return {"medicine": medicine, "items": db.get_monthly_counts(medicine=medicine)}


@app.get("/api/stats/summary")
def get_summary_stats() -> dict:
    return db.get_summary()


@app.get("/api/dictionary")
def get_dictionary() -> dict:
    return list_dictionary_summary()
