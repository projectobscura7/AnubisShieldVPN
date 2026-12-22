import 'dart:async';
import 'package:flutter/foundation.dart';

import 'api_client.dart';
import 'network_quality_monitor.dart';
import 'retry_strategy.dart';
import 'telemetry_client.dart';

/// Reason for session rebind operation
enum RebindReason {
  /// User-initiated rebind to switch regions
  userRequested,

  /// High latency detected (> 500ms)
  highLatency,

  /// High packet loss detected (> 5%)
  highPacketLoss,

  /// Session resource overload (> 80%)
  highLoad,

  /// Critical condition detected (latency > 1000ms or loss > 10%)
  critical,

  /// Endpoint quality degraded below threshold
  qualityDegraded,

  /// Node became unhealthy or unreachable
  nodeUnhealthy,

  /// Automatic recovery after failed rebind attempt
  retryAfterFailure,
}

/// Extension to describe rebind reason
extension RebindReasonDescription on RebindReason {
  String describe() {
    switch (this) {
      case RebindReason.userRequested:
        return 'user_requested';
      case RebindReason.highLatency:
        return 'high_latency';
      case RebindReason.highPacketLoss:
        return 'high_packet_loss';
      case RebindReason.highLoad:
        return 'high_load';
      case RebindReason.critical:
        return 'critical';
      case RebindReason.qualityDegraded:
        return 'quality_degraded';
      case RebindReason.nodeUnhealthy:
        return 'node_unhealthy';
      case RebindReason.retryAfterFailure:
        return 'retry_after_failure';
    }
  }
}

/// Orchestrates smart session rebind decisions based on network quality.
///
/// Monitors network metrics, detects degradation, and automatically rebinds
/// to better-performing nodes when connection quality suffers.
class SessionRebindManager {
  SessionRebindManager({
    required this.sessionId,
    required this.deviceId,
    required this.currentNodeId,
    required this.currentRegion,
    required this.apiClient,
    required this.telemetryClient,
    this.retryStrategy,
    this.qualityMonitor,
  }) {
    retryStrategy ??= RetryStrategies.defaultStrategy();
    qualityMonitor ??= NetworkQualityMonitor();
    
    // Monitor quality degradation and trigger rebind
    qualityMonitor?.addDegradationListener(_onQualityDegraded);
  }

  final String sessionId;
  final String deviceId;
  final String currentNodeId;
  final String currentRegion;
  final ApiClient apiClient;
  final TelemetryClient telemetryClient;

  RetryStrategy? retryStrategy;
  NetworkQualityMonitor? qualityMonitor;

  /// Current rebind attempt count
  int _rebindAttempts = 0;

  /// Callbacks triggered on successful rebind
  final List<Function(SessionRebindManager)> _rebindCallbacks = [];

  /// Callbacks triggered on rebind failure
  final List<Function(SessionRebindManager, Exception)> _failureCallbacks = [];

  /// Track if rebind is in progress
  bool _rebindInProgress = false;

  /// Add quality metrics and trigger rebind if thresholds exceeded
  Future<void> trackQualityMetrics(NetworkQualityMetrics metrics) async {
    qualityMonitor?.addSample(metrics);

    // Submit metrics to API (fire-and-forget)
    unawaited(
      telemetryClient.submitMetrics(
        sessionId: sessionId,
        nodeId: currentNodeId,
        metrics: metrics,
      ),
    );

    if (kDebugMode) {
      debugPrint('[SessionRebindManager] Quality tracked: $metrics');
    }

    // Check for immediate rebind triggers
    if (metrics.isSevere) {
      await _triggerRebind(
        reason: RebindReason.critical,
        metrics: metrics,
      );
    } else if (metrics.isPoorQuality && _rebindAttempts == 0) {
      // Only trigger automatic rebind if no recent attempts
      await _triggerRebind(
        reason: _selectRebindReason(metrics),
        metrics: metrics,
      );
    }
  }

  /// Manually trigger session rebind to switch regions or nodes
  Future<void> rebindToRegion(String targetRegion) async {
    await _performRebind(
      reason: RebindReason.userRequested,
      targetRegion: targetRegion,
    );
  }

  /// Internal: perform the actual rebind operation
  Future<void> _triggerRebind({
    required RebindReason reason,
    NetworkQualityMetrics? metrics,
    String? targetRegion,
  }) async {
    if (_rebindInProgress) {
      if (kDebugMode) {
        debugPrint('[SessionRebindManager] Rebind already in progress, skipping');
      }
      return;
    }

    await _performRebind(
      reason: reason,
      targetRegion: targetRegion,
    );
  }

