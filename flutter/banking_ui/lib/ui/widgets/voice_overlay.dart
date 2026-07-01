import 'package:flutter/material.dart';

import '../theme.dart';

/// Full-screen voice listening overlay, shown while speech_to_text is active.
class VoiceOverlay extends StatefulWidget {
  const VoiceOverlay({super.key, required this.onDismiss});
  final VoidCallback onDismiss;

  @override
  State<VoiceOverlay> createState() => _VoiceOverlayState();
}

class _VoiceOverlayState extends State<VoiceOverlay>
    with SingleTickerProviderStateMixin {
  late AnimationController _pulse;

  @override
  void initState() {
    super.initState();
    _pulse = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 900),
    )..repeat(reverse: true);
  }

  @override
  void dispose() {
    _pulse.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: widget.onDismiss,
      child: Container(
        color: Colors.black.withValues(alpha: 0.55),
        child: Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              AnimatedBuilder(
                animation: _pulse,
                builder: (context2, child) => Container(
                  width: 100 + 20 * _pulse.value,
                  height: 100 + 20 * _pulse.value,
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    color: BankingTheme.brandPrimary
                        .withValues(alpha: 0.15 + 0.2 * _pulse.value),
                  ),
                  child: const Center(
                    child: Icon(Icons.mic_rounded,
                        size: 48, color: BankingTheme.brandPrimary),
                  ),
                ),
              ),
              const SizedBox(height: 32),
              const Text('Listening…',
                  style: TextStyle(
                      color: Colors.white,
                      fontSize: 22,
                      fontWeight: FontWeight.w600)),
              const SizedBox(height: 8),
              const Text('Tap anywhere to cancel',
                  style: TextStyle(color: Colors.white70, fontSize: 14)),
            ],
          ),
        ),
      ),
    );
  }
}
