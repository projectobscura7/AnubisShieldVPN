import 'package:flutter/material.dart';

import '../widgets/app_primitives.dart';

class PrivacyPolicyScreen extends StatelessWidget {
  const PrivacyPolicyScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;

    return Scaffold(
      appBar: AppBar(title: const Text('Privacy policy')),
      body: Container(
        decoration: const BoxDecoration(
          gradient: LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: <Color>[Color(0xFF0D1117), Color(0xFF111820)],
          ),
        ),
        child: SafeArea(
          child: ListView(
            padding: const EdgeInsets.all(20),
            children: <Widget>[
              Text('Privacy & data handling', style: textTheme.headlineMedium),
              const SizedBox(height: 12),
              const SectionCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    _PolicyItem(
                      title: 'Data we store',
                      body:
                          'Account identity, registered device identifiers, VPN session metadata, and security audit events required for service operation.',
                    ),
                    SizedBox(height: 10),
                    _PolicyItem(
                      title: 'Data we do not inspect',
                      body:
                          'We do not inspect browsing payload content. Operational telemetry is limited to service quality and reliability signals.',
                    ),
                    SizedBox(height: 10),
                    _PolicyItem(
                      title: 'Retention baseline',
                      body:
                          'Session and operational logs are retained only as needed for reliability, abuse prevention, and security auditing.',
                    ),
                    SizedBox(height: 10),
                    _PolicyItem(
                      title: 'Security controls',
                      body:
                          'Transport protection, certificate pinning, short-lived auth tokens, and device-bound key material are enforced by default.',
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              const StateMessageCard(
                title: 'Policy status',
                message:
                    'This in-app summary is active. The full legal text and regional clauses are maintained in launch operations documentation.',
                icon: Icons.verified_user_outlined,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _PolicyItem extends StatelessWidget {
  const _PolicyItem({required this.title, required this.body});

  final String title;
  final String body;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: <Widget>[
        Text(title, style: textTheme.titleMedium),
        const SizedBox(height: 4),
        Text(body, style: textTheme.bodyMedium),
      ],
    );
  }
}
