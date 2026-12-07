from fastapi import APIRouter, HTTPException, Request

from backend.app.application.adjustment_history import read_history
from backend.app.domain.adjustments import AdjustmentRound, Problem, SaveAdjustment, changes

router = APIRouter(prefix="/api/v1/adjustments", tags=["adjustments"])


@router.post("/preview")
def preview(body: AdjustmentRound):
    try:
        return changes(body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("", status_code=201)
def save(body: SaveAdjustment, request: Request):
    try:
        return request.app.state.adjustments.save(body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("")
def history(request: Request, scene_name: str, problem_type: Problem, workspace_id: str, candidate_id: str):
    return read_history(request.app.state.adjustments, request.app.state.experiment_catalog,
                        scene_name, problem_type, workspace_id, candidate_id)
