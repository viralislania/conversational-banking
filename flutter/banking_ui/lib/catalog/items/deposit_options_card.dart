import 'package:banking_ui/ui/theme.dart';
import 'package:flutter/material.dart';
import 'package:genui/genui.dart';
import 'package:json_schema_builder/json_schema_builder.dart';

final CatalogItem depositOptionsCard = CatalogItem(
  name: 'DepositOptionsCard',
  dataSchema: S.object(
    description: 'FD/RD product picker with inline confirmation section.',
    properties: {
      'items':     S.string(description: 'JSON array of deposit product objects'),
      'principal': S.string(description: 'Default principal formatted as ₹X'),
    },
    required: ['items'],
  ),
  exampleData: [
    () => '[{"id":"root","component":"DepositOptionsCard","items":[{"id":"FD6M","name":"Short-Term FD","duration":"6 months","range":"₹10k–₹10L","rate":"6.5","rate_f":6.5,"tenure_months":6},{"id":"FD12M","name":"Standard FD","duration":"12 months","range":"₹10k–₹10L","rate":"7.1","rate_f":7.1,"tenure_months":12}],"principal":"₹1,00,000"}]',
  ],
  widgetBuilder: (ctx) {
    final d     = ctx.data as Map<String, dynamic>;
    final items = (d['items'] as List? ?? []).cast<Map<String, dynamic>>();
    final principal = d['principal'] as String? ?? '₹1,00,000';
    final principalVal = double.tryParse(
        principal.replaceAll('₹', '').replaceAll(',', '')) ?? 100000;
    return _DepositOptionsWidget(
      items: items,
      principal: principal,
      principalVal: principalVal,
      onConfirm: (productId, amount) => ctx.dispatchEvent(UserActionEvent(
        name: 'confirm_deposit',
        sourceComponentId: ctx.id,
        context: {'product_id': productId, 'amount': amount.toString()},
      )),
    );
  },
);

class _DepositOptionsWidget extends StatefulWidget {
  const _DepositOptionsWidget({
    required this.items,
    required this.principal,
    required this.principalVal,
    required this.onConfirm,
  });
  final List<Map<String, dynamic>> items;
  final String principal;
  final double principalVal;
  final void Function(String productId, double amount) onConfirm;

  @override
  State<_DepositOptionsWidget> createState() => _DepositOptionsWidgetState();
}

class _DepositOptionsWidgetState extends State<_DepositOptionsWidget> {
  int _selectedIndex = 0;

  Map<String, dynamic> get _sel => widget.items[_selectedIndex];

  double _maturity() {
    final rate    = (_sel['rate_f'] as num?)?.toDouble() ?? 0;
    final months  = (_sel['tenure_months'] as num?)?.toDouble() ?? 12;
    return widget.principalVal * (1 + rate / 100 * months / 12);
  }

  String _fmt(double v) =>
      '₹${v.toStringAsFixed(0).replaceAllMapped(RegExp(r'(\d)(?=(\d{2})+(?!\d))'), (m) => '${m[1]},')}';

  @override
  Widget build(BuildContext context) {
    if (widget.items.isEmpty) {
      return const Text('No products available.',
          style: TextStyle(color: BankingTheme.contentSecondary));
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        ...List.generate(widget.items.length, (i) {
          final item = widget.items[i];
          final selected = i == _selectedIndex;
          return GestureDetector(
            onTap: () => setState(() => _selectedIndex = i),
            child: AnimatedContainer(
              duration: const Duration(milliseconds: 180),
              margin: const EdgeInsets.only(bottom: 10),
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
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
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(item['name'] as String? ?? '',
                            style: const TextStyle(
                                fontSize: 16, fontWeight: FontWeight.w600,
                                color: BankingTheme.contentPrimary)),
                        const SizedBox(height: 2),
                        Text(
                          '${item['duration'] ?? ''} · ${item['range'] ?? ''}',
                          style: const TextStyle(
                              fontSize: 12, color: BankingTheme.contentSecondary),
                        ),
                      ],
                    ),
                  ),
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      Text('${item['rate'] ?? ''}%',
                          style: const TextStyle(
                              fontSize: 18, fontWeight: FontWeight.w700,
                              color: BankingTheme.brandPrimary)),
                      const Text('p.a.',
                          style: TextStyle(
                              fontSize: 11, color: BankingTheme.contentSecondary)),
                    ],
                  ),
                ],
              ),
            ),
          );
        }),
        const SizedBox(height: 4),
        Container(
          padding: const EdgeInsets.all(18),
          decoration: BoxDecoration(
            color: BankingTheme.surfaceCard,
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: BankingTheme.borderSubtle),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Confirm your ${_sel['name'] ?? 'deposit'}',
                  style: const TextStyle(
                      fontSize: 16, fontWeight: FontWeight.w600,
                      color: BankingTheme.contentPrimary)),
              const SizedBox(height: 8),
              _ConfirmRow(label: 'Amount',   value: widget.principal),
              _ConfirmRow(label: 'Tenure',   value: _sel['duration'] as String? ?? ''),
              _ConfirmRow(label: 'Rate',     value: '${_sel['rate'] ?? ''}% p.a.'),
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 4),
                child: Divider(color: BankingTheme.surfaceSubtle, height: 1),
              ),
              _ConfirmRow(
                label: 'Maturity value',
                value: _fmt(_maturity()),
                valueColor: BankingTheme.statusSuccess,
              ),
              const SizedBox(height: 12),
              FilledButton(
                onPressed: () => widget.onConfirm(
                  _sel['id'] as String? ?? '',
                  widget.principalVal,
                ),
                style: FilledButton.styleFrom(
                  backgroundColor: BankingTheme.brandPrimary,
                  foregroundColor: Colors.white,
                  minimumSize: const Size(double.infinity, 48),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                ),
                child: const Text('Confirm & open deposit',
                    style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _ConfirmRow extends StatelessWidget {
  const _ConfirmRow({required this.label, required this.value, this.valueColor});
  final String label, value;
  final Color? valueColor;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label,
              style: const TextStyle(fontSize: 14, color: BankingTheme.contentSecondary)),
          Text(value,
              style: TextStyle(
                  fontSize: 14, fontWeight: FontWeight.w600,
                  color: valueColor ?? BankingTheme.contentPrimary)),
        ],
      ),
    );
  }
}
