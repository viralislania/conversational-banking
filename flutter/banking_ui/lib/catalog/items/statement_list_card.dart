import 'package:banking_ui/ui/theme.dart';
import 'package:flutter/material.dart';
import 'package:genui/genui.dart';
import 'package:json_schema_builder/json_schema_builder.dart';

final CatalogItem statementListCard = CatalogItem(
  name: 'StatementListCard',
  dataSchema: S.object(
    description: 'Scrollable transaction list with inline tap-to-expand detail.',
    properties: {
      'transactions': S.string(description: 'JSON array of transaction objects'),
    },
    required: ['transactions'],
  ),
  exampleData: [
    () => '[{"id":"root","component":"StatementListCard","transactions":[{"txn_id":"TXN001","merchant":"Swiggy","date":"20 Jun","amount":"-₹350","status":"success"},{"txn_id":"TXN002","merchant":"ATM Withdrawal","date":"18 Jun","amount":"-₹2,000","status":"failed"}]}]',
  ],
  widgetBuilder: (ctx) {
    final d    = ctx.data as Map<String, dynamic>;
    final txns = _parseList(d['transactions']);
    return _StatementListWidget(
      transactions: txns,
      onRaiseComplaint: (txnId) => ctx.dispatchEvent(UserActionEvent(
        name: 'raise_complaint', sourceComponentId: ctx.id, context: {'txn_id': txnId})),
    );
  },
);

List<Map<String, dynamic>> _parseList(dynamic val) {
  if (val is List) return val.cast<Map<String, dynamic>>();
  return [];
}

class _StatementListWidget extends StatefulWidget {
  const _StatementListWidget({
    required this.transactions,
    required this.onRaiseComplaint,
  });
  final List<Map<String, dynamic>> transactions;
  final void Function(String txnId) onRaiseComplaint;

  @override
  State<_StatementListWidget> createState() => _StatementListWidgetState();
}

class _StatementListWidgetState extends State<_StatementListWidget> {
  String? _expandedTxnId;

  @override
  Widget build(BuildContext context) {
    if (widget.transactions.isEmpty) {
      return const Text('No transactions found.',
          style: TextStyle(color: BankingTheme.contentSecondary));
    }
    return Column(
      children: widget.transactions.map((txn) {
        final txnId    = txn['txn_id'] as String? ?? '';
        final merchant = txn['merchant'] as String? ?? '';
        final date     = txn['date'] as String? ?? '';
        final amount   = txn['amount'] as String? ?? '';
        final status   = txn['status'] as String? ?? 'success';
        final isExpanded = _expandedTxnId == txnId;
        final isFailed   = status == 'failed';

        return GestureDetector(
          onTap: () => setState(() =>
              _expandedTxnId = isExpanded ? null : txnId),
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 180),
            margin: const EdgeInsets.only(bottom: 6),
            decoration: BoxDecoration(
              color: BankingTheme.surfaceCard,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(
                color: isExpanded ? BankingTheme.brandPrimary : BankingTheme.borderSubtle,
                width: isExpanded ? 1.5 : 1,
              ),
            ),
            child: Column(
              children: [
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 13),
                  child: Row(
                    children: [
                      Container(
                        width: 38, height: 38,
                        decoration: BoxDecoration(
                          color: isFailed ? const Color(0xFFFDECEC) : BankingTheme.surfaceSubtle,
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: Icon(
                          isFailed ? Icons.cancel_outlined : Icons.receipt_long_outlined,
                          size: 20,
                          color: isFailed ? BankingTheme.statusDanger : BankingTheme.contentSecondary,
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(merchant,
                                style: const TextStyle(
                                    fontSize: 14, fontWeight: FontWeight.w600,
                                    color: BankingTheme.contentPrimary)),
                            Text(date,
                                style: const TextStyle(
                                    fontSize: 12, color: BankingTheme.contentSecondary)),
                          ],
                        ),
                      ),
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.end,
                        children: [
                          Text(amount,
                              style: TextStyle(
                                  fontSize: 15, fontWeight: FontWeight.w600,
                                  color: isFailed ? BankingTheme.statusDanger
                                      : BankingTheme.contentPrimary)),
                          if (isFailed)
                            const Text('Failed',
                                style: TextStyle(
                                    fontSize: 11, color: BankingTheme.statusDanger)),
                        ],
                      ),
                    ],
                  ),
                ),
                if (isExpanded)
                  _TxnDetail(txn: txn, onRaiseComplaint: widget.onRaiseComplaint),
              ],
            ),
          ),
        );
      }).toList(),
    );
  }
}

class _TxnDetail extends StatelessWidget {
  const _TxnDetail({required this.txn, required this.onRaiseComplaint});
  final Map<String, dynamic> txn;
  final void Function(String) onRaiseComplaint;

  @override
  Widget build(BuildContext context) {
    final txnId   = txn['txn_id'] as String? ?? '';
    final status  = txn['status'] as String? ?? 'success';
    final isFailed = status == 'failed';

    return Container(
      margin: const EdgeInsets.fromLTRB(12, 0, 12, 12),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: BankingTheme.surfaceBackground,
        borderRadius: BorderRadius.circular(10),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _DetailRow('Transaction ID', txnId),
          _DetailRow('Status', status.toUpperCase()),
          if (txn['category'] != null) _DetailRow('Category', txn['category'].toString()),
          if (txn['note'] != null) _DetailRow('Note', txn['note'].toString()),
          if (isFailed) ...[
            const SizedBox(height: 8),
            GestureDetector(
              onTap: () => onRaiseComplaint(txnId),
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                decoration: BoxDecoration(
                  color: const Color(0xFFFDECEC),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: const Text('Raise a complaint',
                    style: TextStyle(
                        fontSize: 13, fontWeight: FontWeight.w600,
                        color: BankingTheme.statusDanger)),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _DetailRow extends StatelessWidget {
  const _DetailRow(this.label, this.value);
  final String label, value;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label, style: const TextStyle(fontSize: 12, color: BankingTheme.contentSecondary)),
          Text(value,  style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600,
              color: BankingTheme.contentPrimary)),
        ],
      ),
    );
  }
}
