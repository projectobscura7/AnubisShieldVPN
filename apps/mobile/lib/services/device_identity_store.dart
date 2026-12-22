import 'dart:math';

import 'package:shared_preferences/shared_preferences.dart';

class DeviceIdentityStore {
  static const String _deviceIdKey = 'device_id';

  Future<String> getOrCreateDeviceId({String prefix = 'android'}) async {
    final prefs = await SharedPreferences.getInstance();
    final existing = prefs.getString(_deviceIdKey);
    if (existing != null && existing.isNotEmpty) {
      return existing;
    }

    final random = Random();
    final suffix = List.generate(10, (_) => random.nextInt(10)).join();
    final created = '$prefix-${DateTime.now().millisecondsSinceEpoch}-$suffix';
    await prefs.setString(_deviceIdKey, created);
    return created;
  }
}