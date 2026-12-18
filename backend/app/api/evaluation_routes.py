"""Evaluation and experiment analysis endpoints (read-only)."""
from fastapi import APIRouter, Query
from app.services.evaluation_service import get_experiment_summary, get_experiments, get_model_evaluation
router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])

@router.get("/model")
def model_evaluation() -> dict:
    return get_model_evaluation()

@router.get("/experiments/summary")
def experiment_summary() -> dict:
    return get_experiment_summary()

@router.get("/experiments")
def experiments(model: str | None = Query(default=None), tuning: str | None = Query(default=None), split: str | None = Query(default=None),
                sort_by: str = Query(default="rmse"), sort_dir: str = Query(default="asc"), q: str | None = Query(default=None)) -> dict:
    return get_experiments(model=model, tuning=tuning, split=split, sort_by=sort_by, sort_dir=sort_dir, q=q)
