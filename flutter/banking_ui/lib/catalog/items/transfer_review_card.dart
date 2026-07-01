import 'package:banking_ui/ui/theme.dart';
import 'package:flutter/material.dart';
import 'package:genui/genui.dart';
import 'package:json_schema_builder/json_schema_builder.dart';

final CatalogItem transferReviewCard = CatalogItem(
  name: 'TransferReviewCard',
  dataSchema: S.object(
    description: 'Read-only transfer summary: From / To / Amount / Type / Reason.',
    properties: {
      'from_label':     S.string(description: 'Source account'),
      'to_label':       S.string(description: 'Recipient name + masked account'),
      'amount':         S.string(description: 'Formatted INR'),
      'transfer_type':  S.string(description: 'NEFT or IMPS'),
      'reason':         S.string(description: 'Transfer note'),
    },
    required: ['to_label', 'amount'],
  ),
  exampleData: [
    () => '[{"id":"root","component":"TransferReviewCard","from_label":"Savings ••1234","to_label":"Rahul Mehta ••7890","amount":"₹5,000","transfer_type":"IMPS","reason":"Rent"}]',
  ],
  widgetBuilder: (ctx) {
    final d = ctx.data as Map<String, dynamic>;
    return _TransferReviewWidget(
      fromLabel:    d['from_label']    as String? ?? '',
      toLabel:      d['to_label']      as String? ?? '',
      amount:       d['amount']        as String? ?? '',
      transferType: d['transfer_type'] as String? ?? '',
      reason:       d['reason']        as String? ?? '',
    );
  },
);

class _TransferReviewWidget extends StatelessWidget {
  const _TransferReviewWidget({
    required this.fromLabel,
    required this.toLabel,
    required this.amount,
    required this.transferType,
    required this.reason,
  });
  final String fromLabel, toLabel, amount, transferType, reason;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: BankingTheme.surfaceCard,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: BankingTheme.borderSubtle),
      ),
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Review transfer',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600,
                  color: BankingTheme.contentPrimary)),
          const SizedBox(height: 8),
          if (fromLabel.isNotEmpty) _Row(label: 'From',   value: fromLabel),
          _Row(label: 'To',     value: toLabel),
          _AmountRow(amount: amount),
          if (transferType.isNotEmpty) _Row(label: 'Type',   value: transferType),
          if (reason.isNotEmpty)       _Row(label: 'Reason', value: reason, isLast: true),
        ],
      ),
    );
  }
}

class _Row extends StatelessWidget {
  const _Row({required this.label, required this.value, this.isLast = false});
  final String label, value;
  final bool isLast;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 8),
      decoration: BoxDecoration(
        border: isLast ? null : const Border(bottom: BorderSide(color: BankingTheme.surfaceSubtle)),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label, style: const TextStyle(fontSize: 14, color: BankingTheme.contentSecondary)),
          Text(value, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600,
              color: BankingTheme.contentPrimary)),
        ],
      ),
    );
  }
}

class _AmountRow extends StatelessWidget {
  const _AmountRow({required this.amount});
  final String amount;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 8),
      decoration: const BoxDecoration(
        border: Border(bottom: BorderSide(color: BankingTheme.surfaceSubtle)),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          const Text('Amount', style: TextStyle(fontSize: 14, color: BankingTheme.contentSecondary)),
          Text(amount, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700,
              color: BankingTheme.contentPrimary)),
        ],
      ),
    );
  }
}
