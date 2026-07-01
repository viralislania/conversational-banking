import 'package:flutter/material.dart';

import '../theme.dart';

/// Bottom input bar with text field + mic + send button.
class InputBar extends StatelessWidget {
  const InputBar({
    super.key,
    required this.controller,
    required this.isProcessing,
    required this.onSend,
    this.isListening = false,
    this.onMicTap,
  });

  final TextEditingController controller;
  final bool isProcessing;
  final VoidCallback onSend;
  final bool isListening;
  final VoidCallback? onMicTap;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(12, 6, 8, 12),
      decoration: BoxDecoration(
        color: BankingTheme.surfaceCard,
        border: const Border(top: BorderSide(color: BankingTheme.borderSubtle)),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.05),
            blurRadius: 8,
            offset: const Offset(0, -2),
          ),
        ],
      ),
      child: SafeArea(
        top: false,
        child: Row(
          children: [
            // Mic button (left of text field)
            if (onMicTap != null)
              AnimatedContainer(
                duration: const Duration(milliseconds: 200),
                margin: const EdgeInsets.only(right: 4),
                child: IconButton(
                  onPressed: isProcessing ? null : onMicTap,
                  style: IconButton.styleFrom(
                    backgroundColor: isListening
                        ? BankingTheme.brandPrimary
                        : BankingTheme.surfaceSubtle,
                    foregroundColor: isListening
                        ? Colors.white
                        : BankingTheme.contentSecondary,
                    padding: const EdgeInsets.all(10),
                    minimumSize: const Size(40, 40),
                  ),
                  icon: Icon(isListening
                      ? Icons.stop_rounded
                      : Icons.mic_rounded, size: 20),
                ),
              ),
            Expanded(
              child: TextField(
                controller: controller,
                enabled: !isProcessing,
                textInputAction: TextInputAction.send,
                style: const TextStyle(color: BankingTheme.contentPrimary),
                onSubmitted: (_) => onSend(),
                minLines: 1,
                maxLines: 4,
                decoration: InputDecoration(
                  hintText: isListening
                      ? 'Listening…'
                      : 'Balance, transfer, FD — ask anything…',
                  hintStyle: TextStyle(
                    color: isListening
                        ? BankingTheme.brandPrimary
                        : const Color.fromARGB(255, 102, 100, 100),
                    fontStyle: isListening ? FontStyle.italic : FontStyle.normal,
                  ),
                ),
              ),
            ),
            const SizedBox(width: 8.0),
            AnimatedSwitcher(
              duration: const Duration(milliseconds: 200),
              child: isProcessing
                  ? const Padding(
                      padding: EdgeInsets.all(12),
                      child: SizedBox(
                        width: 24,
                        height: 24,
                        child: CircularProgressIndicator(
                          strokeWidth: 2.5,
                          color: BankingTheme.brandPrimary,
                        ),
                      ),
                    )
                  : IconButton.filled(
                      onPressed: onSend,
                      style: IconButton.styleFrom(
                        backgroundColor: BankingTheme.brandPrimary,
                        foregroundColor: Colors.white,
                      ),
                      icon: const Icon(Icons.send_rounded),
                    ),
            ),
          ],
        ),
      ),
    );
  }
}
