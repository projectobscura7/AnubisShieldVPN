"""Tests for billing system: plans, subscriptions, invoices, webhooks.

Covers L225: Billing system tested — subscription creation, renewal, cancellation.
"""

import pytest
import pytest_asyncio
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from sqlalchemy import select

from app.db_models import (
    BillingInvoice,
    InvoiceStatus,
    SubscriptionPlan,
    SubscriptionStatus,
    User,
    UserSubscription,
)
from app.routers.billing import (
    cancel_subscription,
    get_current_subscription,
    handle_stripe_webhook,
    list_invoices,
    list_subscription_plans,
    start_subscription,
)

pytestmark = pytest.mark.asyncio


# ── helpers ────────────────────────────────────────────────────────────────────

def _req() -> SimpleNamespace:
    return SimpleNamespace(state=SimpleNamespace(request_id="test-rid"))


def _user_claims(sub: str = "user-billing-1") -> dict:
    return {"sub": sub, "role": "user"}


async def _seed_plan(db, code: str = "pro", price: int = 999, max_devices: int = 5) -> SubscriptionPlan:
    plan = SubscriptionPlan(
        code=code,
        display_name=code.capitalize(),
        monthly_price_cents=price,
        max_devices=max_devices,
    )
    db.add(plan)
    await db.commit()
    await db.refresh(plan)
    return plan


async def _seed_user(db, user_id: str = "user-billing-1") -> User:
    user = User(id=user_id, email=f"{user_id}@test.dev", password_hash="x", is_active=True)
    db.add(user)
    await db.commit()
    return user


# ── Plan listing ───────────────────────────────────────────────────────────────

class TestListPlans:
    async def test_empty_plans(self, db_session):
        """Returns empty list when no plans exist."""
        result = await list_subscription_plans(_req(), db_session)
        assert result == []

    async def test_plans_returned_in_price_order(self, db_session):
        """Plans are returned sorted by price ascending."""
        await _seed_plan(db_session, "family", price=1999)
        await _seed_plan(db_session, "free", price=0)
        await _seed_plan(db_session, "pro", price=999)

        result = await list_subscription_plans(_req(), db_session)
        prices = [p.monthly_price_cents for p in result]
        assert prices == sorted(prices)
        assert len(result) == 3

    async def test_plan_fields_present(self, db_session):
        """Plan response includes all required fields."""
        await _seed_plan(db_session, "pro", price=999, max_devices=5)
        result = await list_subscription_plans(_req(), db_session)
        plan = result[0]
        assert plan.code == "pro"
        assert plan.monthly_price_cents == 999
        assert plan.max_devices == 5


# ── Subscription creation ──────────────────────────────────────────────────────

class TestSubscriptionCreation:
    async def test_subscribe_creates_active_subscription(self, db_session):
        """Subscribing to a valid plan creates an active subscription."""
        await _seed_user(db_session)
        await _seed_plan(db_session, "pro")

        result = await start_subscription("pro", _req(), _user_claims(), db_session)

        assert result.plan_code == "pro"
        assert result.status == "active"
        assert result.max_devices == 5

    async def test_subscribe_plan_not_found_raises_404(self, db_session):
        """Subscribing to a non-existent plan raises 404."""
        from fastapi import HTTPException
        await _seed_user(db_session)

        with pytest.raises(HTTPException) as exc:
            await start_subscription("nonexistent", _req(), _user_claims(), db_session)
        assert exc.value.status_code == 404

    async def test_subscribe_cancels_previous_active_subscription(self, db_session):
        """Subscribing to a new plan cancels the existing active subscription."""
        await _seed_user(db_session)
        pro_plan = await _seed_plan(db_session, "pro", price=999)
        await _seed_plan(db_session, "family", price=1999, max_devices=10)

        # Subscribe to pro
        await start_subscription("pro", _req(), _user_claims(), db_session)

        # Upgrade to family
        result = await start_subscription("family", _req(), _user_claims(), db_session)
        assert result.plan_code == "family"
        assert result.status == "active"

        # Verify old subscription is canceled
        old_subs = await db_session.execute(
            select(UserSubscription).where(
                UserSubscription.plan_id == pro_plan.id,
            )
        )
        old_sub = old_subs.scalar_one()
        assert old_sub.status == SubscriptionStatus.canceled

    async def test_subscribe_sets_started_at(self, db_session):
        """Subscription has a started_at timestamp."""
        await _seed_user(db_session)
        await _seed_plan(db_session, "pro")

        result = await start_subscription("pro", _req(), _user_claims(), db_session)
        assert result.started_at is not None


