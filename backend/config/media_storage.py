"""
Storage for uploaded media (room photos and WhatsApp files).

Uses Vercel Blob when a store is connected to the project, because Vercel's filesystem is
read-only. Otherwise files go to MEDIA_ROOT (local development and Docker).
"""

import logging
from pathlib import Path
from urllib.parse import urlsplit

from django.conf import settings
from rest_framework import status
from rest_framework.exceptions import APIException

logger = logging.getLogger("whatsapp-bot")

BLOB_HOST_SUFFIX = ".public.blob.vercel-storage.com"


class MediaStorageError(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "File storage is unavailable. Please try again later."
    default_code = "media_storage_unavailable"


def save_media(folder: str, filename: str, content: bytes, content_type: str | None = None) -> str:
    """Store a file and return its URL: absolute for Blob, MEDIA_URL-relative for local disk."""
    if settings.USE_VERCEL_BLOB:
        from vercel.blob import sync as blob

        try:
            result = blob.put_blob(
                f"{folder}/{filename}",
                content,
                access="public",
                content_type=content_type or None,
            )
        except Exception as exc:
            logger.exception("Vercel Blob upload failed for %s/%s", folder, filename)
            raise MediaStorageError() from exc
        return result.url

    if settings.IS_VERCEL:
        raise MediaStorageError("File uploads need a Vercel Blob store connected to the API project.")

    target_dir = Path(settings.MEDIA_ROOT) / folder
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / filename).write_bytes(content)
    return f"{settings.MEDIA_URL}{folder}/{filename}"


def delete_media(folder: str, url: str) -> None:
    """Best-effort removal of a file created by save_media. Any other URL is left alone."""
    parts = urlsplit(url)
    if parts.scheme == "https" and (parts.hostname or "").endswith(BLOB_HOST_SUFFIX):
        if settings.USE_VERCEL_BLOB and parts.path.startswith(f"/{folder}/"):
            from vercel.blob import sync as blob

            try:
                blob.delete_blob(url)
            except Exception:
                logger.exception("Could not delete blob %s", url)
        return

    prefix = f"{settings.MEDIA_URL}{folder}/"
    if not url.startswith(prefix):
        return
    # Keep only the file name so a crafted URL cannot escape the folder.
    base = (Path(settings.MEDIA_ROOT) / folder).resolve()
    candidate = (base / Path(url[len(prefix):]).name).resolve()
    if candidate.parent == base and candidate.is_file():
        try:
            candidate.unlink()
        except OSError:
            logger.warning("Could not delete media file %s", candidate)


def public_media_url(url: str) -> str:
    """Absolute URL that Meta can fetch."""
    return url if url.startswith("https://") else f"{settings.PUBLIC_BASE_URL}{url}"
