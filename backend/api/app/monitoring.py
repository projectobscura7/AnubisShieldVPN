"""
Crash and Performance Monitoring Infrastructure
Sentry integration for crash reporting, custom metrics for app performance
"""

import logging
from datetime import datetime, timezone
from typing import Optional, Any

from prometheus_client import Counter, Gauge, Histogram

logger = logging.getLogger("anubis.monitoring")

_onboarding_step_counter = Counter(
    "anubis_onboarding_step_total",
    "Count of onboarding funnel step outcomes",
    ["step", "result"],
)

_first_connection_ttv_seconds = Histogram(
    "anubis_onboarding_first_connection_ttv_seconds",
    "Time-to-value from account creation to first successful VPN connection",
    buckets=(5, 10, 20, 30, 60, 120, 300, 600, 900, 1800),
)

_support_ticket_status_gauge = Gauge(
    "anubis_support_tickets_status_total",
    "Current count of support tickets by status",
    ["status"],
)

_support_ticket_events_total = Counter(
    "anubis_support_tickets_events_total",
    "Support ticket lifecycle events",
    ["action", "result"],
)

_support_ticket_resolution_seconds = Histogram(
    "anubis_support_tickets_resolution_seconds",
    "Time from support ticket creation to resolution",
    buckets=(60, 300, 900, 1800, 3600, 14400, 43200, 86400, 172800),
)

_auth_events_total = Counter(
    "auth_events_total",
    "Authentication events by action and result",
    ["action", "result"],
)

_beta_invites_redeemed_total = Counter(
    "beta_invites_redeemed_total",
    "Number of beta invite codes successfully redeemed",
    ["wave"],
)

_database_connection_pool_active = Gauge(
    "database_connection_pool_active",
    "Number of database connections currently checked out from the pool",
)


def record_onboarding_step(step: str, result: str) -> None:
    """Record an onboarding funnel event in logs and Prometheus."""
    _onboarding_step_counter.labels(step=step, result=result).inc()
    logger.info("onboarding_step step=%s result=%s", step, result)


def record_first_connection_ttv_seconds(duration_seconds: float) -> None:
    """Record time-to-first-connection histogram sample."""
    _first_connection_ttv_seconds.observe(max(0.0, duration_seconds))


def set_support_ticket_status_counts(*, open_count: int, triaged_count: int, resolved_count: int) -> None:
    _support_ticket_status_gauge.labels(status="open").set(max(0, open_count))
    _support_ticket_status_gauge.labels(status="triaged").set(max(0, triaged_count))
    _support_ticket_status_gauge.labels(status="resolved").set(max(0, resolved_count))


def record_support_ticket_event(action: str, result: str = "success") -> None:
    _support_ticket_events_total.labels(action=action, result=result).inc()


def record_support_ticket_resolution_seconds(duration_seconds: float) -> None:
    _support_ticket_resolution_seconds.observe(max(0.0, duration_seconds))


def record_auth_event(action: str, result: str) -> None:
    """Record an authentication event (sign_in, sign_up, refresh, logout)."""
    _auth_events_total.labels(action=action, result=result).inc()


def record_beta_invite_redeemed(wave: int) -> None:
    """Record a successfully redeemed beta invite code."""
    _beta_invites_redeemed_total.labels(wave=str(wave)).inc()


def update_db_pool_active(count: int) -> None:
    """Update the active database connection pool gauge."""
    _database_connection_pool_active.set(max(0, count))


class CrashMetrics:
    """Track app crashes with context and stack traces."""
    
    @staticmethod
    def capture_exception(
        exception: Exception,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        context: Optional[dict[str, Any]] = None,
        tags: Optional[dict[str, str]] = None,
    ) -> str:
        """
        Capture exception to Sentry for monitoring.
        
        Args:
            exception: The exception instance
            user_id: User identifier for grouping
            session_id: VPN session ID for context
            context: Additional context (device, OS version, app version)
            tags: Categorization tags (severity, feature_name)
        
        Returns:
            Event ID from Sentry for user reporting
        """
        # Stub: Integration with Sentry
        # sentry_sdk.capture_exception(exception, contexts={"context": context})
        
        event_id = f"crash-{datetime.now(timezone.utc).timestamp()}"
        
        tags = tags or {}
        log_context = {
            "event_id": event_id,
            "user_id": user_id,
            "session_id": session_id,
            "tags": tags,
            **(context or {}),
        }
        
        logger.error(
            "crash_captured error_type=%s exception_msg=%s event_id=%s user_id=%s session_id=%s tags=%s",
            type(exception).__name__,
            str(exception),
            event_id,
            user_id,
            session_id,
            tags,
            extra=log_context,
        )
        
        return event_id


