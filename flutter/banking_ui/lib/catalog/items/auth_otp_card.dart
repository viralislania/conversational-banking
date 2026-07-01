import 'package:banking_ui/ui/theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:genui/genui.dart';
import 'package:json_schema_builder/json_schema_builder.dart';

final CatalogItem authOtpCard = CatalogItem(
  name: 'AuthOtpCard',
  dataSchema: S.object(
    description: '6-digit OTP entry to authorise a transfer or action.',
    properties: {
      'amount_label': S.string(description: 'Amount label on the authorize button, e.g. ₹5,000'),
      'consent_id':   S.string(description: 'Consent ID passed back in the submit_otp event'),
      'demo_otp_hint':S.string(description: 'Demo hint string shown in lighter text'),
      'error_msg':    S.string(description: 'Error message when OTP was wrong'),
    },
    required: ['amount_label', 'consent_id'],
  ),
  exampleData: [
    () => '[{"id":"root","component":"AuthOtpCard","amount_label":"₹5,000","consent_id":"CON001","demo_otp_hint":"[Demo] OTP: 482100"}]',
  ],
  widgetBuilder: (ctx) {
    final d = ctx.data as Map<String, dynamic>;
    return _AuthOtpWidget(
      amountLabel: d['amount_label'] as String? ?? '',
      consentId:   d['consent_id']   as String? ?? '',
      demoHint:    d['demo_otp_hint'] as String? ?? '',
      errorMsg:    d['error_msg']    as String? ?? '',
      onSubmit: (otp) => ctx.dispatchEvent(UserActionEvent(
        name: 'submit_otp',
        sourceComponentId: ctx.id,
        context: {'consent_id': d['consent_id'], 'otp': otp},
      )),
    );
  },
);

class _AuthOtpWidget extends StatefulWidget {
  const _AuthOtpWidget({
    required this.amountLabel,
    required this.consentId,
    required this.demoHint,
    required this.errorMsg,
    required this.onSubmit,
  });
  final String amountLabel, consentId, demoHint, errorMsg;
  final void Function(String otp) onSubmit;

  @override
  State<_AuthOtpWidget> createState() => _AuthOtpWidgetState();
}

class _AuthOtpWidgetState extends State<_AuthOtpWidget> {
  final List<TextEditingController> _ctrls =
      List.generate(6, (_) => TextEditingController());
  final List<FocusNode> _focusNodes = List.generate(6, (_) => FocusNode());

  @override
  void dispose() {
    for (final c in _ctrls) { c.dispose(); }
    for (final f in _focusNodes) { f.dispose(); }
    super.dispose();
  }

  String get _otp => _ctrls.map((c) => c.text).join();

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (widget.errorMsg.isNotEmpty) ...[
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            decoration: BoxDecoration(
              color: const Color(0xFFFDECEC),
              borderRadius: BorderRadius.circular(10),
            ),
            child: Text(widget.errorMsg,
                style: const TextStyle(color: BankingTheme.statusDanger, fontSize: 13)),
          ),
          const SizedBox(height: 10),
        ],
        const Text('Enter the 6-digit OTP to authorise',
            style: TextStyle(fontSize: 13, color: BankingTheme.contentSecondary)),
        const SizedBox(height: 12),
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: List.generate(6, (i) => _OtpBox(
            controller: _ctrls[i],
            focusNode: _focusNodes[i],
            onChanged: (val) {
              if (val.length == 1 && i < 5) {
                _focusNodes[i + 1].requestFocus();
              }
              setState(() {});
            },
            onBackspace: () {
              if (_ctrls[i].text.isEmpty && i > 0) {
                _focusNodes[i - 1].requestFocus();
              }
            },
          )),
        ),
        if (widget.demoHint.isNotEmpty) ...[
          const SizedBox(height: 8),
          Text(widget.demoHint,
              style: const TextStyle(fontSize: 12, color: BankingTheme.contentSecondary)),
        ],
        const SizedBox(height: 14),
        FilledButton(
          onPressed: _otp.length == 6 ? () => widget.onSubmit(_otp) : null,
          style: FilledButton.styleFrom(
            backgroundColor: BankingTheme.brandPrimary,
            foregroundColor: Colors.white,
            disabledBackgroundColor: BankingTheme.surfaceSubtle,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
            padding: const EdgeInsets.symmetric(vertical: 15),
            shadowColor: const Color(0x3D0B5FFF),
            elevation: 8,
          ),
          child: Text('Authorise ${widget.amountLabel}',
              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
        ),
      ],
    );
  }
}

class _OtpBox extends StatelessWidget {
  const _OtpBox({
    required this.controller,
    required this.focusNode,
    required this.onChanged,
    required this.onBackspace,
  });
  final TextEditingController controller;
  final FocusNode focusNode;
  final void Function(String) onChanged;
  final VoidCallback onBackspace;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: 46,
      height: 52,
      child: KeyboardListener(
        focusNode: FocusNode(),
        onKeyEvent: (event) {
          if (event is KeyDownEvent &&
              event.logicalKey == LogicalKeyboardKey.backspace &&
              controller.text.isEmpty) {
            onBackspace();
          }
        },
        child: TextField(
          controller: controller,
          focusNode: focusNode,
          textAlign: TextAlign.center,
          keyboardType: TextInputType.number,
          maxLength: 1,
          inputFormatters: [FilteringTextInputFormatter.digitsOnly],
          onChanged: onChanged,
          style: const TextStyle(
              fontSize: 22, fontWeight: FontWeight.w700, color: BankingTheme.contentPrimary),
          decoration: InputDecoration(
            counterText: '',
            filled: true,
            fillColor: BankingTheme.surfaceCard,
            enabledBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: const BorderSide(color: BankingTheme.borderSubtle),
            ),
            focusedBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: const BorderSide(color: BankingTheme.brandPrimary, width: 2),
            ),
          ),
        ),
      ),
    );
  }
}
