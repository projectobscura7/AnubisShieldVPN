"""Phase 7 tests: Monetization and Operations"""

import pytest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db_models import (
    User,
    SubscriptionPlan,
    UserSubscription,
    BillingInvoice,
    AdminIncident,
    AdminOperationLog,
    SubscriptionStatus,
    InvoiceStatus,
    IncidentStatus,
    IncidentSeverity,
)
from app.routers.billing import (
    list_subscription_plans,
    get_current_subscription,
    list_invoices,
    start_subscription,
    cancel_subscription,
)
from app.routers.admin import (
    list_incidents,
    create_incident,
    update_incident,
    list_operation_logs,
)


def _fake_request() -> SimpleNamespace:
    return SimpleNamespace(state=SimpleNamespace(request_id='test-request-id'))


def _fake_claims(user_id: str = 'test-user-123', email: str = 'test@example.com', role: str = 'user') -> dict[str, object]:
    return {'sub': user_id, 'email': email, 'role': role}


class TestBillingPlans:
    """Test subscription plan listing"""
    
    @pytest.mark.asyncio
    async def test_list_subscription_plans(self, db_session: AsyncSession):
        """GET /v1/billing/plans returns available plans"""
        plans = [
            SubscriptionPlan(code="free", display_name="Free", monthly_price_cents=0, max_devices=1),
            SubscriptionPlan(code="pro", display_name="Pro", monthly_price_cents=999, max_devices=5),
            SubscriptionPlan(code="family", display_name="Family", monthly_price_cents=1999, max_devices=10),
        ]
        for plan in plans:
            db_session.add(plan)
        await db_session.commit()
        
        result = await list_subscription_plans(_fake_request(), db_session)
        
        assert len(result) == 3
        assert result[0].code == "free"
        assert result[1].code == "pro"
        assert result[2].code == "family"


class TestUserSubscriptions:
    """Test subscription management"""
    
    @pytest.mark.asyncio
    async def test_get_current_subscription(self, db_session: AsyncSession):
        """GET /v1/billing/subscriptions/current returns active subscription"""
        user = User(email="test@example.com", password_hash="hash")
        db_session.add(user)
        await db_session.commit()
        
        plan = SubscriptionPlan(code="pro", display_name="Pro", monthly_price_cents=999, max_devices=5)
        db_session.add(plan)
        await db_session.commit()
        
        now = datetime.now(timezone.utc)
        subscription = UserSubscription(
            user_id=user.id,
            plan_id=plan.id,
            status=SubscriptionStatus.active,
            started_at=now,
        )
        db_session.add(subscription)
        await db_session.commit()
        
        claims = _fake_claims(user_id=user.id)
        result = await get_current_subscription(_fake_request(), claims, db_session)
        
        assert result is not None
        assert result.plan_code == "pro"
        assert result.status == "active"
        assert result.max_devices == 5
    
    @pytest.mark.asyncio
    async def test_start_subscription(self, db_session: AsyncSession):
        """POST /v1/billing/subscribe/{plan_code} starts subscription"""
        user = User(email="test2@example.com", password_hash="hash")
        db_session.add(user)
        await db_session.commit()
        
        plan = SubscriptionPlan(code="pro", display_name="Pro", monthly_price_cents=999, max_devices=5)
        db_session.add(plan)
        await db_session.commit()
        
        claims = _fake_claims(user_id=user.id)
        result = await start_subscription("pro", _fake_request(), claims, db_session)
        
        assert result.plan_code == "pro"
        assert result.status == "active"
    
    @pytest.mark.asyncio
    async def test_cancel_subscription(self, db_session: AsyncSession):
        """POST /v1/billing/cancel-subscription cancels active subscription"""
        user = User(email="test3@example.com", password_hash="hash")
        db_session.add(user)
        await db_session.commit()
        
        plan = SubscriptionPlan(code="pro", display_name="Pro", monthly_price_cents=999, max_devices=5)
        db_session.add(plan)
        await db_session.commit()
        
        subscription = UserSubscription(
            user_id=user.id,
            plan_id=plan.id,
            status=SubscriptionStatus.active,
        )
        db_session.add(subscription)
        await db_session.commit()
        
        claims = _fake_claims(user_id=user.id)
        result = await cancel_subscription(_fake_request(), claims, db_session)
        
        assert result["status"] == "canceled"
        
        query = select(UserSubscription).where(UserSubscription.user_id == user.id)
        db_result = await db_session.execute(query)
        sub = db_result.scalar_one()
        assert sub.status == SubscriptionStatus.canceled


class TestBillingInvoices:
    """Test invoice management"""
    
    @pytest.mark.asyncio
    async def test_list_invoices(self, db_session: AsyncSession):
        """GET /v1/billing/invoices lists user invoices"""
        user = User(email="test4@example.com", password_hash="hash")
        db_session.add(user)
        await db_session.commit()
        
        now = datetime.now(timezone.utc)
        invoices = [
            BillingInvoice(
                user_id=user.id,
                amount_cents=999,
                currency="usd",
                status=InvoiceStatus.paid,
                period_start=now - timedelta(days=30),
                period_end=now,
                paid_at=now,
            ),
            BillingInvoice(
                user_id=user.id,
                amount_cents=999,
                currency="usd",
                status=InvoiceStatus.sent,
                period_start=now,
                period_end=now + timedelta(days=30),
            ),
        ]
        for invoice in invoices:
            db_session.add(invoice)
        await db_session.commit()
        
        claims = _fake_claims(user_id=user.id)
        result = await list_invoices(_fake_request(), claims, db_session)
        
        assert len(result) == 2


