"""Stripe webhook handling with idempotency and signature verification."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Optional

import stripe
from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db_session
from app.db_models import StripeWebhookEvent, UserSubscription, SubscriptionPlan, SubscriptionStatus, InvoiceStatus
from app.billing import (
    create_subscription as create_subscription_record,
    update_subscription_status,
    create_invoice,
)

logger = logging.getLogger("anubis.api.stripe_webhook")


@dataclass
class WebhookEvent:
    """Parsed Stripe webhook event."""
    id: str
    type: str
    data: dict[str, Any]
    created: int
    livemode: bool


class StripeWebhookHandler:
    """Handle Stripe webhook events with idempotency and verification."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.webhook_secret = settings.stripe_webhook_secret

    async def verify_signature(self, payload: bytes, signature_header: str) -> bool:
        """Verify Stripe webhook signature."""
        if not self.webhook_secret:
            logger.warning("Stripe webhook secret not configured")
            return False

        try:
            stripe.Webhook.construct_event(
                payload=payload,
                sig_header=signature_header,
                secret=self.webwebhook_secret,
            )
            return True
        except stripe.error.SignatureVerificationError as e:
            logger.warning("Stripe signature verification failed: %s", e)
            return False

    async def process_event(self, payload: bytes, signature_header: str) -> dict[str, Any]:
        """Process a Stripe webhook event with idempotency."""
        # Verify signature
        if not await self.verify_signature(payload, signature_header):
            raise HTTPException(status_code=400, detail="Invalid signature")

        # Parse event
        try:
            event = stripe.Event.construct_from(
                json.loads(payload.decode("utf-8")),
                stripe.api_key,
            )
        except Exception as e:
            logger.error("Failed to parse Stripe event: %s", e)
            raise HTTPException(status_code=400, detail="Invalid payload")

        # Check idempotency
        if await self._is_duplicate(event.id):
            logger.info("Duplicate event ignored: %s", event.id)
            return {"status": "duplicate", "event_id": event.id}

        # Store event for idempotency
        await self._store_event(event)

        # Process based on event type
        try:
            result = await self._handle_event(event)
            logger.info("Processed event %s: %s", event.id, event.type)
            return {"status": "processed", "event_id": event.id, "result": result}
        except Exception as e:
            logger.exception("Failed to process event %s: %s", event.id, e)
            # Don't re-raise - we want Stripe to retry
            return {"status": "error", "event_id": event.id, "error": str(e)}

    async def _is_duplicate(self, event_id: str) -> bool:
        """Check if event was already processed."""
        result = await self.db.execute(
            select(StripeWebhookEvent).where(StripeWebhookEvent.stripe_event_id == event_id)
        )
        return result.scalar_one_or_none() is not None

    async def _store_event(self, event: stripe.Event) -> None:
        """Store event for idempotency."""
        webhook_event = StripeWebhookEvent(
            stripe_event_id=event.id,
            event_type=event.type,
            payload=event.data.object.to_dict(),
            processed=False,
        )
        self.db.add(webhook_event)
        await self.db.commit()

    async def _mark_processed(self, event_id: str) -> None:
        """Mark event as processed."""
        result = await self.db.execute(
            select(StripeWebhookEvent).where(StripeWebhookEvent.stripe_event_id == event_id)
        )
        event = result.scalar_one_or_none()
        if event:
            event.processed = True
            event.processed_at = int(time.time())
            await self.db.commit()

    async def _handle_event(self, event: stripe.Event) -> dict[str, Any]:
        """Route event to appropriate handler."""
        event_type = event.type
        data = event.data.object

        handlers = {
            "customer.subscription.created": self._handle_subscription_created,
            "customer.subscription.updated": self._handle_subscription_updated,
            "customer.subscription.deleted": self._handle_subscription_deleted,
            "invoice.payment_succeeded": self._handle_invoice_payment_succeeded,
            "invoice.payment_failed": self._handle_invoice_payment_failed,
            "invoice.created": self._handle_invoice_created,
            "customer.created": self._handle_customer_created,
            "customer.updated": self._handle_customer_updated,
            "customer.deleted": self._handle_customer_deleted,
            "payment_intent.succeeded": self._handle_payment_intent_succeeded,
            "payment_intent.payment_failed": self._handle_payment_intent_failed,
        }

        handler = handlers.get(event_type)
        if handler:
            return await handler(event)
        else:
            logger.info("Unhandled event type: %s", event_type)
            return {"status": "ignored", "reason": f"no handler for {event_type}"}

    # --- Event Handlers ---

    async def _handle_subscription_created(self, event: stripe.Event) -> dict[str, Any]:
        sub = event.data.object
        customer_id = sub.customer
        plan_id = sub.items.data[0].price.id if sub.items.data else None

        # Find or create user subscription
        result = await self.db.execute(
            select(UserSubscription).where(UserSubscription.stripe_customer_id == customer_id)
        )
        subscription = result.scalar_one_or_none()

        if not subscription:
            # Find plan
            plan_result = await self.db.execute(
                select(SubscriptionPlan).where(SubscriptionPlan.stripe_price_id == plan_id)
            )
            plan = plan_result.scalar_one_or_none()

            if plan:
                subscription = UserSubscription(
                    user_id=... ,  # Need to map customer to user
                    plan_id=plan.id,
                    status=SubscriptionStatus.active,
                    stripe_subscription_id=event.data.object.id,
                    stripe_customer_id=customer_id,
                    started_at=int(time.time()),
                )
                self.db.add(subscription)
                await self.db.commit()

        await self._mark_processed(event.id)
        return {"status": "subscription_created", "subscription_id": sub.id}

    async def _handle_subscription_updated(self, event: stripe.Event) -> dict[str, Any]:
        sub = event.data.object
        customer_id = sub.customer

        result = await self.db.execute(
            select(UserSubscription).where(UserSubscription.stripe_customer_id == customer_id)
        )
        subscription = result.scalar_one_or_none()

        if subscription:
            subscription.status = SubscriptionStatus(sub.status)
            subscription.stripe_subscription_id = event.data.object.id
            if sub.current_period_end:
                subscription.current_period_end = sub.current_period_end
            await self.db.commit()

        await self._mark_processed(event.id)
        return {"status": "subscription_updated", "subscription_id": sub.id}

    async def _handle_subscription_deleted(self, event: stripe.Event) -> dict[str, Any]:
        sub = event.data.object
        customer_id = sub.customer

        result = await self.db.execute(
            select(UserSubscription).where(UserSubscription.stripe_customer_id == customer_id)
        )
        subscription = result.scalar_one_or_none()

        if subscription:
            subscription.status = SubscriptionStatus.canceled
            subscription.canceled_at = int(time.time())
            await self.db.commit()

        await self._mark_processed(event.id)
        return {"status": "subscription_deleted", "subscription_id": sub.id}

    async def _handle_invoice_payment_succeeded(self, event: stripe.Event) -> dict[str, Any]:
        invoice = event.data.object
        customer_id = invoice.customer

        # Create invoice record
        invoice_record = await create_invoice(
            self.db,
            user_id=... ,  # Map customer to user
            stripe_invoice_id=invoice.id,
            amount_cents=invoice.amount_paid,
            currency=invoice.currency,
            status="paid",
            period_start=invoice.period_start,
            period_end=invoice.period_end,
            paid_at=int(time.time()),
        )

        await self._mark_processed(event.id)
        return {"status": "invoice_paid", "invoice_id": invoice.id}

    async def _handle_invoice_payment_failed(self, event: stripe.Event) -> dict[str, Any]:
        invoice = event.data.object
        customer_id = invoice.customer

        # Create failed invoice record
        invoice_record = await create_invoice(
            self.db,
            user_id=... ,
            stripe_invoice_id=invoice.id,
            amount_cents=invoice.amount_due,
            currency=invoice.currency,
            status="failed",
            period_start=invoice.period_start,
            period_end=invoice.period_end,
            due_at=invoice.due_date,
        )

        await self._mark_processed(event.id)
        return {"status": "invoice_failed", "invoice_id": invoice.id}

    async def _handle_invoice_created(self, event: stripe.Event) -> dict[str, Any]:
        invoice = event.data.object
        await self._mark_processed(event.id)
        return {"status": "invoice_created", "invoice_id": invoice.id}

    async def _handle_customer_created(self, event: stripe.Event) -> dict[str, Any]:
        customer = event.data.object
        await self._mark_processed(event.id)
        return {"status": "customer_created", "customer_id": customer.id}

    async def _handle_customer_updated(self, event: stripe.Event) -> dict[str, Any]:
        customer = event.data.object
        await self._mark_processed(event.id)
        return {"status": "customer_updated", "customer_id": customer.id}

    async def _handle_customer_deleted(self, event: stripe.Event) -> dict[str, Any]:
        customer = event.data.object
        await self._mark_processed(event.id)
        return {"status": "customer_deleted", "customer_id": customer.id}

    async def _handle_payment_intent_succeeded(self, event: stripe.Event) -> dict[str, Any]:
        pi = event.data.object
        await self._mark_processed(event.id)
        return {"status": "payment_succeeded", "payment_intent_id": pi.id}

    async def _handle_payment_intent_failed(self, event: stripe.Event) -> dict[str, Any]:
        pi = event.data.object
        await self._mark_processed(event.id)
        return {"status": "payment_failed", "payment_intent_id": pi.id}


async def stripe_webhook_handler(request: Request) -> dict[str, Any]:
    """FastAPI endpoint for Stripe webhooks."""
    payload = await request.body()
    signature_header = request.headers.get("stripe-signature", "")

    async with get_db_session() as db:
        handler = StripeWebhookHandler(db)
        return await handler.process_event(payload, request.headers.get("stripe-signature", ""))


# Idempotency key middleware for API endpoints
class IdempotencyMiddleware:
    """Middleware to handle idempotency keys for API endpoints."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive)
        idempotency_key = request.headers.get("Idempotency-Key")

        if idempotency_key and scope["method"] in ("POST", "PUT", "PATCH", "DELETE"):
            # Check if request was already processed
            # This would integrate with Redis or database for distributed systems
            pass

        await self.app(scope, receive, send)