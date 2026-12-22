import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'settings_account_screen.dart';
import 'server_selection_screen.dart';
import '../services/desktop_auto_connect.dart';
import '../services/mac_randomization.dart';
import '../state/vpn_controller.dart';
import '../theme/anubis_theme.dart';
import '../widgets/app_primitives.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.onSignOut, this.isDesktop = false});

  final Future<void> Function() onSignOut;
  final bool isDesktop;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  bool _macRandomized = false;
  bool _autoConnectEnabled = false;

  @override
  void initState() {
    super.initState();
    if (widget.isDesktop) {
      _loadDesktopPreferences();
    }
  }

  Future<void> _loadDesktopPreferences() async {
    final autoConnect = await DesktopAutoConnectService.instance.loadPreference();
    if (mounted) {
      setState(() => _autoConnectEnabled = autoConnect);
    }
  }

  Future<void> _toggleMacRandomization() async {
    try {
      if (_macRandomized) {
        await MacRandomizationService.instance.restore();
      } else {
        await MacRandomizationService.instance.randomize();
      }
      setState(() => _macRandomized = !_macRandomized);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('MAC randomization failed: $e')),
        );
      }
    }
  }

  Future<void> _toggleAutoConnect() async {
    if (_autoConnectEnabled) {
      await DesktopAutoConnectService.instance.disable();
    } else {
      await DesktopAutoConnectService.instance.enable();
    }
    setState(() => _autoConnectEnabled = !_autoConnectEnabled);
  }

  @override
  Widget build(BuildContext context) {
    final maxWidth = widget.isDesktop ? 640.0 : double.infinity;

    return Consumer<VpnController>(
      builder: (BuildContext context, VpnController controller, Widget? child) {
        final statusText = switch (controller.status) {
          ConnectionStateStatus.idle => 'Disconnected',
          ConnectionStateStatus.connecting => 'Connecting...',
          ConnectionStateStatus.connected => 'Connected',
          ConnectionStateStatus.error => 'Error',
        };

        final statusColor = switch (controller.status) {
          ConnectionStateStatus.idle => AnubisPalette.slate,
          ConnectionStateStatus.connecting => AnubisPalette.sky,
          ConnectionStateStatus.connected => AnubisPalette.mint,
          ConnectionStateStatus.error => AnubisPalette.ember,
        };

        final List<Widget> content = <Widget>[
          Text('Control Center', style: Theme.of(context).textTheme.headlineMedium),
          const SizedBox(height: 14),
          SectionCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                AnimatedSwitcher(
                  duration: const Duration(milliseconds: 240),
                  child: StatusPill(
                    key: ValueKey<String>(statusText),
                    label: statusText,
                    color: statusColor,
                  ),
                ),
                const SizedBox(height: 14),
                Text(
                  'Region: ${_regionLabel(controller.selectedRegion)}',
                  style: Theme.of(context).textTheme.titleSmall,
                ),
                const SizedBox(height: 8),
                Row(
                  children: <Widget>[
                    Expanded(
                      child: Semantics(
                        button: true,
                        label: 'Open server list',
                        hint: 'Select preferred VPN region',
                        child: OutlinedButton.icon(
                          onPressed: () async {
                            final selected = await Navigator.of(context).push<String>(
                              MaterialPageRoute(
                                builder: (_) => ServerSelectionScreen(
                                  initialRegion: controller.selectedRegion,
                                  apiClient: controller.apiClient,
                                ),
                              ),
                            );
                            if (selected != null) {
                              controller.updateRegion(selected);
                            }
                          },
                          icon: const Icon(Icons.public_outlined),
                          label: const Text('Servers'),
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Semantics(
                        button: true,
                        label: 'Open settings and account',
                        child: OutlinedButton.icon(
                          onPressed: () {
                            Navigator.of(context).push(
                              MaterialPageRoute(
                                builder: (_) => SettingsAccountScreen(
                                  apiClient: controller.apiClient,
                                  onSignOut: widget.onSignOut,
                                ),
                              ),
                            );
                          },
                          icon: const Icon(Icons.tune_outlined),
                          label: const Text('Settings'),
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                DropdownButtonFormField<String>(
                  initialValue: controller.selectedRegion,
                  decoration: const InputDecoration(labelText: 'Preferred region'),
                  items: const <DropdownMenuItem<String>>[
                    DropdownMenuItem(value: 'de', child: Text('Germany')),
                    DropdownMenuItem(value: 'fr', child: Text('France')),
                    DropdownMenuItem(value: 'us', child: Text('United States')),
                    DropdownMenuItem(value: 'gb', child: Text('United Kingdom')),
                    DropdownMenuItem(value: 'ca', child: Text('Canada')),
                    DropdownMenuItem(value: 'jp', child: Text('Japan')),
                    DropdownMenuItem(value: 'nl', child: Text('Netherlands')),
                    DropdownMenuItem(value: 'sg', child: Text('Singapore')),
                    DropdownMenuItem(value: 'au', child: Text('Australia')),
                  ],
                  onChanged: (String? value) {
                    if (value != null) {
                      controller.updateRegion(value);
                    }
                  },
                ),
                const SizedBox(height: 16),
                SizedBox(
                  width: double.infinity,
                  child: Semantics(
                    button: true,
                    label: controller.status == ConnectionStateStatus.connected
                        ? 'Disconnect secure tunnel'
                        : 'Connect secure tunnel',
                    child: FilledButton(
                      onPressed: controller.status == ConnectionStateStatus.connecting
                          ? null
                          : () {
                              if (controller.status == ConnectionStateStatus.connected) {
                                controller.disconnect();
                              } else {
                                controller.connect();
                              }
                            },
                      child: AnimatedSwitcher(
                        duration: const Duration(milliseconds: 200),
                        child: Text(
                          key: ValueKey<String>(controller.status.name),
                          controller.status == ConnectionStateStatus.connected
                              ? 'Disconnect Secure Tunnel'
                              : 'Connect Secure Tunnel',
                        ),
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ];

        // Desktop Shield section
        if (widget.isDesktop) {
          content.addAll(<Widget>[
            const SizedBox(height: 14),
            SectionCard(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  Text('Desktop Shield', style: Theme.of(context).textTheme.titleMedium),
                  const SizedBox(height: 12),
                  SwitchListTile(
                    title: const Text('MAC Randomization'),
                    subtitle: Text(
                      _macRandomized
                          ? 'MAC addresses are randomized'
                          : 'Randomize MAC to prevent device fingerprinting',
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                    value: _macRandomized,
                    onChanged: (_) => _toggleMacRandomization(),
                    secondary: Icon(
                      Icons.devices_other_outlined,
                      color: _macRandomized ? AnubisPalette.mint : AnubisPalette.slate,
                    ),
                  ),
                  const Divider(height: 1),
                  SwitchListTile(
                    title: const Text('Auto-Connect on Startup'),
                    subtitle: Text(
                      _autoConnectEnabled
                          ? 'App starts with Windows and auto-connects'
                          : 'Manually connect each session',
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                    value: _autoConnectEnabled,
                    onChanged: (_) => _toggleAutoConnect(),
                    secondary: Icon(
                      Icons.power_settings_new_outlined,
                      color: _autoConnectEnabled ? AnubisPalette.mint : AnubisPalette.slate,
                    ),
                  ),
                ],
              ),
            ),
          ]);
        }

        if (controller.currentSession != null) {
          content.addAll(<Widget>[
            const SizedBox(height: 14),
            _InfoCard(
              title: 'Session Endpoint',
              value: controller.currentSession!.endpoint,
              icon: Icons.hub_outlined,
            ),
          ]);
        }

        if (controller.lastError != null) {
          content.addAll(<Widget>[
            const SizedBox(height: 14),
            _InfoCard(
              title: 'Latest Error',
              value: controller.lastError!,
              icon: Icons.warning_amber_rounded,
              accent: Theme.of(context).colorScheme.error,
            ),
          ]);
        }

        content.addAll(<Widget>[
          const SizedBox(height: 14),
          SectionCard(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Text('Diagnostics', style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 10),
                KeyValueRow(label: 'Device ID', value: controller.generatedDeviceId),
                KeyValueRow(label: 'Tunnel mode', value: controller.tunnelMode),
                KeyValueRow(label: 'Tunnel active', value: controller.tunnelActive ? 'yes' : 'no'),
                KeyValueRow(label: 'Tunnel endpoint', value: controller.tunnelEndpoint),
                KeyValueRow(label: 'Error source', value: controller.lastErrorSource ?? 'n/a'),
                KeyValueRow(label: 'Error code', value: controller.lastErrorCode ?? 'n/a'),
                KeyValueRow(
                  label: 'Status code',
                  value: controller.lastErrorStatusCode?.toString() ?? 'n/a',
                ),
                KeyValueRow(label: 'Request ID', value: controller.lastRequestId ?? 'n/a'),
              ],
            ),
          ),
        ]);

        return Scaffold(
          body: Container(
            decoration: const BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: <Color>[Color(0xFF0D1117), Color(0xFF111820)],
              ),
            ),
            child: SafeArea(
              child: Center(
                child: SizedBox(
                  width: maxWidth,
                  child: ListView(
                    padding: const EdgeInsets.all(20),
                    children: content,
                  ),
                ),
              ),
            ),
          ),
        );
      },
    );
  }
}

class _InfoCard extends StatelessWidget {
  const _InfoCard({
    required this.title,
    required this.value,
    required this.icon,
    this.accent = AnubisPalette.sky,
  });

  final String title;
  final String value;
  final IconData icon;
  final Color accent;

  @override
  Widget build(BuildContext context) {
    return StateMessageCard(
      title: title,
      message: value,
      icon: icon,
      accent: accent,
    );
  }
}

String _regionLabel(String code) {
  return switch (code) {
    'de' => 'Germany',
    'fr' => 'France',
    'us' => 'United States',
    'gb' => 'United Kingdom',
    'ca' => 'Canada',
    'jp' => 'Japan',
    'nl' => 'Netherlands',
    'sg' => 'Singapore',
    'au' => 'Australia',
    _ => code.toUpperCase(),
  };
}
