import 'package:flutter/material.dart';

import '../models/server_node.dart';
import '../services/api_client.dart';
import '../theme/anubis_theme.dart';
import '../widgets/app_primitives.dart';
import '../widgets/state_views.dart';

enum ServerListStatus { loading, ready, empty, error }

class ServerSelectionScreen extends StatefulWidget {
  const ServerSelectionScreen({
    required this.initialRegion,
    required this.apiClient,
    super.key,
  });

  final String initialRegion;
  final ApiClient apiClient;

  @override
  State<ServerSelectionScreen> createState() => _ServerSelectionScreenState();
}

class _ServerSelectionScreenState extends State<ServerSelectionScreen> {
  ServerListStatus _status = ServerListStatus.loading;
  List<_ServerCardModel> _servers = <_ServerCardModel>[];

  @override
  void initState() {
    super.initState();
    _loadServers();
  }

  Future<void> _loadServers() async {
    setState(() {
      _status = ServerListStatus.loading;
    });

    await Future<void>.delayed(const Duration(milliseconds: 450));
    if (!mounted) {
      return;
    }

    try {
      final nodes = await widget.apiClient.listNodes();
      final rows = nodes.map(_ServerCardModel.fromNode).toList();

      setState(() {
        _servers = rows;
        _status = rows.isEmpty ? ServerListStatus.empty : ServerListStatus.ready;
      });
    } catch (_) {
      setState(() {
        _status = ServerListStatus.error;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Server Selection')),
      body: Container(
        decoration: const BoxDecoration(
          gradient: LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: <Color>[Color(0xFF0D1117), Color(0xFF111820)],
          ),
        ),
        child: SafeArea(
          child: RefreshIndicator(
            onRefresh: _loadServers,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.all(20),
              children: <Widget>[
                Text('Choose your route', style: Theme.of(context).textTheme.headlineMedium),
                const SizedBox(height: 8),
                Text(
                  'Pick a preferred region. Auto-assignment still balances health and capacity.',
                  style: Theme.of(context).textTheme.bodyLarge,
                ),
                const SizedBox(height: 14),
                AnimatedSwitcher(
                  duration: const Duration(milliseconds: 240),
                  child: KeyedSubtree(
                    key: ValueKey<ServerListStatus>(_status),
                    child: _buildContent(context),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildContent(BuildContext context) {
    switch (_status) {
      case ServerListStatus.loading:
        return const LoadingStateView(
          title: 'Loading server inventory',
          message: 'Fetching regional availability and health snapshot...',
        );
      case ServerListStatus.empty:
        return EmptyStateView(
          title: 'No servers available',
          message: 'No healthy nodes are currently available for selection.',
          actionLabel: 'Try again',
          onAction: _loadServers,
        );
      case ServerListStatus.error:
        return ErrorStateView(
          title: 'Unable to load servers',
          message: 'Connection to server inventory failed. Please retry.',
          actionLabel: 'Retry',
          onAction: _loadServers,
        );
      case ServerListStatus.ready:
        return Column(
          children: _servers.map((server) {
            final selected = server.region == widget.initialRegion;
            return Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: _ServerCard(
                model: server,
                selected: selected,
                onPressed: () => Navigator.of(context).pop(server.region),
              ),
            );
          }).toList(),
        );
    }
  }
}

class _ServerCard extends StatelessWidget {
  const _ServerCard({
    required this.model,
    required this.selected,
    required this.onPressed,
  });

  final _ServerCardModel model;
  final bool selected;
  final VoidCallback onPressed;

  static final Map<String, Color> _regionColors = {
    'de': const Color(0xFF00E5A0), // mint green
    'fr': const Color(0xFF448AFF), // blue
    'us': const Color(0xFFE53935), // red
    'gb': const Color(0xFF7C4DFF), // deep purple
    'ca': const Color(0xFFFF6D00), // orange
    'jp': const Color(0xFFFF1744), // pink red
    'nl': const Color(0xFF00B0FF), // light blue
    'sg': const Color(0xFFFFEA00), // yellow
    'au': const Color(0xFF1DE9B6), // teal
  };

  Color _accent() {
    final color = _regionColors[model.region] ?? AnubisPalette.sky;
    return selected ? color : color.withValues(alpha: 0.85);
  }

  @override
  Widget build(BuildContext context) {
    final accent = _accent();

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AnubisPalette.darkCard,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(
          color: selected ? accent : AnubisPalette.darkBorder,
          width: selected ? 1.8 : 1,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Row(
            children: <Widget>[
              Container(
                width: 32,
                height: 32,
                decoration: BoxDecoration(
                  color: accent.withValues(alpha: 0.15),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Center(
                  child: Text(
                    model.region.toUpperCase(),
                    style: TextStyle(
                      color: accent,
                      fontWeight: FontWeight.w800,
                      fontSize: 11,
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Text(model.city, style: Theme.of(context).textTheme.titleMedium),
              ),
              if (selected)
                StatusPill(label: 'Connected', color: accent),
            ],
          ),
          const SizedBox(height: 4),
          Text(model.provider, style: Theme.of(context).textTheme.bodyMedium),
          const SizedBox(height: 12),
          Row(
            children: <Widget>[
              _Metric(
                label: 'Latency',
                value: '${model.latencyMs} ms',
                accent: accent,
              ),
              const SizedBox(width: 10),
              _Metric(
                label: 'Load',
                value: '${model.loadPercent}%',
                accent: accent,
              ),
            ],
          ),
          const SizedBox(height: 12),
          SizedBox(
            width: double.infinity,
            child: Semantics(
              button: true,
              label: selected
                  ? 'Selected server ${model.city}'
                  : 'Select server ${model.city}',
              child: FilledButton(
                onPressed: onPressed,
                style: FilledButton.styleFrom(
                  backgroundColor: accent,
                  foregroundColor: _textColorFor(accent),
                ),
                child: Text(selected ? 'Connected' : 'Select Region'),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Color _textColorFor(Color bg) {
    return bg.computeLuminance() > 0.5 ? Colors.black : Colors.white;
  }
}

class _Metric extends StatelessWidget {
  const _Metric({required this.label, required this.value, required this.accent});

  final String label;
  final String value;
  final Color accent;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
        decoration: BoxDecoration(
          color: accent.withValues(alpha: 0.08),
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: accent.withValues(alpha: 0.25)),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            Text(label, style: Theme.of(context).textTheme.bodySmall?.copyWith(color: AnubisPalette.textMuted)),
            const SizedBox(height: 2),
            Text(value, style: Theme.of(context).textTheme.titleSmall?.copyWith(color: accent)),
          ],
        ),
      ),
    );
  }
}

class _ServerCardModel {
  const _ServerCardModel({
    required this.region,
    required this.city,
    required this.provider,
    this.latencyMs = 0,
    this.loadPercent = 0,
  });

  final String region;
  final String city;
  final String provider;
  final int latencyMs;
  final int loadPercent;

  factory _ServerCardModel.fromNode(ServerNode node) {
    final usage = node.maxSessions == 0 ? 0 : ((node.activeSessions / node.maxSessions) * 100).round();
    final normalizedUsage = usage.clamp(0, 100);

    return _ServerCardModel(
      region: node.region,
      city: node.name,
      provider: node.endpoint,
      latencyMs: 15 + (node.activeSessions * 7),
      loadPercent: normalizedUsage,
    );
  }
}