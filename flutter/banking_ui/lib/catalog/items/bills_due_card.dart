import 'package:banking_ui/ui/theme.dart';
import 'package:flutter/material.dart';
import 'package:genui/genui.dart';
import 'package:json_schema_builder/json_schema_builder.dart';

final CatalogItem billsDueCard = CatalogItem(
  name: 'BillsDueCard',
  dataSchema: S.object(
    description: 'List of due bills with inline selection and payment confirmation.',
    properties: {
      'bills': S.string(description: 'JSON array of bill objects'),
    },
    required: ['bills'],
  ),
  exampleData: [
    () => '[{"id":"root","component":"BillsDueCard","bills":[{"bill_id":"BILL001","biller":"HDFC Credit Card","amount":"₹12,450","due_date":"28 Jun","category":"credit_card"},{"bill_id":"BILL002","biller":"MSEDCL Electricity","amount":"₹1,840","due_date":"30 Jun","category":"electricity"}]}]',
  ],
  widgetBuilder: (ctx) {
    final d     = ctx.data as Map<String, dynamic>;
    final bills = _parseList(d['bills']);
    return _BillsDueWidget(
      bills: bills,
      onConfirmPay: (billId) => ctx.dispatchEvent(UserActionEvent(
        name: 'confirm_bill_pay', sourceComponentId: ctx.id, context: {'bill_id': billId})),
    );
  },
);

List<Map<String, dynamic>> _parseList(dynamic val) {
  if (val is List) return val.cast<Map<String, dynamic>>();
  return [];
}

class _BillsDueWidget extends StatefulWidget {
  const _BillsDueWidget({required this.bills, required this.onConfirmPay});
  final List<Map<String, dynamic>> bills;
  final void Function(String billId) onConfirmPay;

  @override
  State<_BillsDueWidget> createState() => _BillsDueWidgetState();
}

class _BillsDueWidgetState extends State<_BillsDueWidget> {
  String? _selectedBillId;

  Map<String, dynamic>? get _selectedBill =>
      widget.bills.firstWhere((b) => b['bill_id'] == _selectedBillId,
          orElse: () => {});

  @override
  Widget build(BuildContext context) {
    if (widget.bills.isEmpty) {
      return const Text('No bills due.',
          style: TextStyle(color: BankingTheme.contentSecondary));
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        ...widget.bills.map((bill) {
          final billId   = bill['bill_id']  as String? ?? '';
          final biller   = bill['biller']   as String? ?? '';
          final amount   = bill['amount']   as String? ?? '';
          final dueDate  = bill['due_date'] as String? ?? '';
          final cat      = bill['category'] as String? ?? '';
          final selected = _selectedBillId == billId;

          return GestureDetector(
            onTap: () => setState(() =>
                _selectedBillId = selected ? null : billId),
            child: AnimatedContainer(
              duration: const Duration(milliseconds: 180),
              margin: const EdgeInsets.only(bottom: 8),
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: selected ? const Color(0xFFEEF3FF) : BankingTheme.surfaceCard,
                borderRadius: BorderRadius.circular(14),
                border: Border.all(
                  color: selected ? BankingTheme.brandPrimary : BankingTheme.borderSubtle,
                  width: selected ? 2 : 1,
                ),
              ),
              child: Row(
                children: [
                  Container(
                    width: 38, height: 38,
                    decoration: BoxDecoration(
                      color: selected ? BankingTheme.brandPrimary : BankingTheme.surfaceSubtle,
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Icon(_categoryIcon(cat), size: 20,
                        color: selected ? Colors.white : BankingTheme.contentSecondary),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(biller,
                            style: const TextStyle(
                                fontSize: 14, fontWeight: FontWeight.w600,
                                color: BankingTheme.contentPrimary)),
                        Text('Due $dueDate',
                            style: const TextStyle(
                                fontSize: 12, color: BankingTheme.contentSecondary)),
                      ],
                    ),
                  ),
                  Text(amount,
                      style: const TextStyle(
                          fontSize: 15, fontWeight: FontWeight.w700,
                          color: BankingTheme.contentPrimary)),
                ],
              ),
            ),
          );
        }),
        if (_selectedBillId != null && (_selectedBill?.isNotEmpty ?? false)) ...[
          const SizedBox(height: 4),
          _PaymentReview(
            bill: _selectedBill!,
            onConfirm: () => widget.onConfirmPay(_selectedBillId!),
          ),
        ],
      ],
    );
  }

  IconData _categoryIcon(String cat) {
    switch (cat) {
      case 'credit_card': return Icons.credit_card_outlined;
      case 'electricity': return Icons.bolt_outlined;
      case 'gas':         return Icons.local_fire_department_outlined;
      case 'water':       return Icons.water_drop_outlined;
      default:            return Icons.receipt_outlined;
    }
  }
}

class _PaymentReview extends StatelessWidget {
  const _PaymentReview({required this.bill, required this.onConfirm});
  final Map<String, dynamic> bill;
  final VoidCallback onConfirm;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: BankingTheme.surfaceCard,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: BankingTheme.borderSubtle),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text('Payment review',
              style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600,
                  color: BankingTheme.contentPrimary)),
          const SizedBox(height: 8),
          _RevRow('Biller', bill['biller'] as String? ?? ''),
          _RevRow('Amount', bill['amount'] as String? ?? ''),
          _RevRow('Due date', bill['due_date'] as String? ?? ''),
          const SizedBox(height: 12),
          FilledButton(
            onPressed: onConfirm,
            style: FilledButton.styleFrom(
              backgroundColor: BankingTheme.brandPrimary,
              foregroundColor: Colors.white,
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
              padding: const EdgeInsets.symmetric(vertical: 13),
            ),
            child: Text('Pay ${bill['amount'] ?? ''}',
                style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
          ),
        ],
      ),
    );
  }
}

class _RevRow extends StatelessWidget {
  const _RevRow(this.label, this.value);
  final String label, value;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 5),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label, style: const TextStyle(fontSize: 13, color: BankingTheme.contentSecondary)),
          Text(value,  style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600,
              color: BankingTheme.contentPrimary)),
        ],
      ),
    );
  }
}
