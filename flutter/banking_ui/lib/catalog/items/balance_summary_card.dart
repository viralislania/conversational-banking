import 'package:banking_ui/ui/theme.dart';
import 'package:flutter/material.dart';
import 'package:genui/genui.dart';
import 'package:json_schema_builder/json_schema_builder.dart';

final CatalogItem balanceSummaryCard = CatalogItem(
  name: 'BalanceSummaryCard',
  dataSchema: S.object(
    description: 'Gradient brand-blue hero card showing account balance.',
    properties: {
      'account_label': S.string(description: 'Account name + masked number'),
      'balance':       S.string(description: 'Formatted INR amount e.g. ₹84,250'),
    },
    required: ['balance'],
  ),
  exampleData: [
    () => '[{"id":"root","component":"BalanceSummaryCard","account_label":"Savings ••1234","balance":"₹84,250"}]',
  ],
  widgetBuilder: (ctx) {
    final d            = ctx.data as Map<String, dynamic>;
    final accountLabel = d['account_label'] as String? ?? 'Savings';
    final balance      = d['balance']       as String? ?? '';
    return _BalanceSummaryWidget(
      accountLabel: accountLabel,
      balance: balance,
      onViewStatement: () => ctx.dispatchEvent(UserActionEvent(
        name: 'show_statement', sourceComponentId: ctx.id, context: {})),
    );
  },
);

class _BalanceSummaryWidget extends StatefulWidget {
  const _BalanceSummaryWidget({
    required this.accountLabel,
    required this.balance,
    required this.onViewStatement,
  });
  final String accountLabel;
  final String balance;
  final VoidCallback onViewStatement;

  @override
  State<_BalanceSummaryWidget> createState() => _BalanceSummaryWidgetState();
}

class _BalanceSummaryWidgetState extends State<_BalanceSummaryWidget> {
  bool _hidden = false;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: BankingTheme.brandPrimary,
        borderRadius: BorderRadius.circular(18),
        boxShadow: const [
          BoxShadow(color: Color(0x470B5FFF), blurRadius: 28, offset: Offset(0, 12)),
        ],
      ),
      padding: const EdgeInsets.all(22),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(widget.accountLabel,
                  style: const TextStyle(
                    color: Colors.white70, fontSize: 14, fontWeight: FontWeight.w500)),
              GestureDetector(
                onTap: () => setState(() => _hidden = !_hidden),
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
                  decoration: BoxDecoration(
                    color: Colors.white24,
                    borderRadius: BorderRadius.circular(999),
                  ),
                  child: Text(_hidden ? 'Show' : 'Hide',
                      style: const TextStyle(
                          color: Colors.white, fontSize: 12, fontWeight: FontWeight.w600)),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          Text(
            _hidden ? '₹ ••••••' : widget.balance,
            style: const TextStyle(
                color: Colors.white, fontSize: 34, fontWeight: FontWeight.w700,
                letterSpacing: -0.01),
          ),
          const SizedBox(height: 4),
          const Text('Available balance',
              style: TextStyle(color: Colors.white70, fontSize: 13)),
          const SizedBox(height: 14),
          GestureDetector(
            onTap: widget.onViewStatement,
            child: const Text('View transactions ›',
                style: TextStyle(
                    color: Colors.white, fontSize: 14, fontWeight: FontWeight.w600)),
          ),
        ],
      ),
    );
  }
}
