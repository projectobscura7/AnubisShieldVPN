import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../models/account_profile.dart';
import '../services/api_client.dart';
import 'contact_support_screen.dart';
import 'privacy_policy_screen.dart';
import '../theme/anubis_theme.dart';
import '../widgets/app_primitives.dart';

const _autoConnectKey = 'pref_auto_connect';
const _cellularGuardKey = 'pref_cellular_guard';
const _notificationsKey = 'pref_notifications';

class SettingsAccountScreen extends StatefulWidget {
  const SettingsAccountScreen({
    super.key,
    required this.apiClient,
    required this.onSignOut,
  });

  final ApiClient apiClient;
  final Future<void> Function() onSignOut;

  @override
  State<SettingsAccountScreen> createState() => _SettingsAccountScreenState();
}

class _SettingsAccountScreenState extends State<SettingsAccountScreen> {
  bool _loading = true;
  bool _autoConnect = false;
  bool _cellularGuard = true;
  bool _notifications = true;
  AccountProfile? _profile;
  String? _profileError;

  @override
  void initState() {
    super.initState();
    _loadPreferences();
  }

  Future<void> _loadPreferences() async {
    final prefs = await SharedPreferences.getInstance();
    if (!mounted) {
      return;
    }

    setState(() {
      _autoConnect = prefs.getBool(_autoConnectKey) ?? false;
      _cellularGuard = prefs.getBool(_cellularGuardKey) ?? true;
      _notifications = prefs.getBool(_notificationsKey) ?? true;
    });

    await _loadAccountProfile();
    if (!mounted) {
      return;
    }
    setState(() {
      _loading = false;
    });
  }

  Future<void> _loadAccountProfile() async {
    try {
      final profile = await widget.apiClient.getMe();
      if (!mounted) {
        return;
      }
      setState(() {
        _profile = profile;
        _profileError = null;
      });
    } on ApiRequestException catch (error) {
      if (!mounted) {
        return;
      }
      setState(() {
        _profileError = error.message;
      });
    } catch (_) {
      if (!mounted) {
        return;
      }
      setState(() {
        _profileError = 'Unable to load account details.';
      });
    }
  }

  Future<void> _setPreference(String key, bool value) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(key, value);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Settings & Account')),
      body: Container(
        decoration: const BoxDecoration(
          gradient: LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: <Color>[Color(0xFF0D1117), Color(0xFF111820)],
          ),
        ),
        child: SafeArea(
          child: _loading
              ? const Center(child: CircularProgressIndicator())
              : ListView(
                  padding: const EdgeInsets.all(20),
                  children: <Widget>[
                    Text('Account', style: Theme.of(context).textTheme.headlineMedium),
                    const SizedBox(height: 12),
                    SectionCard(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: <Widget>[
                          Text(_profile == null ? 'Account user' : _profile!.email, style: Theme.of(context).textTheme.titleMedium),
                          const SizedBox(height: 3),
                          Text(
                            _profile == null ? (_profileError ?? 'Account data unavailable') : 'User ID: ${_profile!.userId}',
                            style: Theme.of(context).textTheme.bodyMedium,
                          ),
                          const SizedBox(height: 10),
                          StatusPill(
                            label: _profile == null
                                ? 'Status: Unknown'
                                : (_profile!.isActive ? 'Status: Active' : 'Status: Inactive'),
                            color: _profile != null && _profile!.isActive ? AnubisPalette.mint : AnubisPalette.sky,
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 10),
                    SizedBox(
                      width: double.infinity,
                      child: Semantics(
                        button: true,
                        label: 'Sign out of account',
                        child: OutlinedButton.icon(
                          onPressed: () async {
                            final navigator = Navigator.of(context);
                            await widget.onSignOut();
                            if (!mounted) {
                              return;
                            }
                            navigator.pop();
                          },
                          icon: const Icon(Icons.logout),
                          label: const Text('Sign out'),
                        ),
                      ),
                    ),
                    const SizedBox(height: 14),
                    Text('Preferences', style: Theme.of(context).textTheme.titleLarge),
                    const SizedBox(height: 8),
                    SectionCard(
                      child: Column(
                        children: <Widget>[
                          Semantics(
                            label: 'Auto connect on startup',
                            toggled: _autoConnect,
                            child: SwitchListTile(
                              contentPadding: EdgeInsets.zero,
                              title: const Text('Auto-connect on startup'),
                              subtitle: const Text('Immediately reconnect to your preferred region.'),
                              value: _autoConnect,
                              onChanged: (bool value) {
                                setState(() {
                                  _autoConnect = value;
                                });
                                _setPreference(_autoConnectKey, value);
                              },
                            ),
                          ),
                          const Divider(height: 1),
                          Semantics(
                            label: 'Cellular network guard',
                            toggled: _cellularGuard,
                            child: SwitchListTile(
                              contentPadding: EdgeInsets.zero,
                              title: const Text('Cellular network guard'),
                              subtitle: const Text('Keep tunnel protection while switching networks.'),
                              value: _cellularGuard,
                              onChanged: (bool value) {
                                setState(() {
                                  _cellularGuard = value;
                                });
                                _setPreference(_cellularGuardKey, value);
                              },
                            ),
                          ),
                          const Divider(height: 1),
                          Semantics(
                            label: 'Operational notifications',
                            toggled: _notifications,
                            child: SwitchListTile(
                              contentPadding: EdgeInsets.zero,
                              title: const Text('Operational notifications'),
                              subtitle: const Text('Important service and tunnel alerts.'),
                              value: _notifications,
                              onChanged: (bool value) {
                                setState(() {
                                  _notifications = value;
                                });
                                _setPreference(_notificationsKey, value);
                              },
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 14),
                    Text('Support', style: Theme.of(context).textTheme.titleLarge),
                    const SizedBox(height: 8),
                    SectionCard(
                      child: Column(
                        children: <Widget>[
                          ListTile(
                            contentPadding: EdgeInsets.zero,
                            leading: const Icon(Icons.policy_outlined),
                            title: const Text('Privacy policy'),
                            subtitle: const Text('Review data collection and retention policy.'),
                            trailing: const Icon(Icons.chevron_right),
                            minVerticalPadding: 10,
                            onTap: () {
                              Navigator.of(context).push(
                                MaterialPageRoute<void>(
                                  builder: (_) => const PrivacyPolicyScreen(),
                                ),
                              );
                            },
                          ),
                          const Divider(height: 1),
                          ListTile(
                            contentPadding: EdgeInsets.zero,
                            leading: const Icon(Icons.help_outline),
                            title: const Text('Contact support'),
                            subtitle: const Text('Open secure support channel for tunnel issues.'),
                            trailing: const Icon(Icons.chevron_right),
                            minVerticalPadding: 10,
                            onTap: () {
                              Navigator.of(context).push(
                                MaterialPageRoute<void>(
                                  builder: (_) => ContactSupportScreen(apiClient: widget.apiClient),
                                ),
                              );
                            },
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
        ),
      ),
    );
  }
}