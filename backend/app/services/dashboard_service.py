from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Set, Tuple
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload
from app.core.config import settings
from app.models.audit_log import AuditLog
from app.models.customer import Customer
from app.models.enums import BillingInterval, SubscriptionStatus
from app.models.plan import Plan
from app.models.subscription import Subscription
from app.schemas.common import normalize_iso_currency
from app.schemas.dashboard import (
    DashboardSummaryResponse,
    PlanRevenueItem,
    RecentActivityItem,
    RevenueByPlanResponse,
    SubscriptionMetricsResponse,
)

_INTERVAL_MONTHS: Dict[BillingInterval, Decimal] = {
    BillingInterval.MONTHLY: Decimal("1"),
    BillingInterval.QUARTERLY: Decimal("3"),
    BillingInterval.YEARLY: Decimal("12"),
}


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _calculate_subscription_mrr_ex_gst(sub: Subscription, gst_divisor: Decimal) -> Decimal:
    """
    Computes a subscription's Monthly Recurring Revenue excluding 18% GST.
    Plan/subscription unit_price is GST-inclusive:
      Monthly Gross = (unit_price * quantity) / interval_months
      Monthly Ex-GST = Monthly Gross / (1 + DEFAULT_TAX_RATE)
    """
    gross_recurring = (sub.unit_price or Decimal("0.00")) * Decimal(sub.quantity or 0)
    interval_months = _INTERVAL_MONTHS.get(sub.billing_interval, Decimal("1"))
    monthly_gross = gross_recurring / interval_months
    return _quantize_money(monthly_gross / gst_divisor)


