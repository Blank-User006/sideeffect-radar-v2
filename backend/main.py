"""FastAPI backend for SideEffect Radar v2.

Supports:
- Local SQLite (default) or Supabase Postgres (via DATABASE_URL).
- Hybrid extraction: rule-based dictionary + compressed MuRIL ONNX model (USE_MURIL=1 default).
- Running from repo root (`py -3.12 -m uvicorn backend.main:app --port 8000`) OR from
  inside backend/ (`python -m uvicorn main:app --host 0.0.0.0 --port $PORT` on Render).

Privacy rules:
- Consent (18+) is required on report submission.
- No names, emails, phones, locations, IP addresses, or device IDs are stored or logged.
- Rate limiting uses in-memory HMAC digests with an ephemeral startup salt.
"""

from __future__ import annotations

import hashlib
import hmac
import asyncio
import logging
import os
import secrets
import time
from collections import deque
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

try:
    from . import db
    from .extractor import extract_report, list_dictionary_summary
    from .load_synthetic import load_synthetic_data
    from .muril_extractor import get_muril, init_muril
    from . import medicine_list
    from . import photos
except ImportError:
    import db  # type: ignore[no-redef]
    from extractor import extract_report, list_dictionary_summary  # type: ignore[no-redef]
    from load_synthetic import load_synthetic_data  # type: ignore[no-redef]
    from muril_extractor import get_muril, init_muril  # type: ignore[no-redef]
    import medicine_list  # type: ignore[no-redef]
    import photos  # type: ignore[no-redef]

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("sideeffect_radar.api")

# Ephemeral in-memory rate-limit state (never written to disk, DB, or logs)
_RATE_LIMIT_SALT = secrets.token_bytes(32)
_RATE_LIMIT_WINDOW_SEC = 60.0
_rate_buckets: dict[str, deque[float]] = {}


def _get_rate_limit_max() -> int:
    raw = os.environ.get("RATE_LIMIT", "15").strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return 15


def _get_allowed_origins() -> list[str]:
    raw = os.environ.get("ALLOWED_ORIGINS", "").strip()
    if not raw:
        return [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]


def _get_client_ip(request: Request) -> str:
    """Read real client IP behind proxy (X-Forwarded-For), never stored or logged."""
    xff = request.headers.get("x-forwarded-for", "").strip()
    if xff:
        first_ip = xff.split(",")[0].strip()
        if first_ip:
            return first_ip
    return request.client.host if request.client else "unknown"


def _is_valid_form_key(request: Request) -> bool:
    expected = os.environ.get("FORM_KEY", "").strip()
    if not expected:
        return False
    supplied = request.headers.get("x-form-key", "").strip()
    if not supplied:
        return False
    return hmac.compare_digest(supplied, expected)


def _check_bucket_allowed(raw_key: str, cutoff: float, max_requests: int) -> bool:
    bucket_key = hmac.new(_RATE_LIMIT_SALT, raw_key.encode("utf-8"), hashlib.sha256).hexdigest()
    dq = _rate_buckets.get(bucket_key)
    if dq is None:
        dq = deque()
        _rate_buckets[bucket_key] = dq
    while dq and dq[0] < cutoff:
        dq.popleft()
    return len(dq) < max_requests


def _record_bucket(raw_key: str, now: float) -> None:
    bucket_key = hmac.new(_RATE_LIMIT_SALT, raw_key.encode("utf-8"), hashlib.sha256).hexdigest()
    dq = _rate_buckets.get(bucket_key)
    if dq is None:
        dq = deque()
        _rate_buckets[bucket_key] = dq
    dq.append(now)


def _check_rate_limit(request: Request) -> None:
    """Enforce per-IP AND per-device sliding-window limits purely in memory.

    Requests with a valid X-Form-Key (matching FORM_KEY env var) bypass rate limiting
    so the Google Form integration is never throttled.
    """
    if _is_valid_form_key(request):
        return

    now = time.monotonic()
    cutoff = now - _RATE_LIMIT_WINDOW_SEC
    max_requests = _get_rate_limit_max()

    if len(_rate_buckets) > 2000:
        stale_keys = [k for k, dq in _rate_buckets.items() if not dq or dq[-1] < cutoff]
        for k in stale_keys:
            _rate_buckets.pop(k, None)

    keys = [f"ip:{_get_client_ip(request)}"]
    device_id = request.headers.get("x-device-id", "").strip()
    if device_id:
        keys.append(f"dev:{device_id}")

    for raw_key in keys:
        if not _check_bucket_allowed(raw_key, cutoff, max_requests):
            raise HTTPException(
                status_code=429,
                detail="Too many reports submitted from this device or network. Please wait a minute and try again.",
            )

    for raw_key in keys:
        _record_bucket(raw_key, now)


