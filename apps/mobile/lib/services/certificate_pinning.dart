import 'package:dio/dio.dart';

import 'certificate_pinning_stub.dart' if (dart.library.io) 'certificate_pinning_io.dart' as impl;

void configureCertificatePinning({
  required Dio dio,
  required Uri baseUri,
  required Set<String> sha256Pins,
}) {
  impl.configureCertificatePinning(
    dio: dio,
    baseUri: baseUri,
    sha256Pins: sha256Pins,
  );
}
