"""Optional report photos (for visible side effects such as itching or rash).

Privacy rules built in:
- Photos are optional and need their own consent tick.
- Every photo is re-encoded as a new JPEG: this removes EXIF data such as GPS location,
  camera details and the original file name.
- Photos are never public. Reviewers see them through the backend, after the passcode.
- Photos are deleted automatically after PHOTO_RETENTION_DAYS (default 90).

Where photos are stored:
- Deployed: a PRIVATE Supabase Storage bucket (env SUPABASE_URL, SUPABASE_SERVICE_KEY,
  PHOTO_BUCKET, default "report-photos").
- Laptop (SQLite, no Supabase settings): the folder backend/uploads/ (ignored by git).
- Deployed on Postgres without Supabase settings: photo upload is turned off, so photos are
  never written to Render's temporary disk and silently lost.
"""

from __future__ import annotations

import base64
import binascii
import io
import json
import logging
import os
import re
import secrets
import urllib.error
import urllib.request
from pathlib import Path

try:
    from . import db
except ImportError:
    import db  # type: ignore[no-redef]

logger = logging.getLogger("sideeffect_radar.photos")

MAX_PHOTOS = 2
MAX_INPUT_BYTES = 8 * 1024 * 1024  # per photo, after base64 decoding
MAX_SIDE = 1600  # pixels, longest side after resizing
JPEG_QUALITY = 82
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
LOCAL_DIR = Path(__file__).resolve().parent / "uploads"
KEY_RE = re.compile(r"^\d+/[0-9a-f]{32}\.jpg$")


class PhotoError(ValueError):
    """A photo the user sent cannot be accepted (message is safe to show)."""


# ---------------------------------------------------------------------------
# Image checks and cleaning
# ---------------------------------------------------------------------------
def process_photo(b64: str) -> tuple[bytes, int, int]:
    """Decode, check and re-encode one photo. Returns (jpeg_bytes, width, height)."""
    try:
        from PIL import Image, ImageOps
    except ImportError as exc:  # pragma: no cover
        raise PhotoError("Photo upload is not available on this server.") from exc

    if "," in b64[:100] and b64.lstrip().startswith("data:"):
        b64 = b64.split(",", 1)[1]
    if len(b64) > (MAX_INPUT_BYTES * 4) // 3 + 16:
        raise PhotoError("Each photo must be smaller than 8 MB.")
    try:
        raw = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise PhotoError("A photo could not be read. Please choose it again.") from exc
    if not raw or len(raw) > MAX_INPUT_BYTES:
        raise PhotoError("Each photo must be smaller than 8 MB.")

    Image.MAX_IMAGE_PIXELS = 40_000_000  # refuse "decompression bomb" images
    try:
        with Image.open(io.BytesIO(raw)) as img:
            if img.format not in ALLOWED_FORMATS:
                raise PhotoError("Please upload a JPG, PNG or WEBP photo.")
            img.load()
            img = ImageOps.exif_transpose(img)  # keep the photo the right way up
            if img.mode in ("RGBA", "LA", "P"):
                img = img.convert("RGBA")
                bg = Image.new("RGB", img.size, (255, 255, 255))
                bg.paste(img, mask=img.split()[-1])
                img = bg
            else:
                img = img.convert("RGB")
            img.thumbnail((MAX_SIDE, MAX_SIDE))
            out = io.BytesIO()
            # A fresh save without exif= writes no EXIF/GPS metadata
            img.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)
            return out.getvalue(), img.width, img.height
    except PhotoError:
        raise
    except Exception as exc:
        raise PhotoError("A photo could not be read. Please upload a JPG, PNG or WEBP photo.") from exc


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------
class LocalStore:
    name = "local"

    def put(self, key: str, data: bytes) -> None:
        path = LOCAL_DIR / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get(self, key: str) -> bytes:
        return (LOCAL_DIR / key).read_bytes()

    def delete(self, keys: list[str]) -> None:
        for key in keys:
            try:
                (LOCAL_DIR / key).unlink()
            except FileNotFoundError:
                pass


