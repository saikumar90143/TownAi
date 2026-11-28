from pydantic import BaseModel


class ResponseMeta(BaseModel):
    request_id: str | None = None


class ApiResponse[T](BaseModel):
    """Standard single-resource API response envelope."""

    data: T
    meta: ResponseMeta
