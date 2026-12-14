import json
import os
import re
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
MEDIA_BUCKET = "campusprep-media"
MEDIA_LIMIT = 5 * 1024 * 1024
MEDIA_TYPES = ["image/png", "image/jpeg", "image/webp"]


class StorageRequestError(RuntimeError):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        super().__init__(f"Supabase Storage request failed ({status_code}): {detail[:500]}")


def _configured() -> bool:
    return bool(SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY)


def _validate_filename(filename: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|webp)", filename):
        raise ValueError("Invalid media filename")


def _request(method: str, path: str, payload: bytes | None = None, content_type: str | None = None):
    headers = {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
    }
    if content_type:
        headers["Content-Type"] = content_type
    request = Request(f"{SUPABASE_URL}/storage/v1/{path}", data=payload, headers=headers, method=method)
    try:
        with urlopen(request, timeout=15) as response:
            return response.read()
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise StorageRequestError(exc.code, detail) from exc
    except URLError as exc:
        raise StorageRequestError(503, f"Supabase Storage could not be reached: {exc.reason}") from exc


def initialize_media_storage() -> None:
    environment = os.getenv("ENVIRONMENT", "development").lower()
    if bool(SUPABASE_URL) != bool(SUPABASE_SERVICE_ROLE_KEY):
        raise RuntimeError("Set both SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY.")
    if environment in {"production", "prod"} and not _configured():
        raise RuntimeError("Configure Supabase Storage before starting the public deployment.")
    if not _configured():
        return
    if not SUPABASE_URL.startswith("https://"):
        raise RuntimeError("SUPABASE_URL must use HTTPS.")
    payload = json.dumps({
        "id": MEDIA_BUCKET,
        "name": MEDIA_BUCKET,
        "public": False,
        "file_size_limit": MEDIA_LIMIT,
        "allowed_mime_types": MEDIA_TYPES,
    }).encode("utf-8")
    try:
        _request("POST", "bucket", payload, "application/json")
    except StorageRequestError as exc:
        if exc.status_code != 409:
            raise


def store_media(local_directory: Path, filename: str, content: bytes, content_type: str) -> Path | None:
    _validate_filename(filename)
    if _configured():
        _request("POST", f"object/{MEDIA_BUCKET}/{filename}", content, content_type)
        return None
    local_directory.mkdir(parents=True, exist_ok=True)
    target = local_directory / filename
    temporary = local_directory / f".{filename}.tmp"
    temporary.write_bytes(content)
    temporary.replace(target)
    return target


def read_media(local_directory: Path, filename: str) -> bytes | None:
    _validate_filename(filename)
    if _configured():
        try:
            return _request("GET", f"object/{MEDIA_BUCKET}/{filename}")
        except StorageRequestError as exc:
            if exc.status_code == 404:
                return None
            raise
    target = local_directory / filename
    return target.read_bytes() if target.is_file() else None


def delete_media(local_directory: Path, filename: str) -> None:
    _validate_filename(filename)
    if _configured():
        payload = json.dumps({"prefixes": [filename]}).encode("utf-8")
        _request("DELETE", f"object/{MEDIA_BUCKET}", payload, "application/json")
        return
    (local_directory / filename).unlink(missing_ok=True)
