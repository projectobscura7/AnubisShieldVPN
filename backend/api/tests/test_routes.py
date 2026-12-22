import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from types import SimpleNamespace

from app.db_models import Device, Platform, RefreshToken, TunnelSession
from app.auth import require_active_auth, require_auth
from app.config import settings
from app.routers import auth as auth_router
from app.routers import account as account_router
from app.routers import nodes as nodes_router
from app.routers import sessions as sessions_router
from app.routers import support as support_router
from app.routers.account import get_me
from app.routers.auth import logout, refresh_access_token, sign_in, sign_up
from app.routers.devices import register_device
from app.routers.nodes import list_nodes
from app.routers.sessions import create_session, rebind_session
from app.routers.support import (
    create_support_ticket,
    list_my_support_tickets,
    list_support_tickets,
    update_support_ticket,
)
from app.schemas import (
    AuthLogoutRequest,
    AuthRefreshRequest,
    AuthSignInRequest,
    AuthSignUpRequest,
    DeviceRegistrationRequest,
    SupportTicketCreateRequest,
    SupportTicketUpdateRequest,
    SessionCreateRequest,
    SessionRebindRequest,
)
from app.db_models import SupportTicket, User
from app.security import create_access_token
from app.wireguard import generate_wg_keypair


def _fake_request() -> SimpleNamespace:
    return SimpleNamespace(state=SimpleNamespace(request_id='test-request-id'))


def _fake_claims(user_id: str = 'test-user-123', email: str = 'test@example.com') -> dict[str, object]:
    return {'sub': user_id, 'email': email}


def _test_wg_privkey() -> str:
    private_key, _ = generate_wg_keypair()
    return private_key


@pytest.mark.asyncio
async def test_register_device_creates_then_updates(db_session: AsyncSession) -> None:
    payload = DeviceRegistrationRequest(
        device_id='android-test-1',
        public_key='wg_public_key_1234567890',
        platform='android',
    )

    created = await register_device(payload=payload, request=_fake_request(), claims=_fake_claims(), db=db_session)
    assert created.status == 'registered'

    updated_payload = DeviceRegistrationRequest(
        device_id='android-test-1',
        public_key='wg_public_key_1234567890_updated',
        platform='android',
    )
    updated = await register_device(payload=updated_payload, request=_fake_request(), claims=_fake_claims(), db=db_session)
    assert updated.status == 'updated'

    query = await db_session.execute(
        select(Device).where(Device.external_device_id == 'android-test-1')
    )
    device = query.scalar_one()
    assert device.public_key == 'wg_public_key_1234567890_updated'
    assert device.user_id == 'test-user-123'


@pytest.mark.asyncio
async def test_create_session_returns_404_when_device_missing(db_session: AsyncSession) -> None:
    with pytest.raises(HTTPException) as error_info:
        await create_session(
            payload=SessionCreateRequest(device_id='missing-device', preferred_region='de'),
            request=_fake_request(),
            claims=_fake_claims(),
            db=db_session,
        )

    assert error_info.value.status_code == 404
    assert error_info.value.detail == 'Device not registered'


class _FakeAssignmentResponse:
    def __init__(self, payload: dict[str, str]) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, str]:
        return self._payload


class _FakeAsyncClient:
    def __init__(self, *, payload: dict[str, str]) -> None:
        self._payload = payload

    async def __aenter__(self) -> '_FakeAsyncClient':
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None

    async def post(
        self,
        path: str,
        json: dict[str, str],
        headers: dict[str, str],
    ) -> _FakeAssignmentResponse:
        assert path == '/v1/assignments'
        assert 'device_id' in json
        assert headers.get('X-Request-ID') == 'test-request-id'
        return _FakeAssignmentResponse(self._payload)


