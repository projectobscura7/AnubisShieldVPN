import 'package:flutter/foundation.dart';

/// Real-time network quality metrics collected from the session.
/// Used for smart rebind decisions and network degradation detection.
class NetworkQualityMetrics {
  NetworkQualityMetrics({
    required this.latencyMs,
    required this.packetLossPercent,
    required this.loadPercent,
    required this.timestamp,
  });

  /// Round-trip latency to VPN endpoint in milliseconds
  final int latencyMs;

  /// Detected packet loss percentage (0-100)
  final int packetLossPercent;

  /// Session resource utilization percentage (0-100)
  final int loadPercent;

  /// When this sample was collected
  final DateTime timestamp;

  /// Quality score (0 = excellent, higher = degraded)
  /// Formula: (latency/100) + (packetLoss*5) + (load/50)
  /// Used to compare against node quality scores
  double get qualityScore {
    return (latencyMs / 100.0) + (packetLossPercent * 5.0) + (loadPercent / 50.0);
  }

  /// Whether this sample indicates poor network quality (trigger rebind)
  bool get isPoorQuality {
    // Thresholds for rebind trigger:
    // - High latency: > 500ms
    // - High packet loss: > 5%
    // - High load: > 80%
    return latencyMs > 500 || packetLossPercent > 5 || loadPercent > 80;
  }

  /// Whether this sample indicates severe quality (needs immediate rebind)
  bool get isSevere {
    return latencyMs > 1000 || packetLossPercent > 10 || loadPercent > 95;
  }

  Map<String, dynamic> toJson() => {
        'latency_ms': latencyMs,
        'packet_loss_percent': packetLossPercent,
        'load_percent': loadPercent,
        'timestamp': timestamp.toIso8601String(),
      };

  @override
  String toString() =>
      'NetworkQualityMetrics(latency=$latencyMs ms, loss=$packetLossPercent%, load=$loadPercent%, quality=${qualityScore.toStringAsFixed(2)})';
}

/// Tracks network quality over time and detects degradation patterns.
/// Maintains a sliding window of recent metrics for trend analysis.
class NetworkQualityMonitor {
  NetworkQualityMonitor({
    this.windowSize = 20,
    this.degradationThreshold = 0.5, // Quality score increase threshold
  });

  /// Number of recent samples to maintain
  final int windowSize;

  /// Quality score increase to trigger degradation alert
  final double degradationThreshold;

  /// Recent samples (newest first)
  final List<NetworkQualityMetrics> _samples = [];

  /// Listeners for quality degradation events
  final List<VoidCallback> _degradationListeners = [];

  /// Last known quality score for degradation detection
  double? _lastAverageScore;

  /// Add a new network quality sample.
  /// Returns true if degradation detected after adding sample.
  bool addSample(NetworkQualityMetrics sample) {
    _samples.insert(0, sample);

    // Maintain window size
    if (_samples.length > windowSize) {
      _samples.removeLast();
    }

    final degraded = _checkDegradation();
    if (degraded) {
      _notifyDegradation();
    }

    if (kDebugMode) {
      debugPrint('[NetworkQualityMonitor] Sample added: $sample');
      if (_samples.length > 1) {
        debugPrint('  - Average quality: ${averageQualityScore.toStringAsFixed(2)}');
        debugPrint('  - Trend: ${_describeTrend()}');
      }
    }

    return degraded;
  }

  /// Get average quality score from recent samples
  double get averageQualityScore {
    if (_samples.isEmpty) return 0.0;
    final sum = _samples.fold<double>(0.0, (sum, s) => sum + s.qualityScore);
    return sum / _samples.length;
  }

  /// Get average latency from recent samples
  int get averageLatencyMs {
    if (_samples.isEmpty) return 0;
    final sum = _samples.fold<int>(0, (sum, s) => sum + s.latencyMs);
    return (sum / _samples.length).toInt();
  }

  /// Get maximum packet loss in recent samples
  int get maxPacketLossPercent {
    if (_samples.isEmpty) return 0;
    return _samples.map((s) => s.packetLossPercent).reduce((a, b) => a > b ? a : b);
  }

  /// Get latest sample, or null if no samples
  NetworkQualityMetrics? get latestSample => _samples.isNotEmpty ? _samples.first : null;

  /// Get sample count
  int get sampleCount => _samples.length;

  /// Clear all samples
  void reset() {
    _samples.clear();
    _lastAverageScore = null;
  }

  /// Register a listener for quality degradation events
  void addDegradationListener(VoidCallback listener) {
    _degradationListeners.add(listener);
  }

  /// Unregister a listener
  void removeDegradationListener(VoidCallback listener) {
    _degradationListeners.remove(listener);
  }

  /// Check if quality has degraded since last sample
  bool _checkDegradation() {
    if (_samples.length < 2) {
      _lastAverageScore = averageQualityScore;
      return false;
    }

    final currentAverage = averageQualityScore;
    if (_lastAverageScore == null) {
      _lastAverageScore = currentAverage;
      return false;
    }

    final scoreDelta = currentAverage - _lastAverageScore!;
    _lastAverageScore = currentAverage;

    return scoreDelta > degradationThreshold;
  }

  /// Notify all listeners of degradation
  void _notifyDegradation() {
    for (final listener in _degradationListeners) {
      listener.call();
    }
  }

  /// Describe quality trend (improving/stable/degrading)
  String _describeTrend() {
    if (_samples.length < 2) return 'insufficient_data';

    final current = _samples[0].qualityScore;
    final previous = _samples[1].qualityScore;
    final delta = current - previous;

    if (delta < -0.1) return 'improving';
    if (delta > 0.1) return 'degrading';
    return 'stable';
  }

  /// Generate summary for logging
  String summarize() {
    if (_samples.isEmpty) return 'NetworkQualityMonitor(empty)';
    return 'NetworkQualityMonitor(samples=$sampleCount, avgLatency=$averageLatencyMs ms, avgScore=${averageQualityScore.toStringAsFixed(2)}, latest=$latestSample)';
  }
}
