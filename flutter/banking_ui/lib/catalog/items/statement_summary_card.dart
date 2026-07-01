import 'package:banking_ui/ui/theme.dart';
import 'package:flutter/material.dart';
import 'package:genui/genui.dart';
import 'package:json_schema_builder/json_schema_builder.dart';

final CatalogItem statementSummaryCard = CatalogItem(
  name: 'StatementSummaryCard',
  dataSchema: S.object(
    description: 'Spend summary card for a period: total, txn count, % change.',
    properties: {
      'period':     S.string(description: 'Period label e.g. "June 2025"'),
      'total_spent':S.string(description: 'Total debit formatted as ₹X'),
      'txn_count':  S.string(description: 'Number of transactions as string'),
      'change_pct': S.string(description: 'Percentage change e.g. "+12%" or "-5%"'),
      'change_dir': S.string(description: '"up" or "down"'),
    },
    required: ['total_spent'],
  ),
  exampleData: [
    () => '[{"id":"root","component":"StatementSummaryCard","period":"June 2025","total_spent":"₹24,500","txn_count":"18","change_pct":"+12%","change_dir":"up"}]',
  ],
  widgetBuilder: (ctx) {
    final d = ctx.data as Map<String, dynamic>;
    return _StatementSummaryWidget(
      period:     d['period']      as String? ?? '',
      totalSpent: d['total_spent'] as String? ?? '',
      txnCount:   d['txn_count']   as String? ?? '',
      changePct:  d['change_pct']  as String? ?? '',
      changeDir:  d['change_dir']  as String? ?? '',
      onViewList: () => ctx.dispatchEvent(UserActionEvent(
        name: 'show_transactions', sourceComponentId: ctx.id, context: {})),
    );
  },
);

class _StatementSummaryWidget extends StatelessWidget {
  const _StatementSummaryWidget({
    required this.period,
    required this.totalSpent,
    required this.txnCount,
    required this.changePct,
    required this.changeDir,
    required this.onViewList,
  });
  final String period, totalSpent, txnCount, changePct, changeDir;
  final VoidCallback onViewList;

  @override
  Widget build(BuildContext context) {
    final isUp  = changeDir == 'up';
    final badgeColor = isUp ? const Color(0xFFFDECEC) : const Color(0xFFE6FAF0);
    final textColor  = isUp ? BankingTheme.statusDanger : BankingTheme.statusSuccess;
    final icon       = isUp ? Icons.arrow_upward_rounded : Icons.arrow_downward_rounded;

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
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Total spent ${period.isNotEmpty ? '· $period' : ''}',
                      style: const TextStyle(
                          fontSize: 13, color: BankingTheme.contentSecondary)),
                  const SizedBox(height: 4),
                  Text(totalSpent,
                      style: const TextStyle(
                          fontSize: 28, fontWeight: FontWeight.w700,
                          color: BankingTheme.contentPrimary)),
                ],
              ),
              if (changePct.isNotEmpty)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                  decoration: BoxDecoration(
                    color: badgeColor,
                    borderRadius: BorderRadius.circular(999),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(icon, size: 12, color: textColor),
                      const SizedBox(width: 3),
                      Text(changePct,
                          style: TextStyle(
                              fontSize: 12, fontWeight: FontWeight.w600, color: textColor)),
                    ],
                  ),
                ),
            ],
          ),
          if (txnCount.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text('$txnCount transactions',
                style: const TextStyle(
                    fontSize: 13, color: BankingTheme.contentSecondary)),
          ],
          const SizedBox(height: 14),
          GestureDetector(
            onTap: onViewList,
            child: const Text('View all transactions ›',
                style: TextStyle(
                    fontSize: 14, fontWeight: FontWeight.w600,
                    color: BankingTheme.brandPrimary)),
          ),
        ],
      ),
    );
  }
}