class PerformanceMetrics:
    """Track app performance: battery, memory, CPU, network."""
    
    @staticmethod
    def record_battery_sample(
        level_percent: int,
        temp_celsius: Optional[float] = None,
        session_duration_seconds: int = 0,
        is_charging: bool = False,
    ) -> None:
        """
        Record battery status sample.
        
        Args:
            level_percent: Battery percentage (0-100)
            temp_celsius: Battery temperature if available
            session_duration_seconds: How long VPN has been active
            is_charging: Whether device is charging
        """
        logger.info(
            "battery_sample level=%d%% temp=%s charging=%s vpn_duration=%ds",
            level_percent,
            f"{temp_celsius}C" if temp_celsius else "n/a",
            is_charging,
            session_duration_seconds,
        )
    
    @staticmethod
    def record_memory_usage(
        rss_mb: int,
        native_heap_mb: int,
        dart_heap_mb: int,
        gc_pause_ms: Optional[int] = None,
    ) -> None:
        """
        Record memory footprint sample.
        
        Args:
            rss_mb: Resident set size in MB
            native_heap_mb: Native heap usage (JNI, platform channels)
            dart_heap_mb: Dart VM heap usage
            gc_pause_ms: GC pause time if applicable
        """
        total_mb = rss_mb
        logger.info(
            "memory_sample rss=%dMB native_heap=%dMB dart_heap=%dMB gc_pause=%sms",
            rss_mb,
            native_heap_mb,
            dart_heap_mb,
            gc_pause_ms or "n/a",
        )
    
    @staticmethod
    def record_cpu_usage(
        user_percent: float,
        system_percent: float,
        threads_count: int,
    ) -> None:
        """
        Record CPU usage sample.
        
        Args:
            user_percent: CPU time in user space (0-100)
            system_percent: CPU time in kernel space (0-100)
            threads_count: Active thread count
        """
        total = user_percent + system_percent
        logger.info(
            "cpu_sample user=%.1f%% system=%.1f%% total=%.1f%% threads=%d",
            user_percent,
            system_percent,
            total,
            threads_count,
        )
    
    @staticmethod
    def record_network_overhead(
        bytes_through_vpn: int,
        bytes_overhead: int,
        packets_through_vpn: int,
        packets_dropped: int,
    ) -> None:
        """
        Record network overhead (encryption, fragmentation, etc).
        
        Args:
            bytes_through_vpn: Bytes transmitted through VPN
            bytes_overhead: Overhead bytes (headers, encryption)
            packets_through_vpn: Packets transmitted
            packets_dropped: Dropped packets
        """
        overhead_percent = (bytes_overhead / max(bytes_through_vpn, 1)) * 100
        drop_rate = (packets_dropped / max(packets_through_vpn, 1)) * 100
        
        logger.info(
            "network_overhead bytes=%d overhead=%d (%.1f%%) packets=%d dropped=%d (%.2f%% rate)",
            bytes_through_vpn,
            bytes_overhead,
            overhead_percent,
            packets_through_vpn,
            packets_dropped,
            drop_rate,
        )
    
    @staticmethod
    def record_connection_latency(
        initial_handshake_ms: int,
        rtt_ms: int,
        packet_loss_percent: float,
    ) -> None:
        """
        Record connection quality metrics.
        
        Args:
            initial_handshake_ms: Time to establish WireGuard tunnel
            rtt_ms: Round-trip time to VPN endpoint
            packet_loss_percent: Percentage of packets lost
        """
        logger.info(
            "connection_latency handshake=%dms rtt=%dms loss=%.2f%%",
            initial_handshake_ms,
            rtt_ms,
            packet_loss_percent,
        )


class SessionLifecycleMetrics:
    """Track VPN session events for user behavior analysis."""
    
    @staticmethod
    def record_session_started(
        session_id: str,
        user_id: str,
        country: str,
        app_version: str,
        os_version: str,
        device_model: str,
    ) -> None:
        """Record session start event."""
        logger.info(
            "session_started session_id=%s user_id=%s country=%s app=%s os=%s device=%s",
            session_id,
            user_id,
            country,
            app_version,
            os_version,
            device_model,
        )
    
    @staticmethod
    def record_session_ended(
        session_id: str,
        user_id: str,
        duration_seconds: int,
        bytes_transferred: int,
        disconnect_reason: str,  # "user", "network_error", "timeout", "crash"
    ) -> None:
        """Record session end event."""
        logger.info(
            "session_ended session_id=%s user_id=%s duration=%ds bytes=%d reason=%s",
            session_id,
            user_id,
            duration_seconds,
            bytes_transferred,
            disconnect_reason,
        )
    
    @staticmethod
    def record_connection_failure(
        session_id: str,
        user_id: str,
        failure_reason: str,  # "timeout", "auth_rejected", "node_unreachable"
        error_code: int,
        retry_attempt: int,
    ) -> None:
        """Record connection failure with retry context."""
        logger.warning(
            "connection_failure session_id=%s user_id=%s reason=%s error_code=%d retry_attempt=%d",
            session_id,
            user_id,
            failure_reason,
            error_code,
            retry_attempt,
        )