@pytest.mark.asyncio
async def test_create_session_success(db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    device = Device(
        external_device_id='android-test-2',
        user_id='test-user-123',
        platform=Platform.android,
        public_key='wg_public_key_1234567890',
        private_key=_test_wg_privkey(),
    )
    db_session.add(device)
    await db_session.commit()

    def fake_async_client_factory(*args, **kwargs):
        return _FakeAsyncClient(
            payload={
                'region': 'de',
                'endpoint': '198.51.100.10:51820',
                'server_public_key': 'SERVER_PUBLIC_KEY_DE_1',
            }
        )

    monkeypatch.setattr(sessions_router.httpx, 'AsyncClient', fake_async_client_factory)

    response = await create_session(
        payload=SessionCreateRequest(device_id='android-test-2', preferred_region='de'),
        request=_fake_request(),
        claims=_fake_claims(),
        db=db_session,
    )

    assert response.assigned_region == 'de'
    assert response.endpoint == '198.51.100.10:51820'
    assert response.server_public_key == 'SERVER_PUBLIC_KEY_DE_1'
    assert response.client_address == '10.12.0.5/32'
    assert response.client_private_key
    assert response.dns == ['1.1.1.1', '8.8.8.8']

    session_query = await db_session.execute(
        select(TunnelSession).where(TunnelSession.id == response.session_id)
    )
    session_record = session_query.scalar_one()
    assert session_record.assigned_region == 'de'


@pytest.mark.asyncio
async def test_create_session_returns_503_when_control_plane_unavailable(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    device = Device(
        external_device_id='android-test-3',
        user_id='test-user-123',
        platform=Platform.android,
        public_key='wg_public_key_1234567890',
        private_key=_test_wg_privkey(),
    )
    db_session.add(device)
    await db_session.commit()

    class _UnavailableAsyncClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def post(self, path: str, json: dict[str, str], headers: dict[str, str]):
            raise httpx.ConnectError('control-plane down', request=httpx.Request('POST', 'http://control-plane/v1/assignments'))

    monkeypatch.setattr(sessions_router.httpx, 'AsyncClient', lambda *args, **kwargs: _UnavailableAsyncClient())

    with pytest.raises(HTTPException) as error_info:
        await create_session(
            payload=SessionCreateRequest(device_id='android-test-3', preferred_region='de'),
            request=_fake_request(),
            claims=_fake_claims(),
            db=db_session,
        )

    assert error_info.value.status_code == 503
    assert error_info.value.detail == 'Control-plane unavailable'


@pytest.mark.asyncio
async def test_require_auth_accepts_valid_bearer_token(db_session: AsyncSession) -> None:
    token_response = await sign_up(
        payload=AuthSignUpRequest(email='authz@example.com', password='secret123'),
        request=_fake_request(),
        db=db_session,
    )
    request = SimpleNamespace(
        headers={'Authorization': f'Bearer {token_response.access_token}'},
    )

    claims = require_auth(request=request)
    assert claims['email'] == 'authz@example.com'
    assert isinstance(claims['sub'], str)


def test_require_auth_rejects_missing_header() -> None:
    request = SimpleNamespace(headers={})

    with pytest.raises(HTTPException) as error_info:
        require_auth(request=request)

    assert error_info.value.status_code == 401
    assert error_info.value.detail == 'Missing authorization header'


def test_require_auth_rejects_invalid_token() -> None:
    request = SimpleNamespace(headers={'Authorization': 'Bearer invalid.token.value'})

    with pytest.raises(HTTPException) as error_info:
        require_auth(request=request)

    assert error_info.value.status_code == 401
    assert error_info.value.detail == 'Invalid or expired token'


def test_require_auth_accepts_token_signed_with_previous_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, 'jwt_secret_key', 'new-signing-key')
    monkeypatch.setattr(settings, 'jwt_previous_secret_keys', 'old-signing-key')

    token = create_access_token(
        subject='legacy-user-id',
        email='legacy@example.com',
        secret_key='old-signing-key',
        algorithm=settings.jwt_algorithm,
        expire_minutes=10,
    )
    request = SimpleNamespace(headers={'Authorization': f'Bearer {token}'})

    claims = require_auth(request=request)
    assert claims['sub'] == 'legacy-user-id'
    assert claims['email'] == 'legacy@example.com'


@pytest.mark.asyncio
async def test_require_active_auth_rejects_inactive_user(db_session: AsyncSession) -> None:
    sign_up_response = await sign_up(
        payload=AuthSignUpRequest(email='inactive@example.com', password='secret123'),
        request=_fake_request(),
        db=db_session,
    )
    request = SimpleNamespace(headers={'Authorization': f'Bearer {sign_up_response.access_token}'})

    claims = await require_active_auth(request=request, db=db_session)
    assert claims['sub'] == sign_up_response.user_id

    user_row = await db_session.execute(select(User).where(User.id == sign_up_response.user_id))
    user = user_row.scalar_one()
    user.is_active = False
    await db_session.commit()

    with pytest.raises(HTTPException) as error_info:
        await require_active_auth(request=request, db=db_session)

    assert error_info.value.status_code == 401
    assert error_info.value.detail == 'User account not found or inactive'


@pytest.mark.asyncio
async def test_get_me_success(db_session: AsyncSession) -> None:
    sign_up_response = await sign_up(
        payload=AuthSignUpRequest(email='account@example.com', password='secret123'),
        request=_fake_request(),
        db=db_session,
    )
    claims = require_auth(
        request=SimpleNamespace(headers={'Authorization': f'Bearer {sign_up_response.access_token}'})
    )

    response = await get_me(
        request=_fake_request(),
        claims=claims,
        db=db_session,
    )
    assert response.email == 'account@example.com'
    assert response.user_id == claims['sub']
    assert response.is_active is True


@pytest.mark.asyncio
async def test_get_me_returns_401_when_user_missing(db_session: AsyncSession) -> None:
    claims = {'sub': 'non-existent-user-id', 'email': 'ghost@example.com'}

    with pytest.raises(HTTPException) as error_info:
        await get_me(
            request=_fake_request(),
            claims=claims,
            db=db_session,
        )

    assert error_info.value.status_code == 401
    assert error_info.value.detail == 'User account not found'


@pytest.mark.asyncio
async def test_auth_sign_up_then_sign_in(db_session: AsyncSession) -> None:
    sign_up_response = await sign_up(
        payload=AuthSignUpRequest(email='person@example.com', password='secret123'),
        request=_fake_request(),
        db=db_session,
    )
    assert sign_up_response.email == 'person@example.com'
    assert sign_up_response.token_type == 'bearer'
    assert sign_up_response.access_token

    sign_in_response = await sign_in(
        payload=AuthSignInRequest(email='person@example.com', password='secret123'),
        request=_fake_request(),
        db=db_session,
    )
    assert sign_in_response.email == 'person@example.com'
    assert sign_in_response.access_token


@pytest.mark.asyncio
async def test_auth_sign_in_invalid_credentials(db_session: AsyncSession) -> None:
    await sign_up(
        payload=AuthSignUpRequest(email='person2@example.com', password='secret123'),
        request=_fake_request(),
        db=db_session,
    )

    with pytest.raises(HTTPException) as error_info:
        await sign_in(
            payload=AuthSignInRequest(email='person2@example.com', password='wrongpass'),
            request=_fake_request(),
            db=db_session,
        )

    assert error_info.value.status_code == 401
    assert error_info.value.detail == 'Invalid email or password'


@pytest.mark.asyncio
async def test_auth_refresh_rotates_token_and_revokes_old(db_session: AsyncSession) -> None:
    sign_up_response = await sign_up(
        payload=AuthSignUpRequest(email='refresh@example.com', password='secret123'),
        request=_fake_request(),
        db=db_session,
    )

    refreshed = await refresh_access_token(
        payload=AuthRefreshRequest(refresh_token=sign_up_response.refresh_token or ''),
        request=_fake_request(),
        db=db_session,
    )

    assert refreshed.access_token
    assert refreshed.refresh_token
    assert refreshed.refresh_token != sign_up_response.refresh_token

    rows = await db_session.execute(select(RefreshToken))
    tokens = rows.scalars().all()
    assert len(tokens) == 2
    assert sum(1 for token in tokens if token.revoked_at is not None) == 1

    with pytest.raises(HTTPException) as reused_error:
        await refresh_access_token(
            payload=AuthRefreshRequest(refresh_token=sign_up_response.refresh_token or ''),
            request=_fake_request(),
            db=db_session,
        )

    assert reused_error.value.status_code == 401
    assert reused_error.value.detail == 'Refresh token already revoked'


@pytest.mark.asyncio
async def test_auth_logout_revokes_refresh_token(db_session: AsyncSession) -> None:
    sign_up_response = await sign_up(
        payload=AuthSignUpRequest(email='logout@example.com', password='secret123'),
        request=_fake_request(),
        db=db_session,
    )
    refresh_token = sign_up_response.refresh_token or ''

    response = await logout(
        payload=AuthLogoutRequest(refresh_token=refresh_token),
        request=_fake_request(),
        db=db_session,
    )
    assert response['status'] == 'ok'

    with pytest.raises(HTTPException) as refresh_after_logout_error:
        await refresh_access_token(
            payload=AuthRefreshRequest(refresh_token=refresh_token),
            request=_fake_request(),
            db=db_session,
        )

    assert refresh_after_logout_error.value.status_code == 401
    assert refresh_after_logout_error.value.detail == 'Refresh token already revoked'


@pytest.mark.asyncio
async def test_create_support_ticket_persists_record(db_session: AsyncSession) -> None:
    sign_up_response = await sign_up(
        payload=AuthSignUpRequest(email='support-user@example.com', password='secret123'),
        request=_fake_request(),
        db=db_session,
    )
    claims = require_auth(
        request=SimpleNamespace(headers={'Authorization': f'Bearer {sign_up_response.access_token}'})
    )

    created = await create_support_ticket(
        payload=SupportTicketCreateRequest(
            category='connectivity',
            subject='Cannot connect on LTE',
            message='Tunnel keeps dropping every few minutes on LTE network.',
            device_id='android-test-4',
            request_id='req-123',
        ),
        request=_fake_request(),
        claims=claims,
        db=db_session,
    )

    assert created.ticket_id
    assert created.status == 'open'

    rows = await db_session.execute(select(SupportTicket).where(SupportTicket.id == created.ticket_id))
    ticket = rows.scalar_one()
    assert ticket.subject == 'Cannot connect on LTE'
    assert ticket.email == 'support-user@example.com'


@pytest.mark.asyncio
async def test_list_support_tickets_for_admin_returns_recent_entries(db_session: AsyncSession) -> None:
    sign_up_response = await sign_up(
        payload=AuthSignUpRequest(email='support-admin-data@example.com', password='secret123'),
        request=_fake_request(),
        db=db_session,
    )
    claims = require_auth(
        request=SimpleNamespace(headers={'Authorization': f'Bearer {sign_up_response.access_token}'})
    )

    await create_support_ticket(
        payload=SupportTicketCreateRequest(
            category='billing',
            subject='Billing receipt missing',
            message='Need invoice details for the last transaction.',
            device_id='android-test-5',
        ),
        request=_fake_request(),
        claims=claims,
        db=db_session,
    )

    admin_claims = {'sub': 'admin-1', 'role': 'admin'}
    items = await list_support_tickets(
        request=_fake_request(),
        claims=admin_claims,
        db=db_session,
        limit=10,
    )

    assert len(items) >= 1
    assert any(item.subject == 'Billing receipt missing' for item in items)


@pytest.mark.asyncio
async def test_list_my_support_tickets_returns_user_items(db_session: AsyncSession) -> None:
    sign_up_response = await sign_up(
        payload=AuthSignUpRequest(email='support-mine@example.com', password='secret123'),
        request=_fake_request(),
        db=db_session,
    )
    claims = require_auth(
        request=SimpleNamespace(headers={'Authorization': f'Bearer {sign_up_response.access_token}'})
    )

    await create_support_ticket(
        payload=SupportTicketCreateRequest(
            category='connectivity',
            subject='My personal issue',
            message='Detailed issue details for my ticket history listing.',
        ),
        request=_fake_request(),
        claims=claims,
        db=db_session,
    )

    items = await list_my_support_tickets(
        request=_fake_request(),
        claims=claims,
        db=db_session,
        limit=10,
    )

    assert len(items) >= 1
    assert any(item.subject == 'My personal issue' for item in items)


@pytest.mark.asyncio
async def test_update_support_ticket_allows_admin_triage(db_session: AsyncSession) -> None:
    sign_up_response = await sign_up(
        payload=AuthSignUpRequest(email='support-update@example.com', password='secret123'),
        request=_fake_request(),
        db=db_session,
    )
    user_claims = require_auth(
        request=SimpleNamespace(headers={'Authorization': f'Bearer {sign_up_response.access_token}'})
    )

    created = await create_support_ticket(
        payload=SupportTicketCreateRequest(
            category='billing',
            subject='Please triage',
            message='Need admin triage on this support request.',
        ),
        request=_fake_request(),
        claims=user_claims,
        db=db_session,
    )

    updated = await update_support_ticket(
        ticket_id=created.ticket_id,
        payload=SupportTicketUpdateRequest(status='triaged', admin_notes='Assigned to Tier 2.'),
        request=_fake_request(),
        claims={'sub': 'admin-2', 'role': 'admin'},
        db=db_session,
    )

    assert updated.status == 'triaged'

    rows = await db_session.execute(select(SupportTicket).where(SupportTicket.id == created.ticket_id))
    stored = rows.scalar_one()
    assert stored.admin_notes == 'Assigned to Tier 2.'


@pytest.mark.asyncio
async def test_auth_sign_in_locks_after_repeated_failures(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await sign_up(
        payload=AuthSignUpRequest(email='locked@example.com', password='secret123'),
        request=_fake_request(),
        db=db_session,
    )

    monkeypatch.setattr(settings, 'auth_fail_max_attempts', 2)
    monkeypatch.setattr(settings, 'auth_lockout_seconds', 60)
    monkeypatch.setattr(settings, 'auth_fail_window_seconds', 300)

    with pytest.raises(HTTPException) as first_error:
        await sign_in(
            payload=AuthSignInRequest(email='locked@example.com', password='wrongpass'),
            request=_fake_request(),
            db=db_session,
        )
    assert first_error.value.status_code == 401

    with pytest.raises(HTTPException) as second_error:
        await sign_in(
            payload=AuthSignInRequest(email='locked@example.com', password='wrongpass'),
            request=_fake_request(),
            db=db_session,
        )
    assert second_error.value.status_code == 429
    assert 'Too many failed sign-in attempts' in second_error.value.detail
    assert second_error.value.headers == {'Retry-After': '60'}


class _FakeNodesResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, object]:
        return self._payload


class _FakeNodesAsyncClient:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def get(self, path: str, headers: dict[str, str]) -> _FakeNodesResponse:
        assert path == '/v1/nodes'
        assert headers.get('X-Request-ID') == 'test-request-id'
        return _FakeNodesResponse(
            {
                'nodes': [
                    {
                        'id': 'node-1',
                        'name': 'Frankfurt-1',
                        'region': 'de',
                        'status': 'healthy',
                        'endpoint': 'de-1.example.net:51820',
                        'max_sessions': 200,
                        'active_sessions': 42,
                    }
                ]
            }
        )


@pytest.mark.asyncio
async def test_list_nodes_success(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(nodes_router.httpx, 'AsyncClient', lambda *args, **kwargs: _FakeNodesAsyncClient())

    response = await list_nodes(request=_fake_request())
    assert len(response.nodes) == 1
    assert response.nodes[0].region == 'de'
    assert response.nodes[0].name == 'Frankfurt-1'


@pytest.mark.asyncio
async def test_list_nodes_returns_503_when_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    class _UnavailableNodesAsyncClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def get(self, path: str, headers: dict[str, str]):
            raise httpx.ConnectError('control-plane down', request=httpx.Request('GET', 'http://control-plane/v1/nodes'))

    monkeypatch.setattr(nodes_router.httpx, 'AsyncClient', lambda *args, **kwargs: _UnavailableNodesAsyncClient())

    with pytest.raises(HTTPException) as error_info:
        await list_nodes(request=_fake_request())

    assert error_info.value.status_code == 503
    assert error_info.value.detail == 'Control-plane unavailable'


@pytest.mark.asyncio
async def test_register_device_binds_user_ownership(db_session: AsyncSession) -> None:
    user_response = await sign_up(
        payload=AuthSignUpRequest(email='owner@example.com', password='secret123'),
        request=_fake_request(),
        db=db_session,
    )
    claims = require_auth(
        request=SimpleNamespace(headers={'Authorization': f'Bearer {user_response.access_token}'})
    )

    await register_device(
        payload=DeviceRegistrationRequest(
            device_id='owned-device-1',
            public_key='wg_key_123456789012345678',
            platform='android',
        ),
        request=_fake_request(),
        claims=claims,
        db=db_session,
    )

    device_query = await db_session.execute(
        select(Device).where(Device.external_device_id == 'owned-device-1')
    )
    device = device_query.scalar_one()
    assert device.user_id == user_response.user_id


class _FakeSessionAsyncClient:
    def __init__(self, *, assignment_payload: dict[str, str]) -> None:
        self._payload = assignment_payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def post(self, path: str, json: dict[str, str], headers: dict[str, str]):
        assert path == '/v1/assignments'
        return _FakeAssignmentResponse(self._payload)


@pytest.mark.asyncio
async def test_create_session_enforces_device_ownership(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner_response = await sign_up(
        payload=AuthSignUpRequest(email='owner2@example.com', password='secret123'),
        request=_fake_request(),
        db=db_session,
    )
    other_user = User(email='other@example.com', password_hash='fakehash', is_active=True)
    db_session.add(other_user)
    await db_session.commit()

    other_claims = {'sub': other_user.id, 'email': other_user.email}

    device = Device(
        external_device_id='shared-device',
        user_id=owner_response.user_id,
        platform=Platform.android,
        public_key='wg_key_shared',
        private_key=_test_wg_privkey(),
    )
    db_session.add(device)
    await db_session.commit()

    def fake_session_client_factory(*args, **kwargs):
        return _FakeSessionAsyncClient(
            assignment_payload={
                'region': 'de',
                'endpoint': '198.51.100.10:51820',
                'server_public_key': 'SERVER_KEY',
            }
        )

    monkeypatch.setattr(sessions_router.httpx, 'AsyncClient', fake_session_client_factory)

    with pytest.raises(HTTPException) as error_info:
        await create_session(
            payload=SessionCreateRequest(device_id='shared-device', preferred_region='de'),
            request=_fake_request(),
            claims=other_claims,
            db=db_session,
        )

    assert error_info.value.status_code == 403
    assert error_info.value.detail == 'Device ownership validation failed'


@pytest.mark.asyncio
async def test_rebind_session_success(db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    """Test successful session rebind to new node."""
    device = Device(
        external_device_id='android-rebind-1',
        user_id='test-user-123',
        platform=Platform.android,
        public_key='wg_public_key_1234567890',
        private_key=_test_wg_privkey(),
    )
    db_session.add(device)
    await db_session.commit()

    session = TunnelSession(
        device_id=device.id,
        assigned_region='de',
        endpoint='198.51.100.10:51820',
        server_public_key='SERVER_PUBLIC_KEY_DE_1',
        client_private_key=device.private_key,
        client_address='10.12.0.5/32',
        dns_csv='1.1.1.1,8.8.8.8',
    )
    db_session.add(session)
    await db_session.commit()

    def fake_async_client_factory(*args, **kwargs):
        return _FakeAsyncClient(
            payload={
                'region': 'us',
                'endpoint': '203.0.113.1:51820',
                'server_public_key': 'SERVER_PUBLIC_KEY_US_1',
            }
        )

    monkeypatch.setattr(sessions_router.httpx, 'AsyncClient', fake_async_client_factory)

    response = await rebind_session(
        session_id=session.id,
        payload=SessionRebindRequest(session_id=session.id, preferred_region='us'),
        request=_fake_request(),
        claims=_fake_claims(),
        db=db_session,
    )

    assert response.session_id == session.id
    assert response.assigned_region == 'us'
    assert response.endpoint == '203.0.113.1:51820'
    assert response.server_public_key == 'SERVER_PUBLIC_KEY_US_1'
    assert response.rebind_reason == 'node_unhealthy'
    assert response.client_private_key

    session_query = await db_session.execute(
        select(TunnelSession).where(TunnelSession.id == session.id)
    )
    updated_session = session_query.scalar_one()
    assert updated_session.assigned_region == 'us'
    assert updated_session.endpoint == '203.0.113.1:51820'


@pytest.mark.asyncio
async def test_rebind_session_returns_404_when_session_missing(db_session: AsyncSession) -> None:
    """Test rebind returns 404 when session doesn't exist."""
    with pytest.raises(HTTPException) as error_info:
        await rebind_session(
            session_id='non-existent-session',
            payload=SessionRebindRequest(session_id='non-existent-session'),
            request=_fake_request(),
            claims=_fake_claims(),
            db=db_session,
        )

    assert error_info.value.status_code == 404
    assert error_info.value.detail == 'Session not found'


@pytest.mark.asyncio
async def test_rebind_session_returns_403_when_unauthorized(db_session: AsyncSession) -> None:
    """Test rebind returns 403 when user doesn't own the session."""
    device = Device(
        external_device_id='android-rebind-2',
        user_id='device-owner-id',
        platform=Platform.android,
        public_key='wg_public_key_1234567890',
        private_key=_test_wg_privkey(),
    )
    db_session.add(device)
    await db_session.commit()

    session = TunnelSession(
        device_id=device.id,
        assigned_region='de',
        endpoint='198.51.100.10:51820',
        server_public_key='SERVER_PUBLIC_KEY_DE_1',
        client_private_key=device.private_key,
        client_address='10.12.0.5/32',
        dns_csv='1.1.1.1,8.8.8.8',
    )
    db_session.add(session)
    await db_session.commit()

    with pytest.raises(HTTPException) as error_info:
        await rebind_session(
            session_id=session.id,
            payload=SessionRebindRequest(session_id=session.id),
            request=_fake_request(),
            claims=_fake_claims(user_id='different-user-id'),
            db=db_session,
        )

    assert error_info.value.status_code == 403
    assert error_info.value.detail == 'Unauthorized to rebind this session'


@pytest.mark.asyncio
async def test_rebind_session_returns_503_when_control_plane_unavailable(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test rebind returns 503 when control-plane is unavailable."""
    device = Device(
        external_device_id='android-rebind-3',
        user_id='test-user-123',
        platform=Platform.android,
        public_key='wg_public_key_1234567890',
        private_key=_test_wg_privkey(),
    )
    db_session.add(device)
    await db_session.commit()

    session = TunnelSession(
        device_id=device.id,
        assigned_region='de',
        endpoint='198.51.100.10:51820',
        server_public_key='SERVER_PUBLIC_KEY_DE_1',
        client_private_key=device.private_key,
        client_address='10.12.0.5/32',
        dns_csv='1.1.1.1,8.8.8.8',
    )
    db_session.add(session)
    await db_session.commit()

    class _UnavailableAsyncClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def post(self, path: str, json: dict[str, str], headers: dict[str, str]):
            raise httpx.ConnectError('control-plane down', request=httpx.Request('POST', 'http://control-plane/v1/assignments'))

    monkeypatch.setattr(sessions_router.httpx, 'AsyncClient', lambda *args, **kwargs: _UnavailableAsyncClient())

    with pytest.raises(HTTPException) as error_info:
        await rebind_session(
            session_id=session.id,
            payload=SessionRebindRequest(session_id=session.id),
            request=_fake_request(),
            claims=_fake_claims(),
            db=db_session,
        )

    assert error_info.value.status_code == 503
    assert error_info.value.detail == 'Control-plane unavailable'
