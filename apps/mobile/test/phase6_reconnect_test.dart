import 'package:flutter_test/flutter_test.dart';

import 'package:anubis_shield_mobile/services/retry_strategy.dart';
import 'package:anubis_shield_mobile/services/network_quality_monitor.dart';

void main() {
  group('RetryStrategy', () {
    test('calculateDelay respects initial delay on first retry', () {
      final strategy = RetryStrategy(initialDelayMs: 100);
      final delay = strategy.calculateDelay(0);
      expect(delay.inMilliseconds, greaterThanOrEqualTo(100));
      expect(delay.inMilliseconds, lessThan(110)); // 100 + 10% jitter max
    });

    test('calculateDelay increases exponentially', () {
      final strategy = RetryStrategy(
        initialDelayMs: 100,
        backoffMultiplier: 2.0,
        jitterFraction: 0.0, // No jitter for deterministic test
      );
      
      final delay0 = strategy.calculateDelay(0);
      final delay1 = strategy.calculateDelay(1);
      final delay2 = strategy.calculateDelay(2);
      
      expect(delay1.inMilliseconds, greaterThan(delay0.inMilliseconds));
      expect(delay2.inMilliseconds, greaterThan(delay1.inMilliseconds));
      expect(delay1.inMilliseconds, equals(200)); // 100 * 2^1
      expect(delay2.inMilliseconds, equals(400)); // 100 * 2^2
    });

    test('calculateDelay respects maxDelay cap', () {
      final strategy = RetryStrategy(
        initialDelayMs: 100,
        maxDelayMs: 1000,
        backoffMultiplier: 2.0,
        jitterFraction: 0.0,
      );
      
      final delay10 = strategy.calculateDelay(10);
      expect(delay10.inMilliseconds, lessThanOrEqualTo(1000));
    });

    test('calculateDelay includes jitter', () {
      final strategy = RetryStrategy(
        initialDelayMs: 1000,
        maxDelayMs: 10000,
        backoffMultiplier: 2.0,
        jitterFraction: 0.5,
      );
      
      // Run multiple times to check jitter variation
      final delays = List.generate(10, (i) => strategy.calculateDelay(0));
      final min = delays.map((d) => d.inMilliseconds).reduce((a, b) => a < b ? a : b);
      final max = delays.map((d) => d.inMilliseconds).reduce((a, b) => a > b ? a : b);
      
      // Should have variation due to jitter
      expect(min, lessThan(max));
      expect(min, greaterThanOrEqualTo(1000));
      expect(max, lessThanOrEqualTo(1500)); // 1000 + 50% jitter
    });

    test('shouldRetry returns true up to maxAttempts', () {
      final strategy = RetryStrategy(maxAttempts: 3);
      
      expect(strategy.shouldRetry(0), isTrue);
      expect(strategy.shouldRetry(1), isTrue);
      expect(strategy.shouldRetry(2), isTrue);
      expect(strategy.shouldRetry(3), isFalse);
      expect(strategy.shouldRetry(4), isFalse);
    });

    test('predefined strategies have correct configurations', () {
      final defaultStrategy = RetryStrategies.defaultStrategy();
      expect(defaultStrategy.maxAttempts, equals(5));
      expect(defaultStrategy.initialDelayMs, equals(100));
      
      final poorNetwork = RetryStrategies.poorNetworkStrategy();
      expect(poorNetwork.maxAttempts, equals(7));
      expect(poorNetwork.initialDelayMs, equals(200));
      expect(poorNetwork.maxDelayMs, equals(30000));
      
      final stable = RetryStrategies.stableNetworkStrategy();
      expect(stable.maxAttempts, equals(3));
      expect(stable.initialDelayMs, equals(50));
    });
  });

  group('NetworkQualityMetrics', () {
    test('qualityScore calculation is correct', () {
      final metrics = NetworkQualityMetrics(
        latencyMs: 100,
        packetLossPercent: 2,
        loadPercent: 50,
        timestamp: DateTime.now(),
      );
      
      // score = (100/100) + (2*5) + (50/50) = 1 + 10 + 1 = 12
      expect(metrics.qualityScore, equals(12.0));
    });

    test('isPoorQuality detects high latency', () {
      final metrics = NetworkQualityMetrics(
        latencyMs: 600, // > 500ms threshold
        packetLossPercent: 0,
        loadPercent: 0,
        timestamp: DateTime.now(),
      );
      
      expect(metrics.isPoorQuality, isTrue);
    });

    test('isPoorQuality detects high packet loss', () {
      final metrics = NetworkQualityMetrics(
        latencyMs: 0,
        packetLossPercent: 10, // > 5% threshold
        loadPercent: 0,
        timestamp: DateTime.now(),
      );
      
      expect(metrics.isPoorQuality, isTrue);
    });

    test('isPoorQuality detects high load', () {
      final metrics = NetworkQualityMetrics(
        latencyMs: 0,
        packetLossPercent: 0,
        loadPercent: 85, // > 80% threshold
        timestamp: DateTime.now(),
      );
      
      expect(metrics.isPoorQuality, isTrue);
    });

    test('isSevere detects critical conditions', () {
      final metrics = NetworkQualityMetrics(
        latencyMs: 1100, // > 1000ms threshold
        packetLossPercent: 0,
        loadPercent: 0,
        timestamp: DateTime.now(),
      );
      
      expect(metrics.isSevere, isTrue);
    });
  });

  group('NetworkQualityMonitor', () {
    test('addSample maintains window size', () {
      final monitor = NetworkQualityMonitor(windowSize: 5);
      
      for (int i = 0; i < 10; i++) {
        monitor.addSample(
          NetworkQualityMetrics(
            latencyMs: 100,
            packetLossPercent: 0,
            loadPercent: 0,
            timestamp: DateTime.now(),
          ),
        );
      }
      
      expect(monitor.sampleCount, equals(5));
    });

    test('averageQualityScore calculates correctly', () {
      final monitor = NetworkQualityMonitor();
      
      monitor.addSample(NetworkQualityMetrics(
        latencyMs: 100,
        packetLossPercent: 0,
        loadPercent: 0,
        timestamp: DateTime.now(),
      ));
      
      monitor.addSample(NetworkQualityMetrics(
        latencyMs: 200,
        packetLossPercent: 0,
        loadPercent: 0,
        timestamp: DateTime.now(),
      ));
      
      // Scores: (100/100) + 0 + 0 = 1.0, (200/100) + 0 + 0 = 2.0
      // Average: (1.0 + 2.0) / 2 = 1.5
      expect(monitor.averageQualityScore, equals(1.5));
    });

    test('detects quality degradation', () {
      final monitor = NetworkQualityMonitor(degradationThreshold: 0.5);
      var degradationDetected = false;
      
      monitor.addDegradationListener(() {
        degradationDetected = true;
      });
      
      // Add good samples
      monitor.addSample(NetworkQualityMetrics(
        latencyMs: 50,
        packetLossPercent: 0,
        loadPercent: 0,
        timestamp: DateTime.now(),
      ));
      
      expect(degradationDetected, isFalse);
      
      // Add poor samples (should trigger degradation)
      for (int i = 0; i < 5; i++) {
        degradationDetected = false;
        monitor.addSample(NetworkQualityMetrics(
          latencyMs: 800, // High latency
          packetLossPercent: 5,
          loadPercent: 50,
          timestamp: DateTime.now(),
        ));
      }
      
      expect(degradationDetected, isTrue);
    });

    test('reset clears all samples', () {
      final monitor = NetworkQualityMonitor();
      
      monitor.addSample(NetworkQualityMetrics(
        latencyMs: 100,
        packetLossPercent: 0,
        loadPercent: 0,
        timestamp: DateTime.now(),
      ));
      
      expect(monitor.sampleCount, equals(1));
      
      monitor.reset();
      
      expect(monitor.sampleCount, equals(0));
      expect(monitor.latestSample, isNull);
    });

    test('latestSample returns most recent', () {
      final monitor = NetworkQualityMonitor();
      
      final first = NetworkQualityMetrics(
        latencyMs: 100,
        packetLossPercent: 0,
        loadPercent: 0,
        timestamp: DateTime.now(),
      );
      
      final second = NetworkQualityMetrics(
        latencyMs: 200,
        packetLossPercent: 0,
        loadPercent: 0,
        timestamp: DateTime.now().add(Duration(seconds: 1)),
      );
      
      monitor.addSample(first);
      monitor.addSample(second);
      
      expect(monitor.latestSample?.latencyMs, equals(200));
    });
  });
}
