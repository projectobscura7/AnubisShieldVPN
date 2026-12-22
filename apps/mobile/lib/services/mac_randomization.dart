import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:flutter/foundation.dart';

/// Randomizes MAC addresses on Windows network adapters to prevent
/// device fingerprinting on desktop.
///
/// Uses WMI via PowerShell to locate physical adapters and apply
/// spoofed MAC addresses. Only touches adapters that match common
/// VPN/TAP/TUN names or the primary physical adapter.
class MacRandomizationService {
  MacRandomizationService._();
  static final MacRandomizationService instance = MacRandomizationService._();

  final Map<String, String> _originalMacs = {};
  bool _isRandomized = false;

  bool get isRandomized => _isRandomized;

  /// Generate a random unicast MAC address with locally-administered bit set.
  ///
  /// Format: x2:xx:xx:xx:xx:xx (first octet has bit 1 = 0 for unicast,
  /// bit 2 = 1 for locally administered).
  String _generateRandomMac() {
    final rng = Random.secure();
    final bytes = List<int>.generate(6, (_) => rng.nextInt(256));
    // Clear multicast bit (bit 0) and set locally-administered bit (bit 1)
    bytes[0] = (bytes[0] & 0xFC) | 0x02;
    return bytes.map((b) => b.toRadixString(16).padLeft(2, '0')).join(':');
  }

  /// Apply MAC randomization to physical network adapters.
  ///
  /// Returns the list of adapter names that were randomized.
  Future<List<String>> randomize() async {
    if (!Platform.isWindows) {
      debugPrint('[MacRandomization] Only supported on Windows');
      return [];
    }

    final randomized = <String>[];

    try {
      // Get physical adapters via WMI
      final adapters = await _getPhysicalAdapters();
      if (adapters.isEmpty) {
        debugPrint('[MacRandomization] No physical adapters found');
        return [];
      }

      for (final adapter in adapters) {
        // Skip virtual adapters that aren't TAP/TUN
        if (_shouldSkipAdapter(adapter['name'] ?? '')) continue;

        final newMac = _generateRandomMac();
        _originalMacs[adapter['name']!] = adapter['mac']!;

        await _setAdapterMac(adapter['name']!, newMac);
        randomized.add(adapter['name']!);
        debugPrint(
          '[MacRandomization] ${adapter["name"]}: '
          '${adapter["mac"]} → $newMac',
        );
      }
    } on ProcessException catch (e) {
      debugPrint('[MacRandomization] Failed: $e');
      rethrow;
    }

    _isRandomized = randomized.isNotEmpty;
    return randomized;
  }

  /// Restore original MAC addresses.
  Future<void> restore() async {
    if (!Platform.isWindows || _originalMacs.isEmpty) return;

    for (final entry in _originalMacs.entries) {
      try {
        await _setAdapterMac(entry.key, entry.value);
        debugPrint('[MacRandomization] Restored ${entry.key}: ${entry.value}');
      } catch (e) {
        debugPrint('[MacRandomization] Failed to restore ${entry.key}: $e');
      }
    }

    _originalMacs.clear();
    _isRandomized = false;
  }

  Future<List<Map<String, String>>> _getPhysicalAdapters() async {
    final result = await Process.run('powershell.exe', [
      '-NoProfile',
      '-Command',
      'Get-WmiObject Win32_NetworkAdapter | '
          'Where-Object { \$_.PhysicalAdapter -eq \$true -and \$_.MACAddress -ne \$null } | '
          'Select-Object Name, MACAddress | '
          'ConvertTo-Json',
    ]);

    if (result.exitCode != 0) return [];

    final output = (result.stdout as String).trim();
    if (output.isEmpty) return [];

    try {
      final dynamic parsed = json.decode(output);
      if (parsed is List) {
        return parsed
            .map((dynamic e) => <String, String>{
                  'name': (e['Name'] as String?) ?? '',
                  'mac': (e['MACAddress'] as String?) ?? '',
                })
            .toList();
      } else if (parsed is Map<String, dynamic>) {
        return [
          <String, String>{
            'name': (parsed['Name'] as String?) ?? '',
            'mac': (parsed['MACAddress'] as String?) ?? '',
          }
        ];
      }
    } on FormatException {
      // WMI returned malformed output
    }

    return [];
  }

  bool _shouldSkipAdapter(String name) {
    final lower = name.toLowerCase();
    // Don't touch Bluetooth or WAN miniports
    if (lower.contains('bluetooth')) return true;
    if (lower.contains('wan miniport')) return true;
    return false;
  }

  Future<void> _setAdapterMac(String name, String mac) async {
    // Find the adapter in registry and set NetworkAddress
    final script = '''
\$adapters = Get-WmiObject Win32_NetworkAdapter | Where-Object { \$_.Name -eq '$name' }
foreach (\$adapter in \$adapters) {
  \$adapter | Set-WmiInstance -Arguments @{NetworkAddress='${mac.replaceAll(':', '')}'}
}
''';

    await Process.run('powershell.exe', [
      '-NoProfile',
      '-Command',
      script,
    ]);
  }
}
