from typing import Any

from pydantic import BaseModel, Field


class FieldError(BaseModel):
    loc: list[str | int]
    msg: str


class Problem(BaseModel):
    """An RFC 9457 problem: the body of every error response (`application/problem+json`)."""

    type: str = Field(examples=["https://github.com/iandresfv/docchat/errors/not-found"])
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None
    requestId: str | None = None
    errors: list[FieldError] | None = None


def problems(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """`responses=` for a route: documents its error statuses as problem+json in OpenAPI."""
    return {
        status: {"model": Problem, "content": {"application/problem+json": {}}}
        for status in statuses
    }