class FeatureFlagMetrics:
    """Track feature flag performance and adoption."""
    
    @staticmethod
    def record_feature_flag_evaluation(
        feature_name: str,
        user_id: str,
        enabled: bool,
        variant: Optional[str] = None,
        evaluation_time_ms: float = 0,
    ) -> None:
        """
        Record feature flag evaluation for tracking adoption.
        
        Args:
            feature_name: Name of feature (e.g., "aggressive_rebind")
            user_id: User being evaluated
            enabled: Whether feature is enabled for this user
            variant: A/B test variant if applicable
            evaluation_time_ms: Time to evaluate flag
        """
        logger.debug(
            "feature_flag_eval feature=%s user_id=%s enabled=%s variant=%s eval_time=%.1fms",
            feature_name,
            user_id,
            enabled,
            variant or "control",
            evaluation_time_ms,
        )


class FunnelMetrics:
    """Track user funnel: signup → connection → retention."""
    
    @staticmethod
    def record_signup_started(user_id: str, platform: str) -> None:
        """Signup flow initiated."""
        logger.info("funnel_signup_started user_id=%s platform=%s", user_id, platform)
    
    @staticmethod
    def record_signup_completed(user_id: str, plan_code: str, duration_seconds: int) -> None:
        """Signup flow completed."""
        logger.info(
            "funnel_signup_completed user_id=%s plan=%s duration=%ds",
            user_id,
            plan_code,
            duration_seconds,
        )
    
    @staticmethod
    def record_first_connection(user_id: str, session_id: str, success: bool) -> None:
        """First VPN connection attempt."""
        logger.info(
            "funnel_first_connection user_id=%s session_id=%s success=%s",
            user_id,
            session_id,
            success,
        )
    
    @staticmethod
    def record_retention_check(user_id: str, days_active: int) -> None:
        """Track day-N retention (D1, D7, D30)."""
        logger.info("funnel_retention_check user_id=%s days_active=%d", user_id, days_active)


class CohortAnalysis:
    """Segment users by signup date for cohort analysis."""
    
    @staticmethod
    def record_user_properties(
        user_id: str,
        signup_date: datetime,
        country: str,
        platform: str,
        source: str,  # "organic", "paid_ads", "referral", "beta_invite"
    ) -> None:
        """
        Store user properties for cohort segmentation.
        
        Args:
            user_id: Unique user identifier
            signup_date: When user registered
            country: User's country (GeoIP)
            platform: "android", "ios"
            source: User acquisition source
        """
        logger.info(
            "user_properties user_id=%s signup_date=%s country=%s platform=%s source=%s",
            user_id,
            signup_date.isoformat(),
            country,
            platform,
            source,
        )


# Monitoring Alerts Thresholds

MONITORING_THRESHOLDS = {
    # Crashes
    "crash_free_rate_warning": 0.98,  # Alert if < 98%
    "crash_free_rate_critical": 0.95,  # Alert if < 95%
    
    # Performance
    "battery_drain_8h_warning_percent": 8,  # Alert if > 8% drain per 8 hours
    "battery_drain_8h_critical_percent": 15,
    "memory_peak_warning_mb": 200,
    "memory_peak_critical_mb": 300,
    "cpu_peak_warning_percent": 35,
    "cpu_peak_critical_percent": 50,
    
    # Network
    "network_overhead_warning_percent": 15,
    "network_overhead_critical_percent": 25,
    "packet_loss_warning_percent": 2,
    "packet_loss_critical_percent": 5,
    
    # Connection
    "latency_p95_warning_ms": 150,
    "latency_p95_critical_ms": 300,
    "connection_success_warning_rate": 0.98,
    "connection_success_critical_rate": 0.95,
    
    # Retention
    "d1_retention_warning_rate": 0.40,  # Alert if < 40% return on day 1
    "d7_retention_warning_rate": 0.20,  # Alert if < 20% return on day 7
    "d30_retention_warning_rate": 0.10,  # Alert if < 10% return on day 30
}
