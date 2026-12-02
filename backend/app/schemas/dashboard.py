from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field
from app.models.enums import BillingInterval


class RecentActivityItem(BaseModel):
    """Represents a single recent lifecycle audit log event."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    entity_type: str
    entity_id: int
    action: str
    actor: str
    customer_id: Optional[int] = None
    description: Optional[str] = None
    created_at: datetime


class DashboardSummaryResponse(BaseModel):
    """Top-level administrative dashboard summary metrics."""
    currency: str = Field(..., min_length=3, max_length=3, description="Selected ISO currency for monetary metrics")
    available_currencies: List[str] = Field(
        default_factory=list,
        description="Distinct currencies currently present across subscriptions",
    )
    total_customers: int = Field(..., ge=0, description="Total count of non-deleted customers")
    active_subscriptions: int = Field(..., ge=0, description="Total count of subscriptions with status='active'")
    billable_subscriptions: int = Field(
        ...,
        ge=0,
        description="Count of non-paused active subscriptions included in MRR for the selected currency",
    )
    mrr: Decimal = Field(..., ge=Decimal("0.00"), description="Monthly Recurring Revenue (GST-exclusive) in selected currency")
    arr: Decimal = Field(..., ge=Decimal("0.00"), description="Annual Recurring Revenue (MRR * 12, GST-exclusive) in selected currency")
    churn_rate: Decimal = Field(..., ge=Decimal("0.00"), description="Percentage of cancelled subscriptions over total subscriptions")
    trial_conversion_rate: Decimal = Field(
        ...,
        ge=Decimal("0.00"),
        description="Percentage of trial subscriptions that transitioned from trial to active",
    )
    recent_activity: List[RecentActivityItem] = Field(
        default_factory=list,
        description="Latest audit log events across the billing system",
    )


class PlanRevenueItem(BaseModel):
    """MRR and active subscriber breakdown for a single plan in the selected currency."""
    plan_id: int
    plan_name: str
    plan_code: str
    billing_interval: BillingInterval
    currency: str = Field(..., min_length=3, max_length=3)
    active_subscriptions: int = Field(..., ge=0, description="Billable non-paused active subscriptions on this plan")
    mrr: Decimal = Field(..., ge=Decimal("0.00"), description="Plan MRR (GST-exclusive) in selected currency")
    arr: Decimal = Field(..., ge=Decimal("0.00"), description="Plan ARR (MRR * 12, GST-exclusive) in selected currency")
    percentage_of_mrr: Decimal = Field(..., ge=Decimal("0.00"), description="Share of total MRR for this currency (%)")


class RevenueByPlanResponse(BaseModel):
    """Recurring revenue breakdown grouped by plan for a single currency."""
    currency: str = Field(..., min_length=3, max_length=3)
    total_mrr: Decimal = Field(..., ge=Decimal("0.00"))
    total_arr: Decimal = Field(..., ge=Decimal("0.00"))
    plans: List[PlanRevenueItem] = Field(default_factory=list)


class SubscriptionMetricsResponse(BaseModel):
    """Lifecycle status breakdown, churn rate, and trial conversion metrics."""
    active: int = Field(..., ge=0)
    trial: int = Field(..., ge=0)
    past_due: int = Field(..., ge=0)
    cancelled: int = Field(..., ge=0)
    paused: int = Field(..., ge=0, description="Subset of active subscriptions currently paused")
    total_subscriptions: int = Field(..., ge=0)
    churn_rate: Decimal = Field(..., ge=Decimal("0.00"))
    converted_trials: int = Field(..., ge=0)
    total_trials: int = Field(..., ge=0)
    trial_conversion_rate: Decimal = Field(..., ge=Decimal("0.00"))
