"""HTTP conflict details used by routing submissions, saves and power-line edits."""

from fastapi import HTTPException
from typing_extensions import NotRequired, TypedDict

from experiments.power_line_catalog import SourceChanged


class ConflictDetail(TypedDict):
    code: str
    message: str
    job_ids: NotRequired[list[str]]


class ConflictResponse(TypedDict):
    detail: ConflictDetail


def source_changed_error(exc: SourceChanged) -> HTTPException:
    return HTTPException(409, detail={"code": "power_line_source_changed", "message": str(exc)})
