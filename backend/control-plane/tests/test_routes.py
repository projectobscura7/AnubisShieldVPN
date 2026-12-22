import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from types import SimpleNamespace

from app.db_models import AssignmentStatus, Node, NodeAssignment, NodeHealthSample, NodeStatus
from app.routers.assign import assign_node
from app.routers.health import ingest_health
from app.routers.nodes import list_nodes
from app.schemas import AssignmentRequest, HealthCheckRequest


def _fake_request() -> SimpleNamespace:
    return SimpleNamespace(state=SimpleNamespace(request_id='test-request-id'))


@pytest.mark.asyncio
async def test_list_nodes_returns_all_sorted(db_session: AsyncSession) -> None:
    db_session.add_all(
        [
            Node(
                name='node-fr-1',
                region='fr',
                endpoint='198.51.100.20:51820',
                public_key='SERVER_PUBLIC_KEY_FR_1',
                status=NodeStatus.healthy,
                max_sessions=1000,
                active_sessions=10,
            ),
            Node(
                name='node-de-1',
                region='de',
                endpoint='198.51.100.10:51820',
                public_key='SERVER_PUBLIC_KEY_DE_1',
                status=NodeStatus.healthy,
                max_sessions=1000,
                active_sessions=5,
            ),
        ]
    )
    await db_session.commit()

    response = await list_nodes(request=_fake_request(), db=db_session)
    assert len(response['nodes']) == 2
    assert response['nodes'][0].region == 'de'
    assert response['nodes'][1].region == 'fr'


@pytest.mark.asyncio
async def test_assign_node_prefers_region_and_persists_assignment(db_session: AsyncSession) -> None:
    db_session.add_all(
        [
            Node(
                name='node-de-1',
                region='de',
                endpoint='198.51.100.10:51820',
                public_key='SERVER_PUBLIC_KEY_DE_1',
                status=NodeStatus.healthy,
                max_sessions=1000,
                active_sessions=5,
            ),
            Node(
                name='node-fr-1',
                region='fr',
                endpoint='198.51.100.20:51820',
                public_key='SERVER_PUBLIC_KEY_FR_1',
                status=NodeStatus.healthy,
                max_sessions=1000,
                active_sessions=1,
            ),
        ]
    )
    await db_session.commit()

    result = await assign_node(
        payload=AssignmentRequest(device_id='android-test-11', preferred_region='de'),
        request=_fake_request(),
        db=db_session,
    )

    assert result.region == 'de'
    assert result.endpoint == '198.51.100.10:51820'

    assignment_query = await db_session.execute(
        select(NodeAssignment).where(NodeAssignment.id == result.assignment_id)
    )
    assignment = assignment_query.scalar_one()
    assert assignment.external_device_id == 'android-test-11'
    assert assignment.status == AssignmentStatus.issued

    node_query = await db_session.execute(select(Node).where(Node.id == result.node_id))
    node = node_query.scalar_one()
    assert node.active_sessions == 6


@pytest.mark.asyncio
async def test_assign_node_returns_503_without_healthy_nodes(db_session: AsyncSession) -> None:
    db_session.add(
        Node(
            name='node-offline-1',
            region='de',
            endpoint='198.51.100.99:51820',
            public_key='SERVER_PUBLIC_KEY_OFFLINE',
            status=NodeStatus.offline,
            max_sessions=1000,
            active_sessions=0,
        )
    )
    await db_session.commit()

    with pytest.raises(HTTPException) as error_info:
        await assign_node(
            payload=AssignmentRequest(device_id='android-test-12', preferred_region='de'),
            request=_fake_request(),
            db=db_session,
        )

    assert error_info.value.status_code == 503
    assert error_info.value.detail == 'No healthy nodes available'


@pytest.mark.asyncio
async def test_ingest_health_records_sample_and_keeps_healthy(db_session: AsyncSession) -> None:
    node = Node(
        name='node-de-1',
        region='de',
        endpoint='198.51.100.10:51820',
        public_key='SERVER_PUBLIC_KEY_DE_1',
        status=NodeStatus.healthy,
        max_sessions=1000,
        active_sessions=0,
    )
    db_session.add(node)
    await db_session.commit()

    result = await ingest_health(
        payload=HealthCheckRequest(
            node_id=node.id,
            latency_ms=50,
            packet_loss_percent=0,
            load_percent=10,
        ),
        request=_fake_request(),
        db=db_session,
    )

    assert result.node_id == node.id
    assert result.status == 'healthy'

    sample_query = await db_session.execute(
        select(NodeHealthSample).where(NodeHealthSample.node_id == node.id)
    )
    sample = sample_query.scalar_one()
    assert sample.latency_ms == 50
    assert sample.packet_loss_percent == 0


@pytest.mark.asyncio
async def test_ingest_health_marks_node_degraded_on_high_loss(db_session: AsyncSession) -> None:
    node = Node(
        name='node-fr-1',
        region='fr',
        endpoint='198.51.100.20:51820',
        public_key='SERVER_PUBLIC_KEY_FR_1',
        status=NodeStatus.healthy,
        max_sessions=1000,
        active_sessions=0,
    )
    db_session.add(node)
    await db_session.commit()

    result = await ingest_health(
        payload=HealthCheckRequest(
            node_id=node.id,
            latency_ms=100,
            packet_loss_percent=15,
            load_percent=50,
        ),
        request=_fake_request(),
        db=db_session,
    )

    assert result.status == 'degraded'

    node_query = await db_session.execute(select(Node).where(Node.id == node.id))
    updated_node = node_query.scalar_one()
    assert updated_node.status == NodeStatus.degraded


@pytest.mark.asyncio
async def test_ingest_health_returns_404_for_missing_node(db_session: AsyncSession) -> None:
    with pytest.raises(HTTPException) as error_info:
        await ingest_health(
            payload=HealthCheckRequest(
                node_id='nonexistent-node',
                latency_ms=50,
                packet_loss_percent=0,
                load_percent=10,
            ),
            request=_fake_request(),
            db=db_session,
        )

    assert error_info.value.status_code == 404
    assert error_info.value.detail == 'Node not found'


@pytest.mark.asyncio
async def test_assign_node_uses_health_metrics_for_better_selection(db_session: AsyncSession) -> None:
    node1 = Node(
        name='node-de-1',
        region='de',
        endpoint='198.51.100.10:51820',
        public_key='SERVER_PUBLIC_KEY_DE_1',
        status=NodeStatus.healthy,
        max_sessions=1000,
        active_sessions=100,
    )
    node2 = Node(
        name='node-de-2',
        region='de',
        endpoint='198.51.100.11:51820',
        public_key='SERVER_PUBLIC_KEY_DE_2',
        status=NodeStatus.healthy,
        max_sessions=1000,
        active_sessions=50,
    )
    db_session.add_all([node1, node2])
    await db_session.commit()

    sample1 = NodeHealthSample(
        node_id=node1.id,
        latency_ms=5000,
        packet_loss_percent=5,
        load_percent=50,
    )
    sample2 = NodeHealthSample(
        node_id=node2.id,
        latency_ms=100,
        packet_loss_percent=0,
        load_percent=25,
    )
    db_session.add_all([sample1, sample2])
    await db_session.commit()

    result = await assign_node(
        payload=AssignmentRequest(device_id='test-device', preferred_region='de'),
        request=_fake_request(),
        db=db_session,
    )

    assert result.node_id == node2.id
