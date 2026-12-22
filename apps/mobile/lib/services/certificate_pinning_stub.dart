import 'package:dio/dio.dart';

void configureCertificatePinning({
  required Dio dio,
  required Uri baseUri,
  required Set<String> sha256Pins,
}) {
  // No-op for platforms without dart:io support.
}
