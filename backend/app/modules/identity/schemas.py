import re
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

E164_RE = re.compile(r"^\+[1-9]\d{7,14}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_phone(v: str) -> str:
    cleaned = re.sub(r"[\s\-()]+", "", v.strip())
    if re.fullmatch(r"[6-9]\d{9}", cleaned):
        cleaned = f"+91{cleaned}"
    elif re.fullmatch(r"0[6-9]\d{9}", cleaned):
        cleaned = f"+91{cleaned[1:]}"
    elif re.fullmatch(r"91[6-9]\d{9}", cleaned):
        cleaned = f"+{cleaned}"
    if not E164_RE.match(cleaned):
        raise ValueError(
            "Enter a valid 10-digit mobile number or E.164 format (e.g., +919876543210)."
        )
    return cleaned


class RegisterRequest(BaseModel):
    phone_e164: str
    email: str | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=120)
    preferred_locale: str = Field(default="en", pattern="^(en|te)$")

    @field_validator("phone_e164")
    @classmethod
    def check_phone(cls, v: str) -> str:
        return _validate_phone(v)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        cleaned = v.strip().lower()
        if not EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email format.")
        return cleaned


class OtpRequest(BaseModel):
    phone_e164: str

    @field_validator("phone_e164")
    @classmethod
    def check_phone(cls, v: str) -> str:
        return _validate_phone(v)


class OtpVerifyRequest(BaseModel):
    phone_e164: str
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")

    @field_validator("phone_e164")
    @classmethod
    def check_phone(cls, v: str) -> str:
        return _validate_phone(v)


class PasswordLoginRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class RoleSummary(BaseModel):
    role: str
    town_id: UUID | None = None


class BusinessMembershipSummary(BaseModel):
    business_id: UUID
    role: str


class UserProfileResponse(BaseModel):
    id: UUID
    phone_e164: str | None = None
    email: str | None = None
    full_name: str | None = None
    preferred_locale: str
    phone_verified_at: datetime | None = None
    roles: list[RoleSummary] = Field(default_factory=list)
    business_memberships: list[BusinessMembershipSummary] = Field(default_factory=list)


class OtpDispatchResponse(BaseModel):
    message: str
    expires_in_seconds: int
    dev_otp_code: str | None = None


class MessageResponse(BaseModel):
    message: str