class DashboardService:
    """
    Read-only domain service computing admin dashboard KPIs, currency-isolated
    MRR/ARR, revenue grouped by plan, subscription status counts, churn rate,
    trial conversion rate (from immutable AuditLog transitions), and recent activity.
    """

    @staticmethod
    def resolve_currency(currency: Optional[str]) -> str:
        """Validates and normalizes the requested ISO currency, defaulting to DEFAULT_CURRENCY."""
        raw = currency if currency is not None else settings.DEFAULT_CURRENCY
        return normalize_iso_currency(raw)

    @staticmethod
    def _get_gst_divisor() -> Decimal:
        tax_rate = settings.DEFAULT_TAX_RATE or Decimal("0.00")
        return Decimal("1.00") + tax_rate

    @staticmethod
    def _get_billable_subscriptions_for_currency(
        db: Session,
        currency: str,
    ) -> List[Subscription]:
        """
        Returns active, non-paused subscriptions strictly matching the selected currency.
        Excludes paused, trial, past_due, and cancelled subscriptions.
        """
        return (
            db.query(Subscription)
            .options(joinedload(Subscription.plan))
            .filter(
                Subscription.status == SubscriptionStatus.ACTIVE,
                Subscription.is_paused.is_(False),
                Subscription.currency == currency,
            )
            .all()
        )

    @staticmethod
    def _compute_trial_conversion_counts(db: Session) -> Tuple[int, int]:
        """
        Determines (converted_trials, total_trials) using AuditLog records so
        historical conversions remain accurate even if a subscription later churns,
        while deduplicating multiple conversion logs per subscription ID.
        """
        # 1. Identify all subscriptions that transitioned trial -> active via AuditLog
        status_change_logs = (
            db.query(AuditLog.entity_id, AuditLog.old_values, AuditLog.new_values)
            .filter(
                AuditLog.entity_type == "subscription",
                AuditLog.action == "subscription.status_changed",
            )
            .all()
        )
        converted_sub_ids: Set[int] = set()
        for entity_id, old_vals, new_vals in status_change_logs:
            old_status = (old_vals or {}).get("status") if isinstance(old_vals, dict) else None
            new_status = (new_vals or {}).get("status") if isinstance(new_vals, dict) else None
            if old_status == SubscriptionStatus.TRIAL.value and new_status == SubscriptionStatus.ACTIVE.value:
                converted_sub_ids.add(entity_id)

        # 2. Identify total trial cohort:
        #    - subscriptions currently in trial or with trial_start populated
        #    - subscriptions created in trial per AuditLog
        #    - any subscription present in converted_sub_ids
        trial_sub_rows = (
            db.query(Subscription.id)
            .filter(
                (Subscription.status == SubscriptionStatus.TRIAL)
                | (Subscription.trial_start.isnot(None))
            )
            .all()
        )
        total_trial_ids: Set[int] = {row[0] for row in trial_sub_rows}

        created_trial_logs = (
            db.query(AuditLog.entity_id, AuditLog.new_values)
            .filter(
                AuditLog.entity_type == "subscription",
                AuditLog.action == "subscription.created",
            )
            .all()
        )
        for entity_id, new_vals in created_trial_logs:
            created_status = (new_vals or {}).get("status") if isinstance(new_vals, dict) else None
            if created_status == SubscriptionStatus.TRIAL.value:
                total_trial_ids.add(entity_id)

        total_trial_ids.update(converted_sub_ids)
        return len(converted_sub_ids), len(total_trial_ids)

    @staticmethod
    def get_subscription_metrics(db: Session) -> SubscriptionMetricsResponse:
        """
        Computes subscription status distribution, churn rate, and trial conversion rate.
        """
        status_rows = (
            db.query(Subscription.status, func.count(Subscription.id))
            .group_by(Subscription.status)
            .all()
        )
        counts: Dict[SubscriptionStatus, int] = {status_val: int(cnt) for status_val, cnt in status_rows}

        active_count = counts.get(SubscriptionStatus.ACTIVE, 0)
        trial_count = counts.get(SubscriptionStatus.TRIAL, 0)
        past_due_count = counts.get(SubscriptionStatus.PAST_DUE, 0)
        cancelled_count = counts.get(SubscriptionStatus.CANCELLED, 0)

        paused_count = int(
            db.query(func.count(Subscription.id))
            .filter(
                Subscription.status == SubscriptionStatus.ACTIVE,
                Subscription.is_paused.is_(True),
            )
            .scalar()
            or 0
        )

        total_subscriptions = active_count + trial_count + past_due_count + cancelled_count

        if total_subscriptions > 0:
            churn_rate = _quantize_money(
                (Decimal(cancelled_count) / Decimal(total_subscriptions)) * Decimal("100")
            )
        else:
            churn_rate = Decimal("0.00")

        converted_trials, total_trials = DashboardService._compute_trial_conversion_counts(db)
        if total_trials > 0:
            trial_conversion_rate = _quantize_money(
                (Decimal(converted_trials) / Decimal(total_trials)) * Decimal("100")
            )
        else:
            trial_conversion_rate = Decimal("0.00")

        return SubscriptionMetricsResponse(
            active=active_count,
            trial=trial_count,
            past_due=past_due_count,
            cancelled=cancelled_count,
            paused=paused_count,
            total_subscriptions=total_subscriptions,
            churn_rate=churn_rate,
            converted_trials=converted_trials,
            total_trials=total_trials,
            trial_conversion_rate=trial_conversion_rate,
        )

    @staticmethod
    def get_revenue_by_plan(
        db: Session,
        currency: Optional[str] = None,
    ) -> RevenueByPlanResponse:
        """
        Groups GST-exclusive billable MRR by plan strictly within the selected currency.
        """
        selected_currency = DashboardService.resolve_currency(currency)
        gst_divisor = DashboardService._get_gst_divisor()
        billable_subs = DashboardService._get_billable_subscriptions_for_currency(db, selected_currency)

        plan_buckets: Dict[int, Dict[str, object]] = {}
        total_mrr = Decimal("0.00")

        for sub in billable_subs:
            sub_mrr = _calculate_subscription_mrr_ex_gst(sub, gst_divisor)
            total_mrr += sub_mrr
            plan_obj: Optional[Plan] = sub.plan
            plan_id = sub.plan_id

            if plan_id not in plan_buckets:
                plan_buckets[plan_id] = {
                    "plan_id": plan_id,
                    "plan_name": plan_obj.name if plan_obj else f"Plan #{plan_id}",
                    "plan_code": plan_obj.code if plan_obj else f"PLAN-{plan_id}",
                    "billing_interval": plan_obj.billing_interval if plan_obj else sub.billing_interval,
                    "currency": selected_currency,
                    "active_subscriptions": 0,
                    "mrr": Decimal("0.00"),
                }

            bucket = plan_buckets[plan_id]
            bucket["active_subscriptions"] = int(bucket["active_subscriptions"]) + 1
            bucket["mrr"] = Decimal(bucket["mrr"]) + sub_mrr

        total_mrr = _quantize_money(total_mrr)
        total_arr = _quantize_money(total_mrr * Decimal("12"))

        plan_items: List[PlanRevenueItem] = []
        for bucket in plan_buckets.values():
            plan_mrr = _quantize_money(Decimal(bucket["mrr"]))
            plan_arr = _quantize_money(plan_mrr * Decimal("12"))
            pct = (
                _quantize_money((plan_mrr / total_mrr) * Decimal("100"))
                if total_mrr > Decimal("0.00")
                else Decimal("0.00")
            )
            plan_items.append(
                PlanRevenueItem(
                    plan_id=int(bucket["plan_id"]),
                    plan_name=str(bucket["plan_name"]),
                    plan_code=str(bucket["plan_code"]),
                    billing_interval=bucket["billing_interval"],  # type: ignore[arg-type]
                    currency=selected_currency,
                    active_subscriptions=int(bucket["active_subscriptions"]),
                    mrr=plan_mrr,
                    arr=plan_arr,
                    percentage_of_mrr=pct,
                )
            )

        plan_items.sort(key=lambda item: (-item.mrr, item.plan_id))

        return RevenueByPlanResponse(
            currency=selected_currency,
            total_mrr=total_mrr,
            total_arr=total_arr,
            plans=plan_items,
        )

    @staticmethod
    def get_dashboard_summary(
        db: Session,
        currency: Optional[str] = None,
        activity_limit: int = 10,
    ) -> DashboardSummaryResponse:
        """
        Builds the complete admin dashboard summary combining customer count,
        subscription KPIs, GST-exclusive MRR/ARR in the selected currency, and recent activity.
        """
        selected_currency = DashboardService.resolve_currency(currency)
        gst_divisor = DashboardService._get_gst_divisor()

        total_customers = int(
            db.query(func.count(Customer.id))
            .filter(Customer.deleted_at.is_(None))
            .scalar()
            or 0
        )

        sub_metrics = DashboardService.get_subscription_metrics(db)
        billable_subs = DashboardService._get_billable_subscriptions_for_currency(db, selected_currency)

        mrr = _quantize_money(
            sum(
                (_calculate_subscription_mrr_ex_gst(sub, gst_divisor) for sub in billable_subs),
                Decimal("0.00"),
            )
        )
        arr = _quantize_money(mrr * Decimal("12"))

        currency_rows = db.query(Subscription.currency).distinct().order_by(Subscription.currency.asc()).all()
        available_currencies = [row[0] for row in currency_rows]

        recent_logs = (
            db.query(AuditLog)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(activity_limit)
            .all()
        )

        return DashboardSummaryResponse(
            currency=selected_currency,
            available_currencies=available_currencies,
            total_customers=total_customers,
            active_subscriptions=sub_metrics.active,
            billable_subscriptions=len(billable_subs),
            mrr=mrr,
            arr=arr,
            churn_rate=sub_metrics.churn_rate,
            trial_conversion_rate=sub_metrics.trial_conversion_rate,
            recent_activity=[RecentActivityItem.model_validate(log) for log in recent_logs],
        )
