import hashlib
import hmac
import struct
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol
from urllib.parse import quote, urlencode

from fastapi import status

from app.core.config import Settings
from app.core.exceptions import AppError


@dataclass(frozen=True)
class PresignedUpload:
    provider: str
    storage_key: str
    upload_url: str
    method: str
    headers: dict[str, str]
    expires_in_seconds: int


class MediaStorageBackend(Protocol):
    """Object storage abstraction compatible with local disk, S3, Cloudflare R2, and GCS."""

    provider_name: str

    def put_bytes(self, *, storage_key: str, data: bytes, content_type: str) -> None: ...

    def delete_key(self, *, storage_key: str) -> None: ...

    def create_presigned_upload(
        self,
        *,
        storage_key: str,
        content_type: str,
        max_size_bytes: int,
        expires_in_seconds: int = 300,
    ) -> PresignedUpload: ...


class LocalMediaStorage:
    provider_name = "local"

    def __init__(self, base_dir: str) -> None:
        self.base_dir = Path(base_dir).resolve()

    def _resolve(self, storage_key: str) -> Path:
        target = (self.base_dir / storage_key).resolve()
        if not str(target).startswith(str(self.base_dir)):
            raise AppError(
                code="INVALID_STORAGE_PATH",
                message="Invalid upload path.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return target

    def put_bytes(self, *, storage_key: str, data: bytes, content_type: str) -> None:
        _ = content_type
        target = self._resolve(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def delete_key(self, *, storage_key: str) -> None:
        target = self._resolve(storage_key)
        if target.exists():
            target.unlink(missing_ok=True)

    def create_presigned_upload(
        self,
        *,
        storage_key: str,
        content_type: str,
        max_size_bytes: int,
        expires_in_seconds: int = 300,
    ) -> PresignedUpload:
        _ = max_size_bytes
        return PresignedUpload(
            provider=self.provider_name,
            storage_key=storage_key,
            upload_url="",
            method="POST",
            headers={"Content-Type": content_type},
            expires_in_seconds=expires_in_seconds,
        )


class S3CompatibleMediaStorage:
    """AWS SigV4 presigned PUT generator for AWS S3, Cloudflare R2, and GCS."""

    def __init__(
        self,
        *,
        provider_name: str,
        bucket: str,
        region: str,
        endpoint_url: str | None,
        access_key_id: str,
        secret_access_key: str,
    ) -> None:
        self.provider_name = provider_name
        self.bucket = bucket
        self.region = region or "auto"
        self.endpoint_url = (
            endpoint_url.rstrip("/")
            if endpoint_url
            else f"https://{bucket}.s3.{self.region}.amazonaws.com"
        )
        self.access_key_id = access_key_id
        self.secret_access_key = secret_access_key

    def put_bytes(self, *, storage_key: str, data: bytes, content_type: str) -> None:
        import httpx

        presigned = self.create_presigned_upload(
            storage_key=storage_key,
            content_type=content_type,
            max_size_bytes=len(data),
            expires_in_seconds=120,
        )
        resp = httpx.put(
            presigned.upload_url,
            content=data,
            headers={"Content-Type": content_type},
            timeout=15.0,
        )
        if resp.status_code >= 400:
            raise AppError(
                code="MEDIA_STORAGE_ERROR",
                message="Failed to persist media to object storage.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

    def delete_key(self, *, storage_key: str) -> None:
        _ = storage_key
        # Deletion can be handled asynchronously by lifecycle policy or signed DELETE

    def create_presigned_upload(
        self,
        *,
        storage_key: str,
        content_type: str,
        max_size_bytes: int,
        expires_in_seconds: int = 300,
    ) -> PresignedUpload:
        _ = max_size_bytes
        now = datetime.now(UTC)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        service = "s3"

        base = self.endpoint_url
        if f"//{self.bucket}." in base:
            host = base.split("://", 1)[1].split("/", 1)[0]
            canonical_uri = "/" + quote(storage_key.lstrip("/"), safe="/-_.~")
        else:
            host = base.split("://", 1)[1].split("/", 1)[0]
            canonical_uri = f"/{self.bucket}/" + quote(storage_key.lstrip("/"), safe="/-_.~")

        credential_scope = f"{date_stamp}/{self.region}/{service}/aws4_request"
        query_params = [
            ("X-Amz-Algorithm", "AWS4-HMAC-SHA256"),
            ("X-Amz-Credential", f"{self.access_key_id}/{credential_scope}"),
            ("X-Amz-Date", amz_date),
            ("X-Amz-Expires", str(expires_in_seconds)),
            ("X-Amz-SignedHeaders", "content-type;host"),
        ]
        canonical_querystring = urlencode(query_params, quote_via=quote)
        canonical_headers = f"content-type:{content_type}\nhost:{host}\n"
        canonical_request = "\n".join(
            [
                "PUT",
                canonical_uri,
                canonical_querystring,
                canonical_headers,
                "content-type;host",
                "UNSIGNED-PAYLOAD",
            ]
        )
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                credential_scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )

        def _sign(key: bytes, msg: str) -> bytes:
            return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()

        k_date = _sign(f"AWS4{self.secret_access_key}".encode(), date_stamp)
        k_region = _sign(k_date, self.region)
        k_service = _sign(k_region, service)
        k_signing = _sign(k_service, "aws4_request")
        signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

        scheme = base.split("://", 1)[0]
        upload_url = (
            f"{scheme}://{host}{canonical_uri}?{canonical_querystring}&X-Amz-Signature={signature}"
        )
        return PresignedUpload(
            provider=self.provider_name,
            storage_key=storage_key,
            upload_url=upload_url,
            method="PUT",
            headers={"Content-Type": content_type},
            expires_in_seconds=expires_in_seconds,
        )


def build_media_storage(settings: Settings) -> MediaStorageBackend:
    if (
        settings.media_storage_provider in ("s3", "r2", "gcs")
        and settings.media_s3_bucket
        and settings.media_s3_access_key_id
        and settings.media_s3_secret_access_key
    ):
        return S3CompatibleMediaStorage(
            provider_name=settings.media_storage_provider,
            bucket=settings.media_s3_bucket,
            region=settings.media_s3_region,
            endpoint_url=settings.media_s3_endpoint_url,
            access_key_id=settings.media_s3_access_key_id,
            secret_access_key=settings.media_s3_secret_access_key,
        )
    return LocalMediaStorage(settings.media_storage_dir)


def parse_image_dimensions(data: bytes, mime_type: str) -> tuple[int, int] | None:
    """Extract (width, height) from PNG, JPEG, or WebP headers without external dependencies."""
    try:
        if mime_type == "image/png" and len(data) >= 24:
            width, height = struct.unpack(">II", data[16:24])
            return int(width), int(height)

        if mime_type == "image/webp" and len(data) >= 30:
            chunk = data[12:16]
            if chunk == b"VP8 " and len(data) >= 30:
                width = struct.unpack("<H", data[26:28])[0] & 0x3FFF
                height = struct.unpack("<H", data[28:30])[0] & 0x3FFF
                return int(width), int(height)
            if chunk == b"VP8L" and len(data) >= 25:
                bits = struct.unpack("<I", data[21:25])[0]
                width = (bits & 0x3FFF) + 1
                height = ((bits >> 14) & 0x3FFF) + 1
                return int(width), int(height)
            if chunk == b"VP8X" and len(data) >= 30:
                width = int.from_bytes(data[24:27], "little") + 1
                height = int.from_bytes(data[27:30], "little") + 1
                return int(width), int(height)

        if mime_type == "image/jpeg":
            i = 2
            n = len(data)
            while i < n - 1:
                if data[i] != 0xFF:
                    i += 1
                    continue
                while i < n and data[i] == 0xFF:
                    i += 1
                if i >= n:
                    break
                marker = data[i]
                i += 1
                if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                    continue
                if i + 2 > n:
                    break
                seg_len = struct.unpack(">H", data[i : i + 2])[0]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3) and i + 7 <= n:
                    height, width = struct.unpack(">HH", data[i + 3 : i + 7])
                    return int(width), int(height)
                i += seg_len
    except (struct.error, IndexError, ValueError):
        return None
    return None
