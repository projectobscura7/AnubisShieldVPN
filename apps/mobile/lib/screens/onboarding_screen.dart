import 'package:flutter/material.dart';

import '../theme/anubis_theme.dart';

class OnboardingScreen extends StatelessWidget {
  const OnboardingScreen({super.key, required this.onContinue});

  final VoidCallback onContinue;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return Scaffold(
      body: Container(
        decoration: const BoxDecoration(
          gradient: LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: <Color>[Color(0xFF0D1117), Color(0xFF111820)],
          ),
        ),
        child: Stack(
          children: <Widget>[
            Positioned(
              top: -70,
              right: -30,
              child: Container(
                width: 220,
                height: 220,
                decoration: const BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: LinearGradient(
                    colors: <Color>[Color(0x402D7FF9), Color(0x2025B9E2)],
                  ),
                ),
              ),
            ),
            Positioned(
              bottom: -100,
              left: -40,
              child: Container(
                width: 260,
                height: 260,
                decoration: const BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: LinearGradient(
                    colors: <Color>[Color(0x4025B9E2), Color(0x2033C58B)],
                  ),
                ),
              ),
            ),
            SafeArea(
              child: ListView(
                padding: const EdgeInsets.all(24),
                children: <Widget>[
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                    decoration: BoxDecoration(
                      color: const Color(0xFF1C2129),
                      borderRadius: BorderRadius.circular(999),
                      border: Border.all(color: AnubisPalette.mist),
                    ),
                    child: Semantics(
                      label: 'AnubisShield VPN brand header',
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: <Widget>[
                          Icon(Icons.shield_moon_outlined, size: 16),
                          SizedBox(width: 8),
                          Text('AnubisShield VPN'),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 32),
                  Text('Stay hidden. Stay fast.', style: theme.textTheme.headlineLarge),
                  const SizedBox(height: 12),
                  Text(
                    'Private access tuned for unstable networks and difficult environments.',
                    style: theme.textTheme.bodyLarge,
                  ),
                  const SizedBox(height: 26),
                  const _Feature(
                    icon: Icons.flash_on_outlined,
                    title: 'Fast reconnect',
                    text: 'Adaptive reconnect behavior with minimal friction.',
                  ),
                  const _Feature(
                    icon: Icons.route_outlined,
                    title: 'Smart routing',
                    text: 'Region-aware assignment with resilient fallback pathing.',
                  ),
                  const _Feature(
                    icon: Icons.lock_outline,
                    title: 'Private by default',
                    text: 'Your local tunnel state and keys remain on device.',
                  ),
                  const SizedBox(height: 20),
                  SizedBox(
                    width: double.infinity,
                    child: Semantics(
                      button: true,
                      label: 'Enter command center button',
                      hint: 'Continues to sign in and account setup',
                      child: FilledButton(
                        onPressed: onContinue,
                        child: const Text('Enter Command Center'),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Feature extends StatelessWidget {
  const _Feature({
    required this.icon,
    required this.title,
    required this.text,
  });

  final IconData icon;
  final String title;

  final String text;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        decoration: BoxDecoration(
          color: const Color(0xFF1C2129).withValues(alpha: 0.95),
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: AnubisPalette.mist),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            Container(
              width: 28,
              height: 28,
              decoration: BoxDecoration(
                color: AnubisPalette.sky.withValues(alpha: 0.1),
                borderRadius: BorderRadius.circular(9),
              ),
              child: Icon(icon, size: 18, color: AnubisPalette.sky),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  Text(title, style: theme.textTheme.titleMedium),
                  const SizedBox(height: 2),
                  Text(text, style: theme.textTheme.bodyMedium),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
