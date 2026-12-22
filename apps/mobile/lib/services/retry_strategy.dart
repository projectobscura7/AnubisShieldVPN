import 'dart:math';
import 'package:flutter/foundation.dart';

/// Exponential backoff strategy with jitter for network retries.
/// Implements adaptive retry behavior for unreliable networks (mobile VPN).
class RetryStrategy {
  RetryStrategy({
    this.maxAttempts = 5,
    this.initialDelayMs = 100,
    this.maxDelayMs = 10000,
    this.backoffMultiplier = 2.0,
    this.jitterFraction = 0.1,
  });

  /// Maximum number of retry attempts (total attempts = maxAttempts + 1)
  final int maxAttempts;

  /// Initial retry delay in milliseconds
  final int initialDelayMs;

  /// Maximum retry delay in milliseconds (cap to prevent excessive waits)
  final int maxDelayMs;

  /// Exponential backoff multiplier (delay *= multiplier after each attempt)
  final double backoffMultiplier;

  /// Jitter fraction: delay += delay * random(0, jitterFraction)
  /// Prevents thundering herd during mass reconnects
  final double jitterFraction;

  /// Calculate retry delay for a given attempt number (0-indexed).
  ///
  /// Formula: min(initialDelay * (multiplier ^ attempt) * (1 + jitter), maxDelay)
  /// Example with defaults:
  /// - Attempt 0 (1st retry): ~100ms
  /// - Attempt 1 (2nd retry): ~200ms
  /// - Attempt 2 (3rd retry): ~400ms
  /// - Attempt 3 (4th retry): ~800ms
  /// - Attempt 4 (5th retry): ~1600ms
  Duration calculateDelay(int attemptIndex) {
    if (attemptIndex < 0) {
      return Duration.zero;
    }

    // Calculate exponential backoff
    final exponentialDelay = (initialDelayMs * pow(backoffMultiplier, attemptIndex)).toInt();

    // Cap at max delay
    final cappedDelay = exponentialDelay > maxDelayMs ? maxDelayMs : exponentialDelay;

    // Add jitter to prevent synchronized reconnects
    final jitterRange = (cappedDelay * jitterFraction).toInt();
    final jitter = Random().nextInt(jitterRange);
    final finalDelay = cappedDelay + jitter;

    if (kDebugMode) {
      debugPrint(
          '[RetryStrategy] Attempt $attemptIndex: exponential=${exponentialDelay}ms, capped=${cappedDelay}ms, jitter=+${jitter}ms, total=${finalDelay}ms');
    }

    return Duration(milliseconds: finalDelay);
  }

  /// Whether a given attempt index should be retried.
  bool shouldRetry(int attemptIndex) => attemptIndex < maxAttempts;

  /// Summarize retry configuration for logging
  String describe() =>
      'RetryStrategy(maxAttempts=$maxAttempts, initial=$initialDelayMs ms, max=$maxDelayMs ms, multiplier=$backoffMultiplier, jitter=$jitterFraction)';
}

/// Predefined retry strategies for different network scenarios
class RetryStrategies {
  /// Default strategy: balanced for most networks (5 attempts, 100ms-10s backoff)
  static RetryStrategy defaultStrategy() => RetryStrategy();

  /// Aggressive strategy: for poor/mobile networks (7 attempts, 200ms-30s backoff)
  static RetryStrategy poorNetworkStrategy() => RetryStrategy(
        maxAttempts: 7,
        initialDelayMs: 200,
        maxDelayMs: 30000,
        backoffMultiplier: 2.0,
        jitterFraction: 0.2,
      );

  /// Conservative strategy: for premium/stable networks (3 attempts, 50ms-5s backoff)
  static RetryStrategy stableNetworkStrategy() => RetryStrategy(
        maxAttempts: 3,
        initialDelayMs: 50,
        maxDelayMs: 5000,
        backoffMultiplier: 2.0,
        jitterFraction: 0.05,
      );
}