class TestAdminIncidents:
    """Test incident tracking"""
    
    @pytest.mark.asyncio
    async def test_create_incident(self, db_session: AsyncSession):
        """POST /v1/admin/incidents creates incident"""
        admin_claims = _fake_claims(role='admin')
        
        result = await create_incident(
            title="API Latency High",
            description="P95 latency exceeds 2s threshold",
            severity="warning",
            affected_service="api",
            request=_fake_request(),
            admin_claims=admin_claims,
            db=db_session,
        )
        
        assert result["title"] == "API Latency High"
        assert result["severity"] == "warning"
        assert result["status"] == "open"
    
    @pytest.mark.asyncio
    async def test_list_incidents(self, db_session: AsyncSession):
        """GET /v1/admin/incidents lists incidents"""
        incidents = [
            AdminIncident(
                title="Database Down",
                description="PostgreSQL unavailable",
                severity=IncidentSeverity.critical,
                status=IncidentStatus.open,
                affected_service="database",
            ),
            AdminIncident(
                title="High Latency",
                description="P95 > 2s",
                severity=IncidentSeverity.warning,
                status=IncidentStatus.investigating,
                affected_service="api",
            ),
        ]
        for incident in incidents:
            db_session.add(incident)
        await db_session.commit()
        
        admin_claims = _fake_claims(role='admin')
        result = await list_incidents(_fake_request(), admin_claims, db_session)
        
        assert len(result) == 2
    
    @pytest.mark.asyncio
    async def test_update_incident(self, db_session: AsyncSession):
        """PATCH /v1/admin/incidents/{id} updates incident"""
        incident = AdminIncident(
            title="API Down",
            description="API service unavailable",
            severity=IncidentSeverity.critical,
            status=IncidentStatus.open,
        )
        db_session.add(incident)
        await db_session.commit()
        
        admin_claims = _fake_claims(role='admin')
        result = await update_incident(
            incident_id=incident.id,
            status="resolved",
            assigned_to="engineer@example.com",
            request=_fake_request(),
            admin_claims=admin_claims,
            db=db_session,
        )
        
        assert result["status"] == "resolved"


class TestAdminOperationLogs:
    """Test operation audit logs"""
    
    @pytest.mark.asyncio
    async def test_list_operation_logs(self, db_session: AsyncSession):
        """GET /v1/admin/operation-logs lists admin actions"""
        logs = [
            AdminOperationLog(
                admin_id="admin1",
                action="node.create",
                resource_type="node",
                resource_id="node-us-east-1",
                details="Created new node in US East region",
                ip_address="192.168.1.1",
            ),
            AdminOperationLog(
                admin_id="admin1",
                action="incident.create",
                resource_type="incident",
                resource_id="inc-123",
                details="Created critical incident",
                ip_address="192.168.1.1",
            ),
        ]
        for log in logs:
            db_session.add(log)
        await db_session.commit()
        
        admin_claims = _fake_claims(role='admin')
        result = await list_operation_logs(_fake_request(), admin_claims, db_session)
        
        assert len(result) == 2


class TestPhase7Integration:
    """End-to-end Phase 7 workflows"""
    
    @pytest.mark.asyncio
    async def test_subscription_lifecycle(self, db_session: AsyncSession):
        """Test full subscription flow"""
        user = User(email="integration@example.com", password_hash="hash")
        db_session.add(user)
        await db_session.commit()
        
        plans = [
            SubscriptionPlan(code="free", display_name="Free", monthly_price_cents=0, max_devices=1),
            SubscriptionPlan(code="pro", display_name="Pro", monthly_price_cents=999, max_devices=5),
        ]
        for plan in plans:
            db_session.add(plan)
        await db_session.commit()
        
        # List plans
        result = await list_subscription_plans(_fake_request(), db_session)
        assert len(result) == 2
        
        # Subscribe
        claims = _fake_claims(user_id=user.id)
        result = await start_subscription("pro", _fake_request(), claims, db_session)
        assert result.plan_code == "pro"
        
        # Get current subscription
        result = await get_current_subscription(_fake_request(), claims, db_session)
        assert result.status == "active"
        
        # Cancel
        result = await cancel_subscription(_fake_request(), claims, db_session)
        assert result["status"] == "canceled"
    
    @pytest.mark.asyncio
    async def test_incident_lifecycle(self, db_session: AsyncSession):
        """Test full incident workflow"""
        admin_claims = _fake_claims(role='admin')
        
        # Create
        result = await create_incident(
            title="High API Latency",
            description="P95 latency > 2s",
            severity="warning",
            affected_service="api",
            request=_fake_request(),
            admin_claims=admin_claims,
            db=db_session,
        )
        incident_id = result["id"]
        
        # List
        result = await list_incidents(_fake_request(), admin_claims, db_session)
        assert len(result) > 0
        
        # Update to resolved
        result = await update_incident(
            incident_id=incident_id,
            status="resolved",
            request=_fake_request(),
            admin_claims=admin_claims,
            db=db_session,
        )
        assert result["status"] == "resolved"
