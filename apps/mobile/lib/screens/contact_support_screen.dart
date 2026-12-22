import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../models/support_ticket_summary.dart';
import '../services/api_client.dart';
import '../widgets/app_primitives.dart';

class ContactSupportScreen extends StatefulWidget {
  const ContactSupportScreen({super.key, required this.apiClient});

  final ApiClient apiClient;

  @override
  State<ContactSupportScreen> createState() => _ContactSupportScreenState();
}

class _ContactSupportScreenState extends State<ContactSupportScreen> {
  final _subjectController = TextEditingController();
  final _messageController = TextEditingController();
  List<SupportTicketSummary> _recentTickets = <SupportTicketSummary>[];
  bool _loadingTickets = true;
  bool _submitting = false;

  static const String _supportEmail = 'support@anubisshield.vpn';
  static const String _appVersion = '0.1.0+1';

  @override
  void initState() {
    super.initState();
    _loadRecentTickets();
  }

  @override
  void dispose() {
    _subjectController.dispose();
    _messageController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;

    return Scaffold(
      appBar: AppBar(title: const Text('Contact support')),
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
              Text('Support channels', style: textTheme.headlineMedium),
              const SizedBox(height: 12),
              SectionCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Text('Primary contact', style: textTheme.titleMedium),
                    const SizedBox(height: 4),
                    Text(_supportEmail, style: textTheme.bodyLarge),
                    const SizedBox(height: 10),
                    Text(
                      'Include your user ID, device ID, region, and request ID from Diagnostics for fastest troubleshooting.',
                      style: textTheme.bodyMedium,
                    ),
                    const SizedBox(height: 12),
                    SizedBox(
                      width: double.infinity,
                      child: FilledButton.icon(
                        onPressed: () => _copySupportEmail(context),
                        icon: const Icon(Icons.copy_outlined),
                        label: const Text('Copy support email'),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              SectionCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Text('Create support ticket', style: textTheme.titleMedium),
                    const SizedBox(height: 10),
                    TextField(
                      controller: _subjectController,
                      decoration: const InputDecoration(
                        labelText: 'Subject',
                        hintText: 'Example: VPN disconnects on LTE',
                      ),
                    ),
                    const SizedBox(height: 10),
                    TextField(
                      controller: _messageController,
                      minLines: 4,
                      maxLines: 7,
                      decoration: const InputDecoration(
                        labelText: 'Details',
                        hintText: 'Share steps, region, and what happened.',
                      ),
                    ),
                    const SizedBox(height: 12),
                    SizedBox(
                      width: double.infinity,
                      child: FilledButton.icon(
                        onPressed: _submitting ? null : _submitSupportTicket,
                        icon: _submitting
                            ? const SizedBox(
                                width: 18,
                                height: 18,
                                child: CircularProgressIndicator(strokeWidth: 2),
                              )
                            : const Icon(Icons.send_outlined),
                        label: Text(_submitting ? 'Submitting...' : 'Submit support ticket'),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              SectionCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Text('Recent tickets', style: textTheme.titleMedium),
                    const SizedBox(height: 8),
                    if (_loadingTickets)
                      const Padding(
                        padding: EdgeInsets.symmetric(vertical: 8),
                        child: LinearProgressIndicator(minHeight: 2),
                      )
                    else if (_recentTickets.isEmpty)
                      Text('No tickets submitted yet.', style: textTheme.bodyMedium)
                    else
                      ..._recentTickets.take(5).map((ticket) {
                        return Padding(
                          padding: const EdgeInsets.only(bottom: 8),
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: <Widget>[
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: <Widget>[
                                    Text(ticket.subject, style: textTheme.bodyLarge),
                                    const SizedBox(height: 2),
                                    Text(
                                      [
                                        ticket.category,
                                        if (ticket.appVersion != null) 'v${ticket.appVersion}',
                                        if (ticket.requestId != null) 'req ${ticket.requestId}',
                                      ].join(' • '),
                                      style: textTheme.bodySmall,
                                    ),
                                    Text(
                                      '${ticket.status.toUpperCase()} - ${ticket.createdAt.toLocal()}',
                                      style: textTheme.bodySmall,
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          ),
                        );
                      }),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              const SectionCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    _SupportHint(
                      title: 'Connection issue template',
                      body:
                          'Subject: VPN connection issue\nDetails: time, selected region, tunnel status, and latest error shown in diagnostics.',
                    ),
                    SizedBox(height: 10),
                    _SupportHint(
                      title: 'Expected response',
                      body: 'Operational support target is first response within 24 hours.',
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

  Future<void> _copySupportEmail(BuildContext context) async {
    await Clipboard.setData(const ClipboardData(text: _supportEmail));
    if (!context.mounted) {
      return;
    }
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Support email copied.')),
    );
  }

  Future<void> _submitSupportTicket() async {
    final subject = _subjectController.text.trim();
    final message = _messageController.text.trim();
    if (subject.length < 3 || message.length < 8) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Please provide a clear subject and more details.')),
      );
      return;
    }

    setState(() {
      _submitting = true;
    });

    try {
      final ticketId = await widget.apiClient.submitSupportTicket(
        category: 'connectivity',
        subject: subject,
        message: message,
        appVersion: _appVersion,
      );
      if (!mounted) {
        return;
      }
      _subjectController.clear();
      _messageController.clear();
      await _loadRecentTickets();
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Support ticket submitted: $ticketId')),
      );
    } on ApiRequestException catch (error) {
      if (!mounted) {
        return;
      }
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(error.message)),
      );
    } catch (_) {
      if (!mounted) {
        return;
      }
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Unable to submit support ticket. Try again.')),
      );
    } finally {
      if (!mounted) {
        return;
      }
      setState(() {
        _submitting = false;
      });
    }
  }

  Future<void> _loadRecentTickets() async {
    setState(() {
      _loadingTickets = true;
    });

    try {
      final tickets = await widget.apiClient.listMySupportTickets(limit: 20);
      if (!mounted) {
        return;
      }
      setState(() {
        _recentTickets = tickets;
      });
    } catch (_) {
      if (!mounted) {
        return;
      }
      setState(() {
        _recentTickets = <SupportTicketSummary>[];
      });
    } finally {
      if (!mounted) {
        return;
      }
      setState(() {
        _loadingTickets = false;
      });
    }
  }
}

class _SupportHint extends StatelessWidget {
  const _SupportHint({required this.title, required this.body});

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