# ---------------------------------------------------------------------------
# Reviewer passcode: the public can only submit reports. Reading reports, stats
# and alerts needs the REVIEWER_KEY (sent by the dashboard as X-Reviewer-Key).
# ---------------------------------------------------------------------------
_failed_logins: dict[str, deque[float]] = {}
_MAX_FAILED_LOGINS_PER_MIN = 10


def _reviewer_mode() -> str:
    """'on' when REVIEWER_KEY is set; 'open' on a laptop without it; 'misconfigured' if deployed without it."""
    if os.environ.get("REVIEWER_KEY", "").strip():
        return "on"
    return "misconfigured" if db.is_postgres() else "open"


def _too_many_failed_logins(request: Request) -> bool:
    key = hmac.new(_RATE_LIMIT_SALT, f"login:{_get_client_ip(request)}".encode(), hashlib.sha256).hexdigest()
    dq = _failed_logins.setdefault(key, deque())
    cutoff = time.monotonic() - 60.0
    while dq and dq[0] < cutoff:
        dq.popleft()
    return len(dq) >= _MAX_FAILED_LOGINS_PER_MIN


def _record_failed_login(request: Request) -> None:
    key = hmac.new(_RATE_LIMIT_SALT, f"login:{_get_client_ip(request)}".encode(), hashlib.sha256).hexdigest()
    _failed_logins.setdefault(key, deque()).append(time.monotonic())
    if len(_failed_logins) > 2000:
        _failed_logins.clear()


def require_reviewer(request: Request) -> None:
    mode = _reviewer_mode()
    if mode == "open":
        return
    if mode == "misconfigured":
        raise HTTPException(status_code=503, detail="Reviewer access is not configured on the server (REVIEWER_KEY).")
    if _too_many_failed_logins(request):
        raise HTTPException(status_code=429, detail="Too many wrong passcodes. Please wait a minute.")
    supplied = request.headers.get("x-reviewer-key", "").strip()
    if not supplied or not hmac.compare_digest(supplied, os.environ["REVIEWER_KEY"].strip()):
        if supplied:
            _record_failed_login(request)
        raise HTTPException(status_code=401, detail="Reviewer passcode required.")


REVIEWER_ONLY = [Depends(require_reviewer)]


def extract_hybrid(text: str, medicine_raw: str = "") -> dict[str, Any]:
    """Combine rule-based dictionary extractor with MuRIL ONNX predictions.

    Rules:
    1. Run dictionary extractor exactly as before (medicine detection stays dictionary-only).
    2. Run MuRIL on report text if available.
    3. Drop any MuRIL effect that the dictionary marked as negated.
    4. If MuRIL says "No reaction" and dictionary found no effects -> no_reaction = True.
    5. If MuRIL says "No reaction" and dictionary found effects -> ignore MuRIL's "No reaction".
    6. Deduplicate final effects and attach found_by ("dictionary" | "muril" | "both")
       plus confidence (2 decimals) when MuRIL found it.
    """
    dict_res = extract_report(text, medicine_raw)
    muril = get_muril()
    muril_res = muril.predict(text) if muril.available else None

    if muril_res is None:
        dict_effects = [
            {
                "term": e["term"],
                "matched_text": e["matched_text"],
                "found_by": "dictionary",
            }
            for e in dict_res["effects"]
        ]
        result = dict(dict_res)
        result["effects"] = dict_effects
        result["extractor"] = "dictionary"
        return result

    negated_terms = {n["term"] for n in dict_res["negated_effects"]}

    muril_by_term: dict[str, float] = {}
    for me in muril_res["effects"]:
        term = me["term"]
        if term in negated_terms:
            continue
        muril_by_term[term] = float(me["confidence"])

    combined: list[dict[str, Any]] = []
    seen_terms: set[str] = set()

    for de in dict_res["effects"]:
        term = de["term"]
        if term in seen_terms:
            continue
        seen_terms.add(term)
        if term in muril_by_term:
            combined.append(
                {
                    "term": term,
                    "matched_text": de["matched_text"],
                    "found_by": "both",
                    "confidence": muril_by_term[term],
                }
            )
        else:
            combined.append(
                {
                    "term": term,
                    "matched_text": de["matched_text"],
                    "found_by": "dictionary",
                }
            )

    for term, conf in muril_by_term.items():
        if term in seen_terms:
            continue
        seen_terms.add(term)
        combined.append(
            {
                "term": term,
                "matched_text": "",
                "found_by": "muril",
                "confidence": conf,
            }
        )

    no_reaction = bool(dict_res["no_reaction"])
    if muril_res["no_reaction"] and not combined:
        no_reaction = True
    if combined:
        no_reaction = False

    result = dict(dict_res)
    result["effects"] = combined
    result["no_reaction"] = no_reaction
    result["recognised"] = bool(combined or no_reaction)
    result["extractor"] = "dictionary+muril"
    return result


