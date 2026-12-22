import 'package:flutter/foundation.dart';

import 'api_client.dart';
import 'network_quality_monitor.dart';

/// Represents a node's quality score from control-plane
class NodeQualityScore {
  NodeQualityScore({
    required this.nodeId,
    required this.name,
    required this.region,
    required this.endpoint,
    required this.avgLatencyMs,
    required this.avgPacketLossPercent,
    required this.avgLoadPercent,
    required this.qualityScore,
    required this.sampleCount,
  });

  final String nodeId;
  final String name;
  final String region;
  final String endpoint;
  final int avgLatencyMs;
  final int avgPacketLossPercent;
  final int avgLoadPercent;
  final double qualityScore;
  final int sampleCount;

  static NodeQualityScore fromJson(Map<String, dynamic> json) {
    return NodeQualityScore(
      nodeId: json['node_id'] as String,
      name: json['name'] as String,
      region: json['region'] as String,
      endpoint: json['endpoint'] as String,
      avgLatencyMs: json['avg_latency_ms'] as int,
      avgPacketLossPercent: json['avg_packet_loss_percent'] as int,
      avgLoadPercent: json['avg_load_percent'] as int,
      qualityScore: (json['quality_score'] as num).toDouble(),
      sampleCount: json['sample_count'] as int,
    );
  }

  @override
  String toString() =>
      'NodeQualityScore(name=$name, region=$region, score=${qualityScore.toStringAsFixed(2)}, samples=$sampleCount)';
}

/// Telemetry client for submitting network metrics and fetching quality scores.
/// Enables smart rebind decisions based on real-world node performance data.
class TelemetryClient {
  TelemetryClient({
    required this.apiClient,
  });

  final ApiClient apiClient;

  /// Submit network quality metrics for a session to the API.
  /// These metrics are forwarded to control-plane and used for quality scoring.
  ///
  /// Returns true if submission succeeded, false if failed (but does not throw).
  Future<bool> submitMetrics({
    required String sessionId,
    required String nodeId,
    required NetworkQualityMetrics metrics,
  }) async {
    try {
      final response = await apiClient.dio.post(
        '/v1/telemetry/metrics',
        data: {
          'session_id': sessionId,
          'node_id': nodeId,
          'latency_ms': metrics.latencyMs,
          'packet_loss_percent': metrics.packetLossPercent,
          'load_percent': metrics.loadPercent,
          'timestamp': metrics.timestamp.toIso8601String(),
        },
      );

      if (response.statusCode == 200) {
        if (kDebugMode) {
          debugPrint('[TelemetryClient] Metrics submitted: session=$sessionId, node=$nodeId');
        }
        return true;
      }
    } catch (e) {
      if (kDebugMode) {
        debugPrint('[TelemetryClient] Failed to submit metrics: $e');
      }
    }
    return false;
  }

  /// Fetch quality scores for all available nodes (or by region).
  /// Used by mobile client to identify best node for rebind.
  ///
  /// Returns list of nodes sorted by quality score (best first).
  /// Throws if API call fails.
  Future<List<NodeQualityScore>> fetchNodeQualityScores({String? region}) async {
    try {
      final response = await apiClient.dio.get(
        '/v1/telemetry/nodes/quality',
        queryParameters: {
          if (region != null) 'region': region,
        },
      );

      final data = response.data as Map<String, dynamic>;
      final scores = data['node_quality_scores'] as List? ?? [];
      final nodes = scores
          .cast<Map<String, dynamic>>()
          .map(NodeQualityScore.fromJson)
          .toList();

      // Sort by quality score (ascending = best first)
      nodes.sort((a, b) => a.qualityScore.compareTo(b.qualityScore));

      if (kDebugMode) {
        debugPrint('[TelemetryClient] Fetched ${nodes.length} node quality scores');
        if (nodes.isNotEmpty) {
          debugPrint('  - Best node: ${nodes.first}');
        }
      }

      return nodes;
    } catch (e) {
      if (kDebugMode) {
        debugPrint('[TelemetryClient] Failed to fetch quality scores: $e');
      }
      rethrow;
    }
  }

  /// Find best alternative node for rebind based on quality scores.
  ///
  /// Returns the best node from the region (or globally if region not found).
  /// Filters out nodes with poor quality scores.
  /// Returns null if no suitable nodes found.
  Future<NodeQualityScore?> findBestRebindNode({
    required String currentNodeId,
    String? preferredRegion,
  }) async {
    try {
      // First try preferred region
      var candidates = await fetchNodeQualityScores(region: preferredRegion);
      
      // If no candidates or only current node, fetch all regions
      if (candidates.isEmpty || (candidates.length == 1 && candidates[0].nodeId == currentNodeId)) {
        candidates = await fetchNodeQualityScores();
      }

      // Filter: exclude current node and nodes with poor scores (> 5.0)
      final suitable = candidates
          .where((n) => n.nodeId != currentNodeId && n.qualityScore <= 5.0)
          .toList();

      if (suitable.isEmpty) {
        if (kDebugMode) {
          debugPrint('[TelemetryClient] No suitable nodes for rebind found');
        }
        return null;
      }

      final best = suitable.first;
      if (kDebugMode) {
        debugPrint('[TelemetryClient] Best rebind node: $best');
      }

      return best;
    } catch (e) {
      if (kDebugMode) {
        debugPrint('[TelemetryClient] Error finding best rebind node: $e');
      }
      return null;
    }
  }
}
