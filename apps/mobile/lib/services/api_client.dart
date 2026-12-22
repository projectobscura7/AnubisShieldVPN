import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';

import 'certificate_pinning.dart';
import '../models/account_profile.dart';
import '../models/server_node.dart';
import '../models/session_config.dart';
import '../models/support_ticket_summary.dart';

class ApiRequestException implements Exception {
  ApiRequestException({
    required this.message,
    required this.source,
    this.statusCode,
    this.requestId,
    this.errorCode,
  });

  final String message;
  final String source;
  final int? statusCode;
  final String? requestId;
  final String? errorCode;

  @override
  String toString() {
    return message;
  }
}

class ApiClient {
  ApiClient({
    required String baseUrl,
    Set<String> certificatePins = const <String>{},
  })
      : _dio = Dio(
          BaseOptions(
            baseUrl: baseUrl,
            connectTimeout: const Duration(seconds: 5),
            sendTimeout: const Duration(seconds: 5),
            receiveTimeout: const Duration(seconds: 8),
          ),
        ) {
    configureCertificatePinning(
      dio: _dio,
      baseUri: Uri.parse(baseUrl),
      sha256Pins: certificatePins,
    );

    _dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) {
          if (_authToken != null && _authToken!.isNotEmpty && !options.headers.containsKey('Authorization')) {
            options.headers['Authorization'] = 'Bearer $_authToken';
          }
          handler.next(options);
        },
      ),
    );
  }

  final Dio _dio;

  /// Public accessor for the Dio HTTP client (used by telemetry submission).
  Dio get dio => _dio;

  static const int _maxAttempts = 3;
  String? _authToken;
  String? _refreshToken;
  Future<bool>? _refreshInFlight;
  VoidCallback? _onUnauthorized;

  void setAuthToken(String? token) {
    if (token == null || token.isEmpty) {
      _authToken = null;
      return;
    }
    _authToken = token;
  }

  void setRefreshToken(String? token) {
    if (token == null || token.isEmpty) {
      _refreshToken = null;
      return;
    }
    _refreshToken = token;
  }

  void setAuthSession({required String accessToken, String? refreshToken}) {
    setAuthToken(accessToken);
    setRefreshToken(refreshToken);
  }

  String? get authToken => _authToken;
  String? get refreshToken => _refreshToken;

  void setUnauthorizedHandler(VoidCallback? callback) {
    _onUnauthorized = callback;
  }

  Future<String> signUp({
    required String email,
    required String password,
  }) async {
    final response = await _withRetry<Response<Map<String, dynamic>>>(
      () {
        return _dio.post<Map<String, dynamic>>(
          '/v1/auth/sign-up',
          data: <String, dynamic>{
            'email': email,
            'password': password,
          },
        );
      },
    );

    final data = response.data;
    if (data == null || data['access_token'] is! String) {
      throw StateError('Invalid auth response from API');
    }
    final accessToken = data['access_token'] as String;
    final refreshToken = data['refresh_token'] as String?;
    setAuthSession(accessToken: accessToken, refreshToken: refreshToken);
    return accessToken;
  }

  Future<String> signIn({
    required String email,
    required String password,
  }) async {
    final response = await _withRetry<Response<Map<String, dynamic>>>(
      () {
        return _dio.post<Map<String, dynamic>>(
          '/v1/auth/sign-in',
          data: <String, dynamic>{
            'email': email,
            'password': password,
          },
        );
      },
    );

    final data = response.data;
    if (data == null || data['access_token'] is! String) {
      throw StateError('Invalid auth response from API');
    }
    final accessToken = data['access_token'] as String;
    final refreshToken = data['refresh_token'] as String?;
    setAuthSession(accessToken: accessToken, refreshToken: refreshToken);
    return accessToken;
  }

  Future<void> logout() async {
    if (_refreshToken == null || _refreshToken!.isEmpty) {
      setAuthSession(accessToken: '', refreshToken: null);
      return;
    }
    try {
      await _dio.post<Map<String, dynamic>>(
        '/v1/auth/logout',
        data: <String, dynamic>{'refresh_token': _refreshToken},
      );
    } catch (_) {
      // Best-effort logout: local session is cleared even if network call fails.
    } finally {
      _authToken = null;
      _refreshToken = null;
    }
  }

  Future<List<ServerNode>> listNodes() async {
    final response = await _withRetry<Response<Map<String, dynamic>>>(
      () {
        return _dio.get<Map<String, dynamic>>('/v1/nodes');
      },
    );

    final data = response.data;
    if (data == null || data['nodes'] is! List) {
      throw StateError('Invalid node list response from API');
    }

    final rows = (data['nodes'] as List).whereType<Map<String, dynamic>>();
    return rows.map(ServerNode.fromJson).toList();
  }

  Future<AccountProfile> getMe() async {
    final response = await _withRetry<Response<Map<String, dynamic>>>(
      () {
        return _dio.get<Map<String, dynamic>>('/v1/me');
      },
    );

    final data = response.data;
    if (data == null) {
      throw StateError('Invalid account profile response from API');
    }
    return AccountProfile.fromJson(data);
  }

  Future<void> registerDevice({
    required String deviceId,
    required String publicKey,
    required String platform,
  }) async {
    await _withRetry<void>(
      () async {
        await _dio.post(
          '/v1/devices/register',
          data: <String, dynamic>{
            'device_id': deviceId,
            'public_key': publicKey,
            'platform': platform,
          },
        );
      },
    );
  }

  Future<SessionConfig> createSession({
    required String deviceId,
    required String region,
  }) async {
    final response = await _withRetry<Response<Map<String, dynamic>>>(
      () {
        return _dio.post<Map<String, dynamic>>(
          '/v1/sessions',
          data: <String, dynamic>{
            'device_id': deviceId,
            'preferred_region': region,
          },
        );
      },
    );

    final data = response.data;
    if (data == null) {
      throw StateError('Empty session response from API');
    }
    return SessionConfig.fromJson(data);
  }

  Future<SessionConfig> rebindSession({
    required String sessionId,
    String? region,
  }) async {
    final response = await _withRetry<Response<Map<String, dynamic>>>(
      () {
        return _dio.post<Map<String, dynamic>>(
          '/v1/sessions/$sessionId/rebind',
          data: <String, dynamic>{
            'session_id': sessionId,
            if (region != null) 'preferred_region': region,
          },
        );
      },
    );

    final data = response.data;
    if (data == null) {
      throw StateError('Empty rebind response from API');
    }
    return SessionConfig.fromJson(data);
  }

  Future<String> submitSupportTicket({
    required String category,
    required String subject,
    required String message,
    String? deviceId,
    String? sessionId,
    String? requestId,
    String? appVersion,
  }) async {
    final response = await _withRetry<Response<Map<String, dynamic>>>(
      () {
        return _dio.post<Map<String, dynamic>>(
          '/v1/support/tickets',
          data: <String, dynamic>{
            'category': category,
            'subject': subject,
            'message': message,
            if (deviceId != null && deviceId.isNotEmpty) 'device_id': deviceId,
            if (sessionId != null && sessionId.isNotEmpty) 'session_id': sessionId,
            if (requestId != null && requestId.isNotEmpty) 'request_id': requestId,
            if (appVersion != null && appVersion.isNotEmpty) 'app_version': appVersion,
          },
        );
      },
    );

    final data = response.data;
    if (data == null || data['ticket_id'] is! String) {
      throw StateError('Invalid support ticket response from API');
    }
    return data['ticket_id'] as String;
  }

  Future<List<SupportTicketSummary>> listMySupportTickets({
    int limit = 20,
  }) async {
    final response = await _withRetry<Response<List<dynamic>>>(
      () {
        return _dio.get<List<dynamic>>(
          '/v1/support/tickets/me',
          queryParameters: <String, dynamic>{'limit': limit},
        );
      },
    );

    final data = response.data;
    if (data == null) {
      throw StateError('Invalid support ticket list response from API');
    }
    return data
        .whereType<Map<String, dynamic>>()
        .map(SupportTicketSummary.fromJson)
        .toList();
  }

  Future<T> _withRetry<T>(Future<T> Function() operation) async {
    DioException? lastDioError;
    var attemptedRefresh = false;

    for (var attempt = 1; attempt <= _maxAttempts; attempt++) {
      try {
        return await operation();
      } on DioException catch (error) {
        final requestPath = error.requestOptions.path;
        final isAuthPath = requestPath.startsWith('/v1/auth/');
        final status = error.response?.statusCode;

        if (!isAuthPath && status == 401 && !attemptedRefresh) {
          attemptedRefresh = true;
          final refreshed = await _refreshAccessToken();
          if (refreshed) {
            continue;
          }
        }

        lastDioError = error;
        final canRetry = _isTransient(error) && attempt < _maxAttempts;
        if (!canRetry) {
          throw _toApiRequestException(error);
        }
        await Future<void>.delayed(Duration(milliseconds: 200 * attempt));
      }
    }

    if (lastDioError != null) {
      throw _toApiRequestException(lastDioError);
    }
    throw StateError('Request failed without Dio exception');
  }

  Future<bool> _refreshAccessToken() async {
    if (_refreshInFlight != null) {
      return _refreshInFlight!;
    }
    if (_refreshToken == null || _refreshToken!.isEmpty) {
      return false;
    }

    final completer = Completer<bool>();
    _refreshInFlight = completer.future;
    try {
      final response = await _dio.post<Map<String, dynamic>>(
        '/v1/auth/refresh',
        data: <String, dynamic>{'refresh_token': _refreshToken},
      );
      final data = response.data;
      if (data == null || data['access_token'] is! String) {
        completer.complete(false);
      } else {
        setAuthSession(
          accessToken: data['access_token'] as String,
          refreshToken: data['refresh_token'] as String?,
        );
        completer.complete(true);
      }
    } catch (_) {
      _authToken = null;
      _refreshToken = null;
      completer.complete(false);
    } finally {
      _refreshInFlight = null;
    }

    return completer.future;
  }

  bool _isTransient(DioException error) {
    switch (error.type) {
      case DioExceptionType.connectionTimeout:
      case DioExceptionType.sendTimeout:
      case DioExceptionType.receiveTimeout:
      case DioExceptionType.connectionError:
        return true;
      case DioExceptionType.badResponse:
        final status = error.response?.statusCode;
        if (status == null) {
          return false;
        }
        return status == 429 || status >= 500;
      case DioExceptionType.cancel:
      case DioExceptionType.badCertificate:
      case DioExceptionType.unknown:
        return false;
    }
  }

  ApiRequestException _toApiRequestException(DioException error) {
    final statusCode = error.response?.statusCode;
    final responseData = error.response?.data;
    String? requestId;
    String? errorCode;
    String message;

    final headerRequestId = error.response?.headers.value('x-request-id');
    if (headerRequestId != null && headerRequestId.isNotEmpty) {
      requestId = headerRequestId;
    }

    if (responseData is Map<String, dynamic>) {
      final requestIdFromBody = responseData['request_id'];
      if (requestIdFromBody is String && requestIdFromBody.isNotEmpty) {
        requestId = requestIdFromBody;
      }

      final errorData = responseData['error'];
      if (errorData is Map<String, dynamic>) {
        final code = errorData['code'];
        if (code is String && code.isNotEmpty) {
          errorCode = code;
        }
        final bodyMessage = errorData['message'];
        if (bodyMessage is String && bodyMessage.isNotEmpty) {
          message = bodyMessage;
        } else {
          message = _fallbackMessage(error, statusCode);
        }
      } else {
        message = _fallbackMessage(error, statusCode);
      }
    } else {
      message = _fallbackMessage(error, statusCode);
    }

    if (statusCode == 401 && !error.requestOptions.path.startsWith('/v1/auth/')) {
      _authToken = null;
      _refreshToken = null;
      _onUnauthorized?.call();
    }

    return ApiRequestException(
      message: message,
      source: 'api',
      statusCode: statusCode,
      requestId: requestId,
      errorCode: errorCode,
    );
  }

  String _fallbackMessage(DioException error, int? statusCode) {
    switch (error.type) {
      case DioExceptionType.connectionTimeout:
      case DioExceptionType.sendTimeout:
      case DioExceptionType.receiveTimeout:
        return 'The server took too long to respond. Please try again.';
      case DioExceptionType.connectionError:
        return 'Unable to reach the server. Check your internet connection.';
      case DioExceptionType.badResponse:
        if (statusCode == 404) {
          return 'Device not found on server. Please reconnect.';
        }
        if (statusCode == 429) {
          return 'Too many requests. Please wait a moment and retry.';
        }
        if (statusCode == 503) {
          return 'Service temporarily unavailable. Try again shortly.';
        }
        if (statusCode != null && statusCode >= 500) {
          return 'Server error occurred. Please retry in a moment.';
        }
        return 'Request rejected by server. Please verify settings and retry.';
      case DioExceptionType.badCertificate:
        return 'Secure connection validation failed.';
      case DioExceptionType.cancel:
        return 'Request was cancelled.';
      case DioExceptionType.unknown:
        return 'Unexpected network error. Please try again.';
    }
  }
}