  /// Execute rebind with retries
  Future<void> _performRebind({
    required RebindReason reason,
    String? targetRegion,
  }) async {
    _rebindInProgress = true;
    _rebindAttempts = 0;

    try {
      final region = targetRegion ?? currentRegion;
      if (kDebugMode) {
        debugPrint(
            '[SessionRebindManager] Starting rebind: reason=${reason.describe()}, region=$region');
      }

      while (retryStrategy?.shouldRetry(_rebindAttempts) ?? false) {
        try {
          // Fetch best alternative node
          final bestNode = await telemetryClient.findBestRebindNode(
            currentNodeId: currentNodeId,
            preferredRegion: region,
          );

          if (bestNode == null) {
            if (kDebugMode) {
              debugPrint('[SessionRebindManager] No suitable nodes found for rebind');
            }
            // Try without region preference
            await apiClient.rebindSession(sessionId: sessionId);
          } else {
            // Prefer specific region if available
            await apiClient.rebindSession(
              sessionId: sessionId,
              region: bestNode.region,
            );
          }

          // Rebind succeeded
          _rebindAttempts = 0;
          _rebindInProgress = false;
          qualityMonitor?.reset(); // Reset quality baseline after rebind
          _notifyRebindSuccess();

          if (kDebugMode) {
            debugPrint(
                '[SessionRebindManager] Rebind successful: reason=${reason.describe()}');
          }
          return;
        } catch (e) {
          _rebindAttempts++;

          if (retryStrategy?.shouldRetry(_rebindAttempts) ?? false) {
            final delay = retryStrategy!.calculateDelay(_rebindAttempts - 1);
            if (kDebugMode) {
              debugPrint(
                  '[SessionRebindManager] Rebind attempt $_rebindAttempts failed: $e, retrying after ${delay.inMilliseconds}ms');
            }
            await Future.delayed(delay);
          } else {
            if (kDebugMode) {
              debugPrint(
                  '[SessionRebindManager] Rebind failed after ${_rebindAttempts} attempts: $e');
            }
            _rebindInProgress = false;
            _notifyRebindFailure(e as Exception);
            rethrow;
          }
        }
      }
    } catch (e) {
      _rebindInProgress = false;
      _notifyRebindFailure(e as Exception);
      if (kDebugMode) {
        debugPrint('[SessionRebindManager] Rebind operation failed: $e');
      }
    }
  }

  /// Select rebind reason based on metrics
  RebindReason _selectRebindReason(NetworkQualityMetrics metrics) {
    if (metrics.latencyMs > 500) {
      return RebindReason.highLatency;
    } else if (metrics.packetLossPercent > 5) {
      return RebindReason.highPacketLoss;
    } else if (metrics.loadPercent > 80) {
      return RebindReason.highLoad;
    }
    return RebindReason.qualityDegraded;
  }

  /// Callback when quality degrades significantly
  void _onQualityDegraded() {
    if (kDebugMode) {
      debugPrint('[SessionRebindManager] Quality degradation detected');
    }
    // Could trigger automatic rebind here if desired
  }

  /// Register callback for successful rebind
  void onRebindSuccess(Function(SessionRebindManager) callback) {
    _rebindCallbacks.add(callback);
  }

  /// Register callback for rebind failure
  void onRebindFailure(Function(SessionRebindManager, Exception) callback) {
    _failureCallbacks.add(callback);
  }

  /// Notify all success listeners
  void _notifyRebindSuccess() {
    for (final callback in _rebindCallbacks) {
      try {
        callback(this);
      } catch (e) {
        if (kDebugMode) {
          debugPrint('[SessionRebindManager] Error in success callback: $e');
        }
      }
    }
  }

  /// Notify all failure listeners
  void _notifyRebindFailure(Exception error) {
    for (final callback in _failureCallbacks) {
      try {
        callback(this, error);
      } catch (e) {
        if (kDebugMode) {
          debugPrint('[SessionRebindManager] Error in failure callback: $e');
        }
      }
    }
  }

  /// Cleanup resources
  void dispose() {
    qualityMonitor?.reset();
    _rebindCallbacks.clear();
    _failureCallbacks.clear();
  }

  /// Get diagnostic summary
  String summarize() {
    return 'SessionRebindManager('
        'session=$sessionId, '
        'node=$currentNodeId, '
        'region=$currentRegion, '
        'rebindAttempts=$_rebindAttempts, '
        'inProgress=$_rebindInProgress, '
        'quality=${qualityMonitor?.summarize()}'
        ')';
  }
}
