"""
Comprehensive Integration & Calculation Tests for Milestone 3 Task 1:
Admin Dashboard & Subscription Metrics API.
Executes strictly against subscription_billing_test_db.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from app.models import (
    AuditLog,
    BillingInterval,
    Customer,
    Plan,
    Subscription,
    SubscriptionStatus,
)
from app.schemas.subscription import SubscriptionCancelRequest, SubscriptionCreate, SubscriptionPauseRequest
from app.services.subscription_service import SubscriptionService


def _auth_headers(api_client, email: str = "admin.dash@example.com", password: str = "DashPass123!"):
    """Helper to register and sign in a test user, returning Bearer headers."""
    api_client.post(
        "/api/v1/auth/signup",
        json={"email": email, "full_name": "Dashboard Admin", "password": password},
    )
    res = api_client.post(
        "/api/v1/auth/signin",
        json={"email": email, "password": password},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _create_plan(
    db,
    code: str,
    name: str,
    price: Decimal,
    currency: str = "INR",
    interval: BillingInterval = BillingInterval.MONTHLY,
    trial_days: int = 0,
) -> Plan:
    plan = Plan(
        code=code,
        name=name,
        price=price,
        currency=currency,
        billing_interval=interval,
        trial_days=trial_days,
    )
    db.add(plan)
    db.flush()
    return plan


def _create_customer(db, code: str, email: str, currency: str = "INR", deleted: bool = False) -> Customer:
    customer = Customer(
        customer_code=code,
        full_name=f"Customer {code}",
        email=email,
        currency=currency,
    )
    if deleted:
        customer.soft_delete()
    db.add(customer)
    db.flush()
    return customer


def test_dashboard_endpoints_require_authentication(api_client, db_session):
    """All dashboard endpoints must require an active authenticated user via JWT Bearer token."""
    for path in (
        "/api/v1/dashboard/summary",
        "/api/v1/dashboard/revenue-by-plan",
        "/api/v1/dashboard/subscription-metrics",
    ):
        res_no_auth = api_client.get(path)
        assert res_no_auth.status_code == 401

        res_bad_token = api_client.get(path, headers={"Authorization": "Bearer invalid.jwt.token"})
        assert res_bad_token.status_code == 401

    headers = _auth_headers(api_client)
    for path in (
        "/api/v1/dashboard/summary",
        "/api/v1/dashboard/revenue-by-plan",
        "/api/v1/dashboard/subscription-metrics",
    ):
        res_ok = api_client.get(path, headers=headers)
        assert res_ok.status_code == 200


def test_dashboard_empty_database_behavior(api_client, db_session):
    """Verify zero-denominator guards and clean zero responses when no billing records exist."""
    headers = _auth_headers(api_client)

    res_summary = api_client.get("/api/v1/dashboard/summary", headers=headers)
    assert res_summary.status_code == 200
    summary = res_summary.json()
    assert summary["currency"] == "INR"
    assert summary["available_currencies"] == []
    assert summary["total_customers"] == 0
    assert summary["active_subscriptions"] == 0
    assert summary["billable_subscriptions"] == 0
    assert Decimal(summary["mrr"]) == Decimal("0.00")
    assert Decimal(summary["arr"]) == Decimal("0.00")
    assert Decimal(summary["churn_rate"]) == Decimal("0.00")
    assert Decimal(summary["trial_conversion_rate"]) == Decimal("0.00")
    # At least user.signup and user.signin_success audit events exist from auth setup
    assert len(summary["recent_activity"]) >= 2

    res_rev = api_client.get("/api/v1/dashboard/revenue-by-plan", headers=headers)
    assert res_rev.status_code == 200
    rev = res_rev.json()
    assert rev["currency"] == "INR"
    assert Decimal(rev["total_mrr"]) == Decimal("0.00")
    assert Decimal(rev["total_arr"]) == Decimal("0.00")
    assert rev["plans"] == []

    res_sub = api_client.get("/api/v1/dashboard/subscription-metrics", headers=headers)
    assert res_sub.status_code == 200
    sub_metrics = res_sub.json()
    assert sub_metrics["active"] == 0
    assert sub_metrics["trial"] == 0
    assert sub_metrics["past_due"] == 0
    assert sub_metrics["cancelled"] == 0
    assert sub_metrics["paused"] == 0
    assert sub_metrics["total_subscriptions"] == 0
    assert Decimal(sub_metrics["churn_rate"]) == Decimal("0.00")
    assert sub_metrics["converted_trials"] == 0
    assert sub_metrics["total_trials"] == 0
    assert Decimal(sub_metrics["trial_conversion_rate"]) == Decimal("0.00")


def test_dashboard_mrr_intervals_gst_exclusive_paused_and_multi_currency(api_client, db_session):
    """
    Validates:
    - Monthly (unit_price * qty), Quarterly (/ 3), Yearly (/ 12) MRR normalized to monthly.
    - 18% GST-inclusive plan prices converted to GST-exclusive MRR (gross_monthly / 1.18).
    - Paused, trial, past_due, and cancelled subscriptions excluded from billable MRR.
    - Multi-currency isolation (INR vs USD never mixed).
    - Non-deleted customer counting (soft-deleted customer excluded).
    - Revenue grouped by plan in the selected currency.
    """
    headers = _auth_headers(api_client)

    # Customers: 3 active/non-deleted + 1 soft-deleted
    c1 = _create_customer(db_session, "C-INR1", "c1@example.com", "INR")
    c2 = _create_customer(db_session, "C-INR2", "c2@example.com", "INR")
    c3 = _create_customer(db_session, "C-USD1", "c3@example.com", "USD")
    _create_customer(db_session, "C-DEL", "cdel@example.com", "INR", deleted=True)

    # Plans
    p_monthly_inr = _create_plan(db_session, "M-INR", "Starter Monthly", Decimal("149.00"), "INR", BillingInterval.MONTHLY)
    p_quarterly_inr = _create_plan(db_session, "Q-INR", "Growth Quarterly", Decimal("354.00"), "INR", BillingInterval.QUARTERLY)
    p_yearly_inr = _create_plan(db_session, "Y-INR", "Pro Yearly", Decimal("1416.00"), "INR", BillingInterval.YEARLY)
    p_monthly_usd = _create_plan(db_session, "M-USD", "Global USD Monthly", Decimal("118.00"), "USD", BillingInterval.MONTHLY)
    db_session.commit()

    # 1. Billable INR Monthly: 149.00 * 1 / 1.18 = 126.27
    SubscriptionService.create_subscription(
        db_session,
        SubscriptionCreate(customer_id=c1.id, plan_id=p_monthly_inr.id, quantity=1, status=SubscriptionStatus.ACTIVE),
    )
    # 2. Billable INR Quarterly: (354.00 * 2) / 3 / 1.18 = 236.00 / 1.18 = 200.00
    SubscriptionService.create_subscription(
        db_session,
        SubscriptionCreate(customer_id=c2.id, plan_id=p_quarterly_inr.id, quantity=2, status=SubscriptionStatus.ACTIVE),
    )
    # 3. Billable INR Yearly: 1416.00 * 1 / 12 / 1.18 = 118.00 / 1.18 = 100.00
    SubscriptionService.create_subscription(
        db_session,
        SubscriptionCreate(customer_id=c1.id, plan_id=p_yearly_inr.id, quantity=1, status=SubscriptionStatus.ACTIVE),
    )

    # 4. Paused INR subscription -> MUST be counted in active_subscriptions (status=active), EXCLUDED from MRR
    sub_paused = SubscriptionService.create_subscription(
        db_session,
        SubscriptionCreate(customer_id=c2.id, plan_id=p_monthly_inr.id, quantity=1, status=SubscriptionStatus.ACTIVE),
    )
    SubscriptionService.pause_subscription(
        db_session, sub_paused.id, SubscriptionPauseRequest(reason="Seasonal pause")
    )

    # 5. Trial, Past Due, Cancelled INR subscriptions -> MUST be EXCLUDED from MRR
    SubscriptionService.create_subscription(
        db_session,
        SubscriptionCreate(customer_id=c1.id, plan_id=p_monthly_inr.id, quantity=1, status=SubscriptionStatus.TRIAL),
    )
    sub_past_due = SubscriptionService.create_subscription(
        db_session,
        SubscriptionCreate(customer_id=c2.id, plan_id=p_monthly_inr.id, quantity=1, status=SubscriptionStatus.ACTIVE),
    )
    SubscriptionService.transition_status(db_session, sub_past_due.id, SubscriptionStatus.PAST_DUE)

    sub_cancelled = SubscriptionService.create_subscription(
        db_session,
        SubscriptionCreate(customer_id=c1.id, plan_id=p_monthly_inr.id, quantity=1, status=SubscriptionStatus.ACTIVE),
    )
    SubscriptionService.cancel_subscription(
        db_session, sub_cancelled.id, SubscriptionCancelRequest(immediate=True, reason="No longer needed")
    )

    # 6. Billable USD Monthly: 118.00 * 1 / 1.18 = 100.00 USD (must NOT mix into INR!)
    SubscriptionService.create_subscription(
        db_session,
        SubscriptionCreate(customer_id=c3.id, plan_id=p_monthly_usd.id, quantity=1, status=SubscriptionStatus.ACTIVE),
    )

    # Expected INR MRR = 126.27 + 200.00 + 100.00 = 426.27
    # Expected INR ARR = 426.27 * 12 = 5115.24
    # Active subscriptions total = 3 billable INR + 1 paused INR + 1 billable USD = 5
    res_inr = api_client.get("/api/v1/dashboard/summary", headers=headers)
    assert res_inr.status_code == 200
    inr_summary = res_inr.json()
    assert inr_summary["currency"] == "INR"
    assert inr_summary["available_currencies"] == ["INR", "USD"]
    assert inr_summary["total_customers"] == 3  # deleted customer excluded
    assert inr_summary["active_subscriptions"] == 5
    assert inr_summary["billable_subscriptions"] == 3
    assert Decimal(inr_summary["mrr"]) == Decimal("426.27")
    assert Decimal(inr_summary["arr"]) == Decimal("5115.24")

    # Query USD explicitly: must return ONLY USD MRR (100.00)
    res_usd = api_client.get("/api/v1/dashboard/summary?currency=usd", headers=headers)
    assert res_usd.status_code == 200
    usd_summary = res_usd.json()
    assert usd_summary["currency"] == "USD"
    assert usd_summary["billable_subscriptions"] == 1
    assert Decimal(usd_summary["mrr"]) == Decimal("100.00")
    assert Decimal(usd_summary["arr"]) == Decimal("1200.00")

    # Revenue by plan in INR
    res_rev_inr = api_client.get("/api/v1/dashboard/revenue-by-plan?currency=INR", headers=headers)
    assert res_rev_inr.status_code == 200
    rev_inr = res_rev_inr.json()
    assert rev_inr["currency"] == "INR"
    assert Decimal(rev_inr["total_mrr"]) == Decimal("426.27")
    assert Decimal(rev_inr["total_arr"]) == Decimal("5115.24")
    assert len(rev_inr["plans"]) == 3
    # Sorted descending by MRR: Q-INR (200.00), M-INR (126.27), Y-INR (100.00)
    assert [p["plan_code"] for p in rev_inr["plans"]] == ["Q-INR", "M-INR", "Y-INR"]
    assert Decimal(rev_inr["plans"][0]["mrr"]) == Decimal("200.00")
    assert Decimal(rev_inr["plans"][1]["mrr"]) == Decimal("126.27")
    assert Decimal(rev_inr["plans"][2]["mrr"]) == Decimal("100.00")
    assert all(p["currency"] == "INR" for p in rev_inr["plans"])

    # Revenue by plan in USD
    res_rev_usd = api_client.get("/api/v1/dashboard/revenue-by-plan?currency=USD", headers=headers)
    assert res_rev_usd.status_code == 200
    rev_usd = res_rev_usd.json()
    assert len(rev_usd["plans"]) == 1
    assert rev_usd["plans"][0]["plan_code"] == "M-USD"
    assert Decimal(rev_usd["plans"][0]["mrr"]) == Decimal("100.00")
    assert Decimal(rev_usd["plans"][0]["percentage_of_mrr"]) == Decimal("100.00")

    # Invalid currency returns 422
    res_invalid_curr = api_client.get("/api/v1/dashboard/summary?currency=12$", headers=headers)
    assert res_invalid_curr.status_code == 422


def test_dashboard_trial_conversion_audit_log_dedup_and_churn_rate(api_client, db_session):
    """
    Validates:
    - Subscription metrics counts across all 4 statuses (active, trial, past_due, cancelled) + paused.
    - Churn rate = (cancelled / total) * 100.
    - Trial conversion uses AuditLog (old status='trial' -> new status='active').
    - Subscriptions created directly as ACTIVE do NOT inflate converted trials.
    - Trials that converted to ACTIVE and later became CANCELLED remain counted as converted trials.
    - Duplicate trial->active AuditLog records for the same subscription are deduplicated.
    """
    headers = _auth_headers(api_client)
    cust = _create_customer(db_session, "C-TRIAL", "trial.cust@example.com", "INR")
    plan = _create_plan(db_session, "P-TRIAL", "Trial Plan", Decimal("499.00"), "INR", BillingInterval.MONTHLY)
    db_session.commit()

    # Sub 1: Created directly as ACTIVE (never in trial -> must NOT count toward trials or conversions)
    SubscriptionService.create_subscription(
        db_session,
        SubscriptionCreate(customer_id=cust.id, plan_id=plan.id, status=SubscriptionStatus.ACTIVE),
    )

    # Sub 2: Trial -> Active (stays active) -> converted trial #1
    sub_t1 = SubscriptionService.create_subscription(
        db_session,
        SubscriptionCreate(customer_id=cust.id, plan_id=plan.id, status=SubscriptionStatus.TRIAL),
    )
    SubscriptionService.transition_status(db_session, sub_t1.id, SubscriptionStatus.ACTIVE)

    # Inject duplicate AuditLog conversion entry for sub_t1 -> must NOT double-count!
    db_session.add(
        AuditLog(
            entity_type="subscription",
            entity_id=sub_t1.id,
            action="subscription.status_changed",
            actor="duplicate_test",
            customer_id=cust.id,
            old_values={"status": "trial"},
            new_values={"status": "active"},
            description="Duplicate trial conversion log for deduplication test",
        )
    )
    db_session.commit()

    # Sub 3: Trial -> Active -> Cancelled (historical conversion, now cancelled!) -> converted trial #2
    sub_t2 = SubscriptionService.create_subscription(
        db_session,
        SubscriptionCreate(customer_id=cust.id, plan_id=plan.id, status=SubscriptionStatus.TRIAL),
    )
    SubscriptionService.transition_status(db_session, sub_t2.id, SubscriptionStatus.ACTIVE)
    SubscriptionService.cancel_subscription(
        db_session, sub_t2.id, SubscriptionCancelRequest(immediate=True, reason="Churned after trial")
    )

    # Sub 4: Trial -> Cancelled directly (never converted)
    sub_t3 = SubscriptionService.create_subscription(
        db_session,
        SubscriptionCreate(customer_id=cust.id, plan_id=plan.id, status=SubscriptionStatus.TRIAL),
    )
    SubscriptionService.cancel_subscription(
        db_session, sub_t3.id, SubscriptionCancelRequest(immediate=True, reason="Cancelled in trial")
    )

    # Sub 5: Still in Trial
    SubscriptionService.create_subscription(
        db_session,
        SubscriptionCreate(customer_id=cust.id, plan_id=plan.id, status=SubscriptionStatus.TRIAL),
    )

    # Sub 6: Active -> Past Due
    sub_pd = SubscriptionService.create_subscription(
        db_session,
        SubscriptionCreate(customer_id=cust.id, plan_id=plan.id, status=SubscriptionStatus.ACTIVE),
    )
    SubscriptionService.transition_status(db_session, sub_pd.id, SubscriptionStatus.PAST_DUE)

    # Totals:
    # Active: 2 (Sub 1 + Sub 2)
    # Trial: 1 (Sub 5)
    # Past Due: 1 (Sub 6)
    # Cancelled: 2 (Sub 3 + Sub 4)
    # Total subscriptions: 6
    # Churn rate: (2 / 6) * 100 = 33.33%
    # Total trials: 4 (Sub 2, Sub 3, Sub 4, Sub 5)
    # Converted trials: 2 (Sub 2, Sub 3 — deduplicated & includes later-cancelled Sub 3)
    # Trial conversion rate: (2 / 4) * 100 = 50.00%
    res = api_client.get("/api/v1/dashboard/subscription-metrics", headers=headers)
    assert res.status_code == 200
    metrics = res.json()
    assert metrics["active"] == 2
    assert metrics["trial"] == 1
    assert metrics["past_due"] == 1
    assert metrics["cancelled"] == 2
    assert metrics["paused"] == 0
    assert metrics["total_subscriptions"] == 6
    assert Decimal(metrics["churn_rate"]) == Decimal("33.33")
    assert metrics["converted_trials"] == 2
    assert metrics["total_trials"] == 4
    assert Decimal(metrics["trial_conversion_rate"]) == Decimal("50.00")

    # Verify /summary matches and respects activity_limit
    res_summary = api_client.get("/api/v1/dashboard/summary?activity_limit=5", headers=headers)
    assert res_summary.status_code == 200
    summary = res_summary.json()
    assert Decimal(summary["churn_rate"]) == Decimal("33.33")
    assert Decimal(summary["trial_conversion_rate"]) == Decimal("50.00")
    assert len(summary["recent_activity"]) == 5
    # Descending ID/created_at order check
    activity_ids = [a["id"] for a in summary["recent_activity"]]
    assert activity_ids == sorted(activity_ids, reverse=True)
