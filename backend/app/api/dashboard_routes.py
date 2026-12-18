from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.session import SessionLocal, get_db
from app.schemas.dashboard import (
    DashboardCategoryDistributionResponse,
    DashboardOverviewResponse,
    DashboardSalesTrendResponse,
    DashboardTopProductsResponse,
)
from app.services.dashboard_service import (
    get_category_distribution,
    get_dashboard_overview,
    get_sales_trend,
    get_top_products,
)

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


def _require_db():
    if SessionLocal is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database PostgreSQL belum dikonfigurasi.",
        )
    yield from get_db()


def _validate_date_range(start_date: date | None, end_date: date | None) -> None:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date tidak boleh lebih besar dari end_date.",
        )


@router.get("/overview", response_model=DashboardOverviewResponse)
def dashboard_overview(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    category: str | None = Query(default=None),
    db: Session = Depends(_require_db),
) -> dict:
    _validate_date_range(start_date, end_date)
    return get_dashboard_overview(db=db, start_date=start_date, end_date=end_date, category=category)


@router.get("/sales-trend", response_model=DashboardSalesTrendResponse)
def dashboard_sales_trend(
    granularity: Literal["daily", "monthly"] = Query(default="daily"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    category: str | None = Query(default=None),
    db: Session = Depends(_require_db),
) -> dict:
    _validate_date_range(start_date, end_date)
    return get_sales_trend(
        db=db,
        granularity=granularity,
        start_date=start_date,
        end_date=end_date,
        category=category,
    )


@router.get("/top-products", response_model=DashboardTopProductsResponse)
def dashboard_top_products(
    limit: int = Query(default=10, ge=1, le=50),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    category: str | None = Query(default=None),
    db: Session = Depends(_require_db),
) -> dict:
    _validate_date_range(start_date, end_date)
    return get_top_products(
        db=db,
        limit=limit,
        start_date=start_date,
        end_date=end_date,
        category=category,
    )


@router.get("/category-distribution", response_model=DashboardCategoryDistributionResponse)
def dashboard_category_distribution(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    category: str | None = Query(default=None),
    db: Session = Depends(_require_db),
) -> dict:
    _validate_date_range(start_date, end_date)
    return get_category_distribution(
        db=db,
        start_date=start_date,
        end_date=end_date,
        category=category,
    )
