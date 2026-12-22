import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:dio/dio.dart';
import 'package:dio/io.dart';

void configureCertificatePinning({
  required Dio dio,
  required Uri baseUri,
  required Set<String> sha256Pins,
}) {
  if (baseUri.scheme.toLowerCase() != 'https') {
    return;
  }
  if (sha256Pins.isEmpty) {
    return;
  }

  final normalizedPins = sha256Pins.map(_normalizePin).whereType<String>().toSet();
  if (normalizedPins.isEmpty) {
    return;
  }

  dio.httpClientAdapter = IOHttpClientAdapter(
    createHttpClient: () => HttpClient(),
    validateCertificate: (X509Certificate? cert, String host, int port) {
      if (cert == null) {
        return false;
      }

      if (baseUri.host.toLowerCase() != host.toLowerCase()) {
        return false;
      }

      final fingerprint = _sha256FingerprintFromPem(cert.pem);
      if (fingerprint == null) {
        return false;
      }

      return normalizedPins.contains(fingerprint);
    },
  );
}

String? _sha256FingerprintFromPem(String pem) {
  final pemBody = pem
      .replaceAll('-----BEGIN CERTIFICATE-----', '')
      .replaceAll('-----END CERTIFICATE-----', '')
      .replaceAll(RegExp(r'\s+'), '');

  if (pemBody.isEmpty) {
    return null;
  }

  try {
    final der = base64.decode(pemBody);
    final digest = sha256.convert(der);
    return base64.encode(digest.bytes);
  } catch (_) {
    return null;
  }
}

String? _normalizePin(String value) {
  final trimmed = value.trim();
  if (trimmed.isEmpty) {
    return null;
  }
  if (trimmed.startsWith('sha256/')) {
    return trimmed.substring('sha256/'.length);
  }
  return trimmed;
}