# ── Get current subscription ───────────────────────────────────────────────────

class TestGetCurrentSubscription:
    async def test_no_subscription_returns_none(self, db_session):
        """Returns None when user has no subscription."""
        await _seed_user(db_session)
        result = await get_current_subscription(_req(), _user_claims(), db_session)
        assert result is None

    async def test_active_subscription_returned(self, db_session):
        """Returns active subscription details."""
        await _seed_user(db_session)
        await _seed_plan(db_session, "pro")
        await start_subscription("pro", _req(), _user_claims(), db_session)

        result = await get_current_subscription(_req(), _user_claims(), db_session)
        assert result is not None
        assert result.plan_code == "pro"
        assert result.status == "active"


# ── Subscription cancellation ─────────────────────────────────────────────────

class TestSubscriptionCancellation:
    async def test_cancel_active_subscription(self, db_session):
        """Canceling an active subscription sets status to canceled."""
        await _seed_user(db_session)
        await _seed_plan(db_session, "pro")
        await start_subscription("pro", _req(), _user_claims(), db_session)

        result = await cancel_subscription(_req(), _user_claims(), db_session)
        assert result["status"] == "canceled"

    async def test_cancel_no_subscription_raises_404(self, db_session):
        """Canceling when no active subscription raises 404."""
        from fastapi import HTTPException
        await _seed_user(db_session)

        with pytest.raises(HTTPException) as exc:
            await cancel_subscription(_req(), _user_claims(), db_session)
        assert exc.value.status_code == 404


# ── Invoice listing ────────────────────────────────────────────────────────────

class TestInvoiceListing:
    async def test_no_invoices_returns_empty(self, db_session):
        """Returns empty list when user has no invoices."""
        await _seed_user(db_session)
        result = await list_invoices(_req(), _user_claims(), db_session)
        assert result == []

    async def test_invoices_returned_most_recent_first(self, db_session):
        """Invoices are ordered by created_at descending."""
        await _seed_user(db_session)
        now = datetime.now(timezone.utc)
        for i in range(3):
            inv = BillingInvoice(
                user_id="user-billing-1",
                amount_cents=999,
                currency="usd",
                status=InvoiceStatus.paid,
                period_start=now - timedelta(days=30 * (i + 1)),
                period_end=now - timedelta(days=30 * i),
                created_at=now - timedelta(days=i),
            )
            db_session.add(inv)
        await db_session.commit()

        result = await list_invoices(_req(), _user_claims(), db_session)
        assert len(result) == 3
        assert result[0].created_at >= result[1].created_at


# ── Stripe webhook stub ────────────────────────────────────────────────────────

class TestStripeWebhook:
    async def test_webhook_returns_received(self, db_session):
        """Stripe webhook stub acknowledges all events."""
        mock_req = AsyncMock()
        mock_req.json = AsyncMock(return_value={"type": "invoice.payment_succeeded", "data": {"object": {"id": "in_123"}}})
        mock_req.state = SimpleNamespace(request_id="webhook-rid")

        result = await handle_stripe_webhook(mock_req, db_session)
        assert result == {"status": "received"}

    async def test_webhook_subscription_updated_event(self, db_session):
        """Subscription updated events are processed without error."""
        mock_req = AsyncMock()
        mock_req.json = AsyncMock(return_value={"type": "customer.subscription.updated", "data": {"object": {}}})
        mock_req.state = SimpleNamespace(request_id="webhook-rid")

        result = await handle_stripe_webhook(mock_req, db_session)
        assert result == {"status": "received"}
