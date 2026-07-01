import 'package:banking_ui/ui/theme.dart';
import 'package:flutter/material.dart';
import 'package:genui/genui.dart';
import 'package:json_schema_builder/json_schema_builder.dart';

final CatalogItem supportTicketCard = CatalogItem(
  name: 'SupportTicketCard',
  dataSchema: S.object(
    description: 'Raised support ticket with ticket ID, status, SLA, and topic.',
    properties: {
      'ticket_id':    S.string(description: 'Ticket ID'),
      'status':       S.string(description: '"open", "in_progress", "resolved"'),
      'sla':          S.string(description: 'SLA target e.g. "by 3 Jun 2025"'),
      'txn_id':       S.string(description: 'Linked transaction ID if applicable'),
      'description':  S.string(description: 'Complaint description'),
      'topic':        S.string(description: 'Topic label'),
    },
    required: ['ticket_id', 'status'],
  ),
  exampleData: [
    () => '[{"id":"root","component":"SupportTicketCard","ticket_id":"CMP001","status":"open","sla":"by 3 Jun 2025","txn_id":"TXN002","description":"Payment debited but not credited to merchant.","topic":"Failed payment"}]',
  ],
  widgetBuilder: (ctx) {
    final d = ctx.data as Map<String, dynamic>;
    return _SupportTicketWidget(
      ticketId:    d['ticket_id']   as String? ?? '',
      status:      d['status']      as String? ?? 'open',
      sla:         d['sla']         as String? ?? '',
      txnId:       d['txn_id']      as String? ?? '',
      description: d['description'] as String? ?? '',
      topic:       d['topic']       as String? ?? '',
    );
  },
);

class _SupportTicketWidget extends StatelessWidget {
  const _SupportTicketWidget({
    required this.ticketId,
    required this.status,
    required this.sla,
    required this.txnId,
    required this.description,
    required this.topic,
  });
  final String ticketId, status, sla, txnId, description, topic;

  Color get _statusColor {
    switch (status) {
      case 'resolved': return BankingTheme.statusSuccess;
      case 'in_progress': return BankingTheme.statusWarning;
      default: return BankingTheme.brandPrimary;
    }
  }

  Color get _statusBg {
    switch (status) {
      case 'resolved': return const Color(0xFFE6FAF0);
      case 'in_progress': return const Color(0xFFFFF8EC);
      default: return const Color(0xFFEEF3FF);
    }
  }

  String get _statusLabel {
    switch (status) {
      case 'in_progress': return 'In Progress';
      case 'resolved': return 'Resolved';
      default: return 'Open';
    }
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: BankingTheme.surfaceCard,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: BankingTheme.borderSubtle),
      ),
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(ticketId,
                  style: const TextStyle(
                      fontSize: 16, fontWeight: FontWeight.w700,
                      color: BankingTheme.contentPrimary)),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
                decoration: BoxDecoration(
                  color: _statusBg,
                  borderRadius: BorderRadius.circular(999),
                ),
                child: Text(_statusLabel,
                    style: TextStyle(
                        fontSize: 12, fontWeight: FontWeight.w600, color: _statusColor)),
              ),
            ],
          ),
          if (description.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(description,
                style: const TextStyle(
                    fontSize: 14, height: 1.5, color: BankingTheme.contentPrimary)),
          ],
          const SizedBox(height: 12),
          const Divider(color: BankingTheme.surfaceSubtle, height: 1),
          const SizedBox(height: 12),
          if (sla.isNotEmpty) _InfoRow(icon: Icons.schedule_outlined, label: 'Expected resolution: $sla'),
          if (txnId.isNotEmpty) _InfoRow(icon: Icons.receipt_outlined, label: 'Transaction: $txnId'),
          if (topic.isNotEmpty) ...[
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
              decoration: BoxDecoration(
                color: BankingTheme.surfaceSubtle,
                borderRadius: BorderRadius.circular(999),
              ),
              child: Text(topic,
                  style: const TextStyle(
                      fontSize: 12, color: BankingTheme.contentSecondary)),
            ),
          ],
        ],
      ),
    );
  }
}

class _InfoRow extends StatelessWidget {
  const _InfoRow({required this.icon, required this.label});
  final IconData icon;
  final String label;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: Row(
        children: [
          Icon(icon, size: 15, color: BankingTheme.contentSecondary),
          const SizedBox(width: 6),
          Text(label,
              style: const TextStyle(fontSize: 13, color: BankingTheme.contentSecondary)),
        ],
      ),
    );
  }
}
