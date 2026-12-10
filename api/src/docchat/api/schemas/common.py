from typing import Any

from pydantic import BaseModel, Field

from docchat.core.errors import ErrorCode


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
    code: ErrorCode | None = Field(
        None,
        description="The exact reason, for a client to word the problem in its own language. "
        "Only on problems written for the user.",
    )
    params: dict[str, int | str] | None = Field(
        None,
        description="The numbers and names in `detail`, by name: `limit`, `pages`, `used`, "
        "`retryAfter` (seconds), `status`.",
        examples=[{"pages": 250, "limit": 200}],
    )


def problems(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """`responses=` for a route: documents its error statuses as problem+json in OpenAPI."""
    return {
        status: {"model": Problem, "content": {"application/problem+json": {}}}
        for status in statuses
    }
