
"""FastAPI application entry point for BismarAI."""

import logging
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.database.base import Base
from app.database.session import SessionLocal, check_database_connection, engine
from app.models import DatasetVersion, ForecastRun  # noqa: F401
from app.api.dashboard_routes import router as dashboard_router
from app.api.dataset_routes import router as dataset_router
from app.api.model_routes import router as model_router
from app.api.evaluation_routes import router as evaluation_router
from app.services.dataset_service import ensure_default_demo_dataset
from app.services.model_loader import ModelLoader

logger = logging.getLogger(__name__)


settings = get_settings()

# Project root: BismarAI/
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Model artifacts: BismarAI/bismar_ai_model/
MODEL_ARTIFACTS_DIR = PROJECT_ROOT / "bismar_ai_model"

REQUIRED_ARTIFACTS = (
    "xgboost_optuna_final.pkl",
    "scaler_target_final.pkl",
    "feature_columns.json",
    "model_metadata.json",
)

@asynccontextmanager
async def lifespan(application: FastAPI):
    if engine is not None:
        Base.metadata.create_all(bind=engine)
        if SessionLocal is not None:
            db = SessionLocal()
            try:
                result = ensure_default_demo_dataset(db)
                application.state.demo_dataset_init = result
                logger.info("Demo dataset init status: %s", result.get("status"))
            except Exception:
                application.state.demo_dataset_init = {"status": "error"}
                logger.exception("Demo dataset initialization failed during startup")
            finally:
                db.close()
    else:
        application.state.demo_dataset_init = {"status": "db_not_configured"}
    loader = ModelLoader(MODEL_ARTIFACTS_DIR)
    application.state.model_loader = loader
    loader.load()
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.state.model_loader = ModelLoader(MODEL_ARTIFACTS_DIR)
app.include_router(model_router)
app.include_router(dataset_router)
app.include_router(dashboard_router)
app.include_router(evaluation_router)

if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Accept", "Content-Type", "Authorization"],
    )


@app.get("/", tags=["health"])
def root() -> dict[str, str]:
    return {
        "service": "bismarai-api",
        "status": "ok",
        "health": "/api/health",
    }


@app.get("/api/health", tags=["health"])
def health() -> dict[str, object]:
    """Report API liveness and dependency availability."""

    model_available = all(
        (MODEL_ARTIFACTS_DIR / filename).is_file()
        for filename in REQUIRED_ARTIFACTS
    )

    database_status = check_database_connection()
    model_loader = getattr(app.state, "model_loader", None)
    model_status = model_loader.status() if model_loader else {"loading_status": "not_loaded", "artifacts_available": model_available, "ready": False}

    return {
        "status": "ok",
        "service": "bismarai-api",
        "dependencies": {
            "database": database_status,
            "model_artifacts": (
                "available" if model_available else "not_available"
            ),
            "model": (
                "loaded"
                if model_status["ready"]
                else "load_error"
                if model_status["loading_status"] == "error"
                else model_status["loading_status"]
            ),
        },
    }