class SupabaseStore:
    name = "supabase"

    def __init__(self, url: str, service_key: str, bucket: str) -> None:
        self.base = url.rstrip("/") + "/storage/v1"
        self.key = service_key
        self.bucket = bucket

    def _request(self, method: str, path: str, data: bytes | None = None, content_type: str | None = None) -> bytes:
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("apikey", self.key)
        # Legacy service_role keys are JWTs ("eyJ..."); new secret keys ("sb_secret_...")
        # go only in the apikey header and the Supabase gateway handles the rest.
        if self.key.startswith("eyJ"):
            req.add_header("Authorization", f"Bearer {self.key}")
        if content_type:
            req.add_header("Content-Type", content_type)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read()[:200].decode("utf-8", "replace")
            raise RuntimeError(f"Supabase Storage {method} failed ({exc.code}): {detail}") from exc

    def put(self, key: str, data: bytes) -> None:
        req_path = f"/object/{self.bucket}/{key}"
        self._request("POST", req_path, data=data, content_type="image/jpeg")

    def get(self, key: str) -> bytes:
        return self._request("GET", f"/object/authenticated/{self.bucket}/{key}")

    def delete(self, keys: list[str]) -> None:
        if keys:
            body = json.dumps({"prefixes": keys}).encode()
            self._request("DELETE", f"/object/{self.bucket}", data=body, content_type="application/json")


def get_store() -> LocalStore | SupabaseStore | None:
    url = os.environ.get("SUPABASE_URL", "").strip()
    key = os.environ.get("SUPABASE_SERVICE_KEY", "").strip()
    if url and key:
        return SupabaseStore(url, key, os.environ.get("PHOTO_BUCKET", "report-photos").strip() or "report-photos")
    if not db.is_postgres():
        return LocalStore()
    return None  # deployed without Supabase Storage settings: photos off


def mode() -> str:
    store = get_store()
    return store.name if store else "off"


# ---------------------------------------------------------------------------
# Saving, reading and deleting
# ---------------------------------------------------------------------------
def validate_upload(photos_b64: list[str], photo_consent: bool) -> list[tuple[bytes, int, int]]:
    """Check everything before the report is saved, so a bad photo never half-saves a report."""
    if not photos_b64:
        return []
    if len(photos_b64) > MAX_PHOTOS:
        raise PhotoError(f"You can add up to {MAX_PHOTOS} photos.")
    if not photo_consent:
        raise PhotoError("Please tick the photo consent box, or remove the photos.")
    return [process_photo(p) for p in photos_b64]


def save_for_report(report_id: int, processed: list[tuple[bytes, int, int]]) -> int:
    """Store cleaned photos and their database rows. Returns how many were saved."""
    if not processed:
        return 0
    store = get_store()
    if store is None:
        raise RuntimeError("Photo storage is not configured on the server.")
    saved_keys: list[str] = []
    try:
        for data, w, h in processed:
            key = f"{report_id}/{secrets.token_hex(16)}.jpg"
            store.put(key, data)
            saved_keys.append(key)
            db.add_photo(report_id=report_id, storage_key=key, size_bytes=len(data), width=w, height=h)
    except Exception:
        try:
            store.delete(saved_keys)
        except Exception:
            pass
        raise
    return len(saved_keys)


def read_photo(photo_id: int) -> bytes | None:
    row = db.get_photo(photo_id)
    if not row or not KEY_RE.match(row["storage_key"]):
        return None
    store = get_store()
    if store is None:
        raise RuntimeError("Photo storage is not configured on the server.")
    return store.get(row["storage_key"])


def delete_stored(keys: list[str]) -> None:
    store = get_store()
    if store and keys:
        store.delete([k for k in keys if KEY_RE.match(k)])


def cleanup_expired() -> int:
    """Delete photos past their delete date. Safe to call often."""
    rows = db.expired_photos()
    if not rows:
        return 0
    delete_stored([r["storage_key"] for r in rows])
    db.delete_photo_rows([r["id"] for r in rows])
    logger.info("Deleted %d expired report photo(s).", len(rows))
    return len(rows)
