from uuid import UUID, uuid4

from fastapi import UploadFile, status

from app.core.config import Settings
from app.core.exceptions import AppError
from app.modules.listings.storage import build_media_storage, parse_image_dimensions

ALLOWED_MIME_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


def detect_image_mime(data: bytes) -> str | None:
    """Inspect magic bytes to verify genuine image content (prevents spoofed MIME uploads)."""
    if len(data) >= 3 and data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def make_safe_storage_key(*, business_id: UUID, mime_type: str, is_private: bool = False) -> str:
    ext = ALLOWED_MIME_TYPES.get(mime_type)
    if ext is None:
        raise AppError(
            code="INVALID_FILE_TYPE",
            message="Only JPEG, PNG, and WebP images are allowed.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    prefix = "private/verification" if is_private else "businesses"
    return f"{prefix}/{business_id}/{uuid4().hex}{ext}"


async def validate_and_store_business_image(
    *,
    business_id: UUID,
    file: UploadFile,
    settings: Settings,
    is_private: bool = False,
) -> tuple[str, str, int, int | None, int | None, str]:
    """Validate image MIME, magic bytes, size, and dimensions; persist via storage backend."""
    declared_mime = (file.content_type or "").lower().strip()
    if declared_mime not in ALLOWED_MIME_TYPES:
        raise AppError(
            code="INVALID_FILE_TYPE",
            message="Only JPEG, PNG, and WebP images are allowed.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    max_bytes = settings.media_max_size_bytes
    content = await file.read(max_bytes + 1)
    if len(content) == 0:
        raise AppError(
            code="EMPTY_FILE",
            message="Uploaded file is empty.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if len(content) > max_bytes:
        raise AppError(
            code="FILE_TOO_LARGE",
            message=f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )

    detected_mime = detect_image_mime(content)
    if detected_mime is None or detected_mime != declared_mime:
        raise AppError(
            code="INVALID_FILE_CONTENT",
            message="File content does not match an allowed image format.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    dims = parse_image_dimensions(content, detected_mime)
    width_px: int | None = None
    height_px: int | None = None
    if dims is not None:
        width_px, height_px = dims
        if width_px > settings.media_max_width_px or height_px > settings.media_max_height_px:
            raise AppError(
                code="IMAGE_DIMENSIONS_TOO_LARGE",
                message=(
                    f"Image dimensions ({width_px}x{height_px}) exceed maximum allowed "
                    f"({settings.media_max_width_px}x{settings.media_max_height_px})."
                ),
                status_code=status.HTTP_400_BAD_REQUEST,
            )

    relative_key = make_safe_storage_key(
        business_id=business_id, mime_type=detected_mime, is_private=is_private
    )
    storage = build_media_storage(settings)
    storage.put_bytes(storage_key=relative_key, data=content, content_type=detected_mime)
    return relative_key, detected_mime, len(content), width_px, height_px, storage.provider_name
