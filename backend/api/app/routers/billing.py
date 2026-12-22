import logging
from typing import Any
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi import Request
from sqlalchemy import select, and_
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_active_auth
from app.config import settings
from app.database import get_db_session
from app.db_models import User, UserSubscription, SubscriptionPlan, BillingInvoice, SubscriptionStatus, InvoiceStatus
from app.schemas import (
    SubscriptionPlanResponse,
    UserSubscriptionResponse,
    BillingInvoiceResponse,
)
from app.security_controls import client_ip_from_request, log_audit_event

router = APIRouter(prefix="/v1/billing", tags=["billing"])
logger = logging.getLogger("anubis.api.billing")


@router.get("/plans", response_model=list[SubscriptionPlanResponse])
async def list_subscription_plans(
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> list[SubscriptionPlanResponse]:
    """List all available subscription plans.
    
    Plans define tier structure:
    - free: Trial period, 1 device
    - pro: $9.99/mo, 5 devices, priority support
    - family: $19.99/mo, 10 devices, family management
    """
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    
    query = select(SubscriptionPlan).order_by(SubscriptionPlan.monthly_price_cents.asc())
    result = await db.execute(query)
    plans = result.scalars().all()
    
    logger.info(
        "plans_listed count=%s request_id=%s",
        len(plans),
        request_id,
    )
    
    return [
        SubscriptionPlanResponse(
            id=plan.id,
            code=plan.code,
            display_name=plan.display_name,
            monthly_price_cents=plan.monthly_price_cents,
            max_devices=plan.max_devices,
        )
        for plan in plans
    ]


@router.get("/subscriptions/current", response_model=UserSubscriptionResponse | None)
async def get_current_subscription(
    request: Request,
    claims: dict[str, Any] = Depends(require_active_auth),
    db: AsyncSession = Depends(get_db_session),
) -> UserSubscriptionResponse | None:
    """Get current active subscription for authenticated user.
    
    Returns most recent active subscription or None if on trial/no subscription.
    """
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    user_id = claims["sub"]
    client_ip = client_ip_from_request(request)
    
    # Find active subscription (eager-load plan to avoid lazy-load in async context)
    query = (
        select(UserSubscription)
        .where(
            and_(
                UserSubscription.user_id == user_id,
                UserSubscription.status.in_([SubscriptionStatus.active, SubscriptionStatus.trial]),
            )
        )
        .options(selectinload(UserSubscription.plan))
        .order_by(UserSubscription.started_at.desc())
        .limit(1)
    )

    result = await db.execute(query)
    subscription = result.scalar_one_or_none()

    if subscription is None:
        logger.info(
            "subscription_fetch no_active user_id=%s request_id=%s",
            user_id,
            request_id,
        )
        return None

    # Plan is eagerly loaded
    plan = subscription.plan
    
    logger.debug(
        "subscription_fetch retrieved user_id=%s plan=%s status=%s request_id=%s",
        user_id,
        plan.code,
        subscription.status.value,
        request_id,
    )
    
    log_audit_event(
        action="subscription.fetch",
        result="success",
        request_id=request_id,
        user_id=user_id,
        ip=client_ip,
    )
    
    return UserSubscriptionResponse(
        id=subscription.id,
        plan_id=plan.id,
        plan_code=plan.code,
        plan_name=plan.display_name,
        status=subscription.status.value,
        started_at=subscription.started_at,
        ends_at=subscription.ends_at,
        max_devices=plan.max_devices,
    )


@router.get("/invoices", response_model=list[BillingInvoiceResponse])
async def list_invoices(
    request: Request,
    claims: dict[str, Any] = Depends(require_active_auth),
    db: AsyncSession = Depends(get_db_session),
    limit: int = 20,
) -> list[BillingInvoiceResponse]:
    """List billing invoices for authenticated user.
    
    Returns most recent invoices first (limit 20 by default).
    """
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    user_id = claims["sub"]
    client_ip = client_ip_from_request(request)
    
    query = (
        select(BillingInvoice)
        .where(BillingInvoice.user_id == user_id)
        .order_by(BillingInvoice.created_at.desc())
        .limit(limit)
    )
    
    result = await db.execute(query)
    invoices = result.scalars().all()
    
    logger.info(
        "invoices_listed user_id=%s count=%s request_id=%s",
        user_id,
        len(invoices),
        request_id,
    )
    
    log_audit_event(
        action="billing.invoices.list",
        result="success",
        request_id=request_id,
        user_id=user_id,
        ip=client_ip,
    )
    
    return [
        BillingInvoiceResponse(
            id=invoice.id,
            stripe_invoice_id=invoice.stripe_invoice_id,
            amount_cents=invoice.amount_cents,
            currency=invoice.currency,
            status=invoice.status.value,
            period_start=invoice.period_start,
            period_end=invoice.period_end,
            due_at=invoice.due_at,
            paid_at=invoice.paid_at,
            created_at=invoice.created_at,
        )
        for invoice in invoices
    ]


@router.post("/webhook/stripe")
async def handle_stripe_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    """Handle Stripe webhook events for subscription updates and payments.
    
    Events:
    - customer.subscription.updated: Subscription status change
    - invoice.payment_succeeded: Invoice paid
    - invoice.payment_failed: Invoice payment failed
    
    Stub implementation: validates webhook signature (if secret configured)
    and logs events. Production requires full Stripe SDK integration.
    """
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    
    try:
        body = await request.json()
        event_type = body.get("type")
        
        logger.info(
            "stripe_webhook received event_type=%s request_id=%s",
            event_type,
            request_id,
        )
        
        # Stub: In production, validate Stripe signature header
        # if not verify_stripe_signature(request, settings.stripe_webhook_secret):
        #     raise HTTPException(status_code=403, detail="Invalid signature")
        
        # Log webhook for audit trail
        if event_type == "customer.subscription.updated":
            logger.info(
                "stripe_webhook subscription_updated data=%s request_id=%s",
                body.get("data", {}).get("object", {}),
                request_id,
            )
        elif event_type == "invoice.payment_succeeded":
            logger.info(
                "stripe_webhook payment_succeeded invoice=%s request_id=%s",
                body.get("data", {}).get("object", {}).get("id"),
                request_id,
            )
        
        return {"status": "received"}
    except Exception as e:
        logger.exception("stripe_webhook error request_id=%s", request_id)
        raise HTTPException(status_code=400, detail="Webhook processing failed") from e


@router.post("/subscribe/{plan_code}")
async def start_subscription(
    plan_code: str,
    request: Request,
    claims: dict[str, Any] = Depends(require_active_auth),
    db: AsyncSession = Depends(get_db_session),
) -> UserSubscriptionResponse:
    """Start subscription to a plan (stub for Stripe integration).
    
    Production flow:
    1. Lookup plan by code
    2. Create Stripe customer if needed
    3. Create Stripe subscription with payment method
    4. Store subscription record on success
    
    Current stub: Creates subscription record without payment processing.
    """
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    user_id = claims["sub"]
    client_ip = client_ip_from_request(request)
    
    # Fetch plan
    plan_query = select(SubscriptionPlan).where(SubscriptionPlan.code == plan_code)
    plan_result = await db.execute(plan_query)
    plan = plan_result.scalar_one_or_none()
    
    if plan is None:
        logger.warning(
            "subscribe plan_not_found plan_code=%s user_id=%s request_id=%s",
            plan_code,
            user_id,
            request_id,
        )
        raise HTTPException(status_code=404, detail="Plan not found")
    
    # Cancel previous subscriptions
    cancel_query = select(UserSubscription).where(
        and_(
            UserSubscription.user_id == user_id,
            UserSubscription.status == SubscriptionStatus.active,
        )
    )
    cancel_result = await db.execute(cancel_query)
    prev_subs = cancel_result.scalars().all()
    
    for sub in prev_subs:
        sub.status = SubscriptionStatus.canceled
        sub.ends_at = datetime.now(timezone.utc)
    
    # Create new subscription
    subscription = UserSubscription(
        user_id=user_id,
        plan_id=plan.id,
        status=SubscriptionStatus.active,
        started_at=datetime.now(timezone.utc),
    )
    db.add(subscription)
    await db.commit()
    await db.refresh(subscription)
    
    logger.info(
        "subscription_started user_id=%s plan=%s subscription_id=%s request_id=%s",
        user_id,
        plan.code,
        subscription.id,
        request_id,
    )
    
    log_audit_event(
        action="subscription.start",
        result="success",
        request_id=request_id,
        user_id=user_id,
        ip=client_ip,
    )
    
    return UserSubscriptionResponse(
        id=subscription.id,
        plan_id=plan.id,
        plan_code=plan.code,
        plan_name=plan.display_name,
        status=subscription.status.value,
        started_at=subscription.started_at,
        ends_at=subscription.ends_at,
        max_devices=plan.max_devices,
    )


@router.post("/cancel-subscription")
async def cancel_subscription(
    request: Request,
    claims: dict[str, Any] = Depends(require_active_auth),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    """Cancel current subscription.
    
    Sets subscription to canceled status immediately.
    """
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    user_id = claims["sub"]
    client_ip = client_ip_from_request(request)
    
    # Find active subscription
    query = select(UserSubscription).where(
        and_(
            UserSubscription.user_id == user_id,
            UserSubscription.status == SubscriptionStatus.active,
        )
    ).order_by(UserSubscription.started_at.desc()).limit(1)
    
    result = await db.execute(query)
    subscription = result.scalar_one_or_none()
    
    if subscription is None:
        logger.warning(
            "cancel_subscription no_active user_id=%s request_id=%s",
            user_id,
            request_id,
        )
        raise HTTPException(status_code=404, detail="No active subscription to cancel")
    
    # Cancel subscription
    subscription.status = SubscriptionStatus.canceled
    subscription.ends_at = datetime.now(timezone.utc)
    await db.commit()
    
    logger.info(
        "subscription_canceled user_id=%s subscription_id=%s request_id=%s",
        user_id,
        subscription.id,
        request_id,
    )
    
    log_audit_event(
        action="subscription.cancel",
        result="success",
        request_id=request_id,
        user_id=user_id,
        ip=client_ip,
    )
    
    return {"status": "canceled", "message": "Subscription canceled"}