@asynccontextmanager
async def lifespan(_app: FastAPI):
    medicine_list.load()
    db.init_db()
    if db.count_reports() == 0:
        logger.info("Empty database detected on startup; loading synthetic demo data.")
        load_synthetic_data(reset=False)
    init_muril()
    logger.info("Photo storage: %s", photos.mode())
    cleanup_task = asyncio.create_task(_photo_cleanup_loop())
    yield
    cleanup_task.cancel()


async def _photo_cleanup_loop() -> None:
    """Delete photos past their delete date: shortly after startup, then every 6 hours."""
    await asyncio.sleep(10)
    while True:
        try:
            await asyncio.to_thread(photos.cleanup_expired)
        except Exception as exc:
            logger.warning("Photo cleanup failed: %s", exc)
        await asyncio.sleep(6 * 3600)


app = FastAPI(
    title="SideEffect Radar v2 API",
    version="2.1.0",
    description=(
        "Anonymous Hinglish medicine side-effect reporting and pattern-flagging API. "
        "Hybrid dictionary + compressed MuRIL ONNX extractor. "
        "Flags patterns for human expert review. Not medical advice."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_allowed_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-Device-Id", "X-Form-Key", "X-Admin-Key", "X-Reviewer-Key"],
)


class ReportCreate(BaseModel):
    consent: bool = Field(..., description="Must be true (18+ anonymous research consent).")
    medicine: str = Field(default="Don't know", max_length=120)
    text: str = Field(..., min_length=1, max_length=2000)
    channel: Literal["web", "qr", "google_form", "synthetic"] = "web"
    # Optional photos (base64 JPG/PNG/WEBP, up to 2) with their own consent tick
    photos: list[str] = Field(default_factory=list, max_length=2)
    photo_consent: bool = False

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


class LegacyReportCreate(BaseModel):
    """Compatibility schema for existing Google Apps Script POST /report."""

    consent: bool = Field(...)
    medicine: str = Field(default="Don't know", max_length=120)
    text: str = Field(..., min_length=1, max_length=2000)
    source: Literal["web", "qr", "google_form", "synthetic"] = "google_form"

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


def _handle_create_report(
    consent: bool,
    medicine: str,
    text: str,
    channel: str,
    request: Request,
    photos_b64: list[str] | None = None,
    photo_consent: bool = False,
) -> dict[str, Any]:
    _check_rate_limit(request)
    # Check photos before saving anything, so a bad photo never half-saves a report
    processed: list[tuple[bytes, int, int]] = []
    if photos_b64:
        if photos.mode() == "off":
            raise HTTPException(status_code=503, detail="Photo upload is not available right now. Please send the report without photos.")
        try:
            processed = photos.validate_upload(photos_b64, photo_consent)
        except photos.PhotoError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    extracted = extract_hybrid(text, medicine)
    saved = db.save_report(
        extracted=extracted,
        text_raw=text,
        channel=channel,
        consent=consent,
        is_synthetic=(channel == "synthetic"),
    )
    photo_error = None
    saved["photo_count"] = 0
    if processed:
        try:
            saved["photo_count"] = photos.save_for_report(int(saved["id"]), processed)
        except Exception as exc:
            logger.warning("Saving photos for report %s failed: %s", saved["id"], exc)
            photo_error = "Your report was saved, but the photos could not be stored."
    return {
        "report": saved,
        "photo_error": photo_error,
        "extractor": saved.get("extractor") or extracted["extractor"],
        "disclaimer": "Anonymous report saved. Flags patterns for human expert review. Not medical advice.",
    }


@app.get("/api/health")
def health() -> dict[str, Any]:
    muril = get_muril()
    return {
        "status": "ok",
        "service": "sideeffect-radar-v2",
        "database": db.backend_name(),
        "muril": muril.status,
        "medicine_list": medicine_list.status(),
        "reviewer_lock": _reviewer_mode(),
        "photos": photos.mode(),
        "photo_retention_days": db.photo_retention_days(),
        "model_load_time_seconds": muril.load_time_seconds,
    }


@app.post("/api/reviewer/check", dependencies=REVIEWER_ONLY)
def reviewer_check() -> dict[str, Any]:
    """Used by the reviewer login: succeeds only with the right passcode."""
    return {"ok": True, "reviewer_lock": _reviewer_mode()}


@app.post("/api/reports", status_code=201)
def create_report(payload: ReportCreate, request: Request) -> dict[str, Any]:
    return _handle_create_report(
        consent=payload.consent,
        medicine=payload.medicine,
        text=payload.text,
        channel=payload.channel,
        request=request,
        photos_b64=payload.photos,
        photo_consent=payload.photo_consent,
    )


@app.post("/report", status_code=201)
def create_report_legacy(payload: LegacyReportCreate, request: Request) -> dict[str, Any]:
    """Compatibility endpoint for Google Form Apps Script (maps source -> channel)."""
    return _handle_create_report(
        consent=payload.consent,
        medicine=payload.medicine,
        text=payload.text,
        channel=payload.source,
        request=request,
    )


@app.post("/api/admin/reseed")
def admin_reseed(request: Request) -> dict[str, Any]:
    expected = os.environ.get("ADMIN_KEY", "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="ADMIN_KEY is not configured.")
    supplied = request.headers.get("x-admin-key", "").strip()
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=403, detail="Invalid admin key.")
    stats = load_synthetic_data(reset=True)  # also deletes stored photos
    return {"status": "reseeded", "stats": stats}


@app.get("/api/reports", dependencies=REVIEWER_ONLY)
def get_reports(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    date: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    medicine: str | None = Query(default=None),
    channel: Literal["web", "qr", "google_form", "synthetic"] | None = Query(default=None),
    include_duplicates: bool = Query(default=True),
) -> dict[str, Any]:
    items = db.list_reports(
        limit=limit,
        offset=offset,
        date=date,
        medicine=medicine,
        channel=channel,
        include_duplicates=include_duplicates,
    )
    return {"items": items, "count": len(items)}


@app.get("/api/review-queue", dependencies=REVIEWER_ONLY)
def get_review_queue(
    kind: Literal["effect", "medicine"] = Query(default="effect"),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    """Reports the system could not fully read: no side effect found, or medicine not in the list."""
    return db.list_review_queue(kind=kind, limit=limit)


@app.get("/api/reports/{report_id}/photos", dependencies=REVIEWER_ONLY)
def get_report_photos(report_id: int) -> dict[str, Any]:
    """List a report's photos (reviewers only). The images come from /api/photos/{id}."""
    return {"items": db.list_photos(report_id)}


@app.get("/api/photos/{photo_id}", dependencies=REVIEWER_ONLY)
def get_photo_file(photo_id: int) -> Response:
    """One photo, fetched through the backend so storage is never public (reviewers only)."""
    try:
        data = photos.read_photo(photo_id)
    except Exception as exc:
        logger.warning("Reading photo %s failed: %s", photo_id, exc)
        raise HTTPException(status_code=502, detail="Photo could not be loaded.") from exc
    if data is None:
        raise HTTPException(status_code=404, detail="Photo not found.")
    return Response(content=data, media_type="image/jpeg",
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@app.get("/api/medicines", dependencies=REVIEWER_ONLY)
def get_medicines() -> dict[str, Any]:
    items = db.list_medicines()
    return {"items": items, "count": len(items)}


@app.get("/api/effects", dependencies=REVIEWER_ONLY)
def get_effects(medicine: str | None = Query(default=None)) -> dict[str, Any]:
    items = db.get_effects_last_30_days(medicine=medicine)
    return {"window_days": 30, "medicine": medicine, "items": items}


@app.get("/api/medicines/{medicine_name}/effects", dependencies=REVIEWER_ONLY)
def get_medicine_effects(medicine_name: str) -> dict[str, Any]:
    items = db.get_effects_last_30_days(medicine=medicine_name)
    return {"window_days": 30, "medicine": medicine_name, "items": items}


@app.get("/api/alerts", dependencies=REVIEWER_ONLY)
def get_alerts() -> dict[str, Any]:
    items = db.get_spike_alerts()
    return {
        "rule": ">= 3 non-duplicate reports in last 24h and > 2x daily average of previous 14 days",
        "count": len(items),
        "items": items,
        "disclaimer": "Flags patterns for human expert review. Never indicates a medicine is unsafe. Not medical advice.",
    }


@app.get("/api/stats/channels", dependencies=REVIEWER_ONLY)
def get_channel_stats() -> dict[str, Any]:
    return {"items": db.get_channel_counts()}


@app.get("/api/stats/daily", dependencies=REVIEWER_ONLY)
def get_daily_stats(
    month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    medicine: str | None = Query(default=None),
) -> dict[str, Any]:
    return {"month": month, "medicine": medicine, "items": db.get_daily_counts(month=month, medicine=medicine)}


@app.get("/api/stats/monthly", dependencies=REVIEWER_ONLY)
def get_monthly_stats(medicine: str | None = Query(default=None)) -> dict[str, Any]:
    return {"medicine": medicine, "items": db.get_monthly_counts(medicine=medicine)}


@app.get("/api/stats/summary", dependencies=REVIEWER_ONLY)
def get_summary_stats() -> dict[str, Any]:
    return db.get_summary()


@app.get("/api/dictionary")
def get_dictionary() -> dict[str, Any]:
    return list_dictionary_summary()
