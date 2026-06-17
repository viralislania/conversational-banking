import 'package:flutter/material.dart';
import 'package:genui/genui.dart';
import 'package:logging/logging.dart';

import '../../logic/models.dart';
import '../../logic/chat_store.dart';
import '../theme.dart';

final _log = Logger('MessageTile');

class MessageTile extends StatelessWidget {
  const MessageTile(this.message, this.store, {super.key});

  final BankingMessage message;
  final ChatStore store;

  @override
  Widget build(BuildContext context) {
    if (message.hasSurface) {
      return _SurfaceTile(message.surfaceId!, store);
    }
    return _TextTile(message);
  }
}

// ── Surface tile (A2UI rendered widget) ──────────────────────────────────────

class _SurfaceTile extends StatelessWidget {
  const _SurfaceTile(this.surfaceId, this.store);
  final String surfaceId;
  final ChatStore store;

  @override
  Widget build(BuildContext context) {
    final ctx = store.client.surfaceController.contextFor(surfaceId);
    _log.info('_SurfaceTile.build: surfaceId=$surfaceId ctx=$ctx');
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.symmetric(vertical: 6),
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      decoration: BoxDecoration(
        color: BankingTheme.surfaceCard,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: BankingTheme.borderSubtle),
      ),
      clipBehavior: Clip.antiAlias,
      // genui's `body` Text variant reads DefaultTextStyle; pin it dark so
      // labels never render in a washed-out grey.
      child: DefaultTextStyle.merge(
        style: const TextStyle(
          color: BankingTheme.contentPrimary,
          fontSize: 15,
          height: 1.45,
        ),
        child: Surface(
          surfaceContext: ctx,
          defaultBuilder: (_) => const Padding(
            padding: EdgeInsets.all(24),
            child: Center(
              child: SizedBox(
                width: 24,
                height: 24,
                child: CircularProgressIndicator(
                  strokeWidth: 2,
                  color: BankingTheme.brandPrimary,
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

// ── Text bubble ───────────────────────────────────────────────────────────────

class _TextTile extends StatelessWidget {
  const _TextTile(this.message);
  final BankingMessage message;

  @override
  Widget build(BuildContext context) {
    final isUser = message.isUser;
    final text   = message.text ?? '';

    return Align(
      alignment: isUser ? Alignment.centerRight : Alignment.centerLeft,
      child: Container(
        margin: const EdgeInsets.symmetric(vertical: 3),
        constraints: BoxConstraints(
          maxWidth: MediaQuery.of(context).size.width * 0.78,
        ),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        decoration: BoxDecoration(
          color: isUser ? BankingTheme.brandPrimary : BankingTheme.surfaceCard,
          border: isUser
              ? null
              : Border.all(color: BankingTheme.borderSubtle),
          borderRadius: BorderRadius.only(
            topLeft:     const Radius.circular(18),
            topRight:    const Radius.circular(18),
            bottomLeft:  Radius.circular(isUser ? 18 : 4),
            bottomRight: Radius.circular(isUser ? 4 : 18),
          ),
        ),
        child: Text(
          text,
          style: TextStyle(
            color: isUser ? Colors.white : BankingTheme.contentPrimary,
            fontSize: 15,
            height: 1.4,
          ),
        ),
      ),
    );
  }
}
