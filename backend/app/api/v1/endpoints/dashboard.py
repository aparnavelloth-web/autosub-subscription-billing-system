from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.api.deps import get_current_active_user
from app.core.config import settings
from app.database.session import get_db
from app.models.user import User
from app.schemas.dashboard import (
    DashboardSummaryResponse,
    RevenueByPlanResponse,
    SubscriptionMetricsResponse,
)
from app.services.dashboard_service import DashboardService

router = APIRouter()


@router.get(
    "/summary",
    response_model=DashboardSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Admin Dashboard Summary",
    description=(
        "Returns core admin KPIs (total non-deleted customers, active subscriptions, "
        "GST-exclusive MRR/ARR in the selected currency, churn rate, trial conversion rate) "
        "and recent audit log activity."
    ),
)
def get_dashboard_summary(
    currency: Optional[str] = Query(
        default=settings.DEFAULT_CURRENCY,
        min_length=3,
        max_length=3,
        description="3-letter ISO currency code for monetary metrics (defaults to INR).",
    ),
    activity_limit: int = Query(
        default=10,
        ge=1,
        le=50,
        description="Maximum number of recent audit activity items to return.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> DashboardSummaryResponse:
    try:
        return DashboardService.get_dashboard_summary(
            db=db,
            currency=currency,
            activity_limit=activity_limit,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/revenue-by-plan",
    response_model=RevenueByPlanResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Recurring Revenue by Plan",
    description=(
        "Returns GST-exclusive billable MRR and ARR grouped by subscription plan "
        "for the selected currency."
    ),
)
def get_revenue_by_plan(
    currency: Optional[str] = Query(
        default=settings.DEFAULT_CURRENCY,
        min_length=3,
        max_length=3,
        description="3-letter ISO currency code for monetary metrics (defaults to INR).",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> RevenueByPlanResponse:
    try:
        return DashboardService.get_revenue_by_plan(db=db, currency=currency)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/subscription-metrics",
    response_model=SubscriptionMetricsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Subscription Lifecycle Metrics",
    description=(
        "Returns subscription counts across active, trial, past_due, and cancelled statuses, "
        "along with churn rate and AuditLog-derived trial conversion rate."
    ),
)
def get_subscription_metrics(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> SubscriptionMetricsResponse:
    return DashboardService.get_subscription_metrics(db=db)
