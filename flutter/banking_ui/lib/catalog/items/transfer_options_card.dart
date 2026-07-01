import 'package:banking_ui/ui/theme.dart';
import 'package:flutter/material.dart';
import 'package:genui/genui.dart';
import 'package:json_schema_builder/json_schema_builder.dart';

final CatalogItem transferOptionsCard = CatalogItem(
  name: 'TransferOptionsCard',
  dataSchema: S.object(
    description: 'NEFT / IMPS transfer type selector.',
    properties: {
      'default_option': S.string(description: '"neft" or "imps"'),
    },
  ),
  exampleData: [
    () => '[{"id":"root","component":"TransferOptionsCard","default_option":"imps"}]',
  ],
  widgetBuilder: (ctx) {
    final d = ctx.data as Map<String, dynamic>;
    final defaultOption = d['default_option'] as String? ?? 'imps';
    return _TransferOptionsWidget(
      defaultOption: defaultOption,
      onSelect: (type) => ctx.dispatchEvent(UserActionEvent(
        name: 'submit_rail', sourceComponentId: ctx.id, context: {'rail': type})),
    );
  },
);

class _TransferOptionsWidget extends StatefulWidget {
  const _TransferOptionsWidget({required this.defaultOption, required this.onSelect});
  final String defaultOption;
  final void Function(String type) onSelect;

  @override
  State<_TransferOptionsWidget> createState() => _TransferOptionsWidgetState();
}

class _TransferOptionsWidgetState extends State<_TransferOptionsWidget> {
  late String _selected;

  @override
  void initState() {
    super.initState();
    _selected = widget.defaultOption;
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Expanded(child: _OptionTile(
              label: 'NEFT',
              sublabel: 'Batched · no limit',
              selected: _selected == 'neft',
              onTap: () => setState(() => _selected = 'neft'),
            )),
            const SizedBox(width: 10),
            Expanded(child: _OptionTile(
              label: 'IMPS',
              sublabel: 'Instant · 24×7',
              selected: _selected == 'imps',
              onTap: () => setState(() => _selected = 'imps'),
            )),
          ],
        ),
        const SizedBox(height: 12),
        FilledButton(
          onPressed: () => widget.onSelect(_selected),
          style: FilledButton.styleFrom(
            backgroundColor: BankingTheme.brandPrimary,
            foregroundColor: Colors.white,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
            padding: const EdgeInsets.symmetric(vertical: 15),
          ),
          child: const Text('Continue', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
        ),
      ],
    );
  }
}

class _OptionTile extends StatelessWidget {
  const _OptionTile({
    required this.label,
    required this.sublabel,
    required this.selected,
    required this.onTap,
  });
  final String label;
  final String sublabel;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onTap,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 180),
        decoration: BoxDecoration(
          color: selected ? BankingTheme.brandPrimary : BankingTheme.surfaceCard,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(
            color: selected ? BankingTheme.brandPrimary : BankingTheme.borderSubtle,
            width: selected ? 2 : 1,
          ),
          boxShadow: selected
              ? const [BoxShadow(color: Color(0x420B5FFF), blurRadius: 16, offset: Offset(0, 6))]
              : null,
        ),
        padding: const EdgeInsets.symmetric(vertical: 15, horizontal: 16),
        child: Column(
          children: [
            Text(label,
                style: TextStyle(
                    fontSize: 15, fontWeight: FontWeight.w700,
                    color: selected ? Colors.white : BankingTheme.contentPrimary)),
            const SizedBox(height: 2),
            Text(sublabel,
                style: TextStyle(
                    fontSize: 12,
                    color: selected ? Colors.white70 : BankingTheme.contentSecondary)),
          ],
        ),
      ),
    );
  }
}
