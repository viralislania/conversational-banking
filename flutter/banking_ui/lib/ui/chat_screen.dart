import 'package:flutter/material.dart';
import 'package:flutter_mobx/flutter_mobx.dart';
import 'package:speech_to_text/speech_to_text.dart';

import '../logic/chat_store.dart';
import 'theme.dart';
import 'widgets/empty_state.dart';
import 'widgets/input_bar.dart';
import 'widgets/message_tile.dart';
import 'widgets/voice_overlay.dart';

class ChatScreen extends StatefulWidget {
  const ChatScreen({
    super.key,
    this.contextLabel,
    this.initialMessage,
    this.accountLabel,
    this.onConversationStarted,
  });

  final String? contextLabel;
  final String? initialMessage;
  final String? accountLabel;
  final void Function(String message)? onConversationStarted;

  @override
  State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> {
  late final ChatStore _store;
  final _textController   = TextEditingController();
  final _scrollController = ScrollController();

  // Voice
  final SpeechToText _speech = SpeechToText();
  bool _speechAvailable = false;
  bool _isListening     = false;

  @override
  void initState() {
    super.initState();
    _store = ChatStore(onConversationStarted: widget.onConversationStarted);
    _store.messages.observe((_) => _scrollToBottom());

    _speech.initialize().then((ok) {
      if (mounted) setState(() => _speechAvailable = ok);
    });

    if (widget.initialMessage != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        _store.sendMessage(widget.initialMessage!);
      });
    }
  }

  @override
  void dispose() {
    if (_isListening) _speech.stop();
    _store.dispose();
    _textController.dispose();
    _scrollController.dispose();
    super.dispose();
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scrollController.hasClients) {
        _scrollController.animateTo(
          _scrollController.position.maxScrollExtent,
          duration: const Duration(milliseconds: 250),
          curve: Curves.easeOut,
        );
      }
    });
  }

  Future<void> _send() async {
    final text = _textController.text.trim();
    if (text.isEmpty) return;
    _textController.clear();
    await _store.sendMessage(text);
  }

  void _sendSuggestion(String text) {
    _textController.text = text;
    _send();
  }

  Future<void> _toggleVoice() async {
    if (_isListening) {
      await _speech.stop();
      setState(() => _isListening = false);
      final t = _textController.text.trim();
      if (t.isNotEmpty) _send();
      return;
    }
    setState(() => _isListening = true);
    await _speech.listen(
      onResult: (result) {
        setState(() {
          _textController.text = result.recognizedWords;
        });
        if (result.finalResult) {
          _speech.stop();
          setState(() => _isListening = false);
          final t = _textController.text.trim();
          if (t.isNotEmpty) _send();
        }
      },
      listenOptions: SpeechListenOptions(
        listenMode: ListenMode.dictation,
        cancelOnError: true,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: BankingTheme.surfaceBackground,
      appBar: _buildAppBar(context),
      body: Stack(
        children: [
          Column(
            children: [
              Observer(
                builder: (_) => _store.errorMessage != null
                    ? _ErrorBanner(
                        message: _store.errorMessage!,
                        onDismiss: _store.clearError,
                      )
                    : const SizedBox.shrink(),
              ),
              Expanded(
                child: Observer(
                  builder: (_) => _store.messages.isEmpty
                      ? EmptyState(onSuggestionTap: _sendSuggestion)
                      : ListView.builder(
                          controller: _scrollController,
                          padding: const EdgeInsets.symmetric(
                            horizontal: 12,
                            vertical: 12,
                          ),
                          itemCount: _store.messages.length,
                          itemBuilder: (_, i) => MessageTile(
                            _store.messages[i],
                            _store,
                          ),
                        ),
                ),
              ),
              Observer(
                builder: (_) => InputBar(
                  controller: _textController,
                  isProcessing: _store.isProcessing,
                  onSend: _send,
                  isListening: _isListening,
                  onMicTap: _speechAvailable ? _toggleVoice : null,
                ),
              ),
            ],
          ),
          if (_isListening)
            VoiceOverlay(onDismiss: _toggleVoice),
        ],
      ),
    );
  }

  PreferredSizeWidget _buildAppBar(BuildContext context) {
    return AppBar(
      backgroundColor: BankingTheme.surfaceCard,
      elevation: 0,
      scrolledUnderElevation: 1,
      leading: IconButton(
        icon: const Icon(Icons.arrow_back_rounded),
        color: BankingTheme.contentPrimary,
        onPressed: () => Navigator.of(context).maybePop(),
      ),
      title: Row(
        children: [
          Container(
            width: 36,
            height: 36,
            decoration: BoxDecoration(
              color: BankingTheme.brandPrimary.withValues(alpha: 0.08),
              shape: BoxShape.circle,
            ),
            child: const Icon(
              Icons.account_balance_rounded,
              size: 18,
              color: BankingTheme.brandPrimary,
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                const Text(
                  'Banking Assistant',
                  style: TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w600,
                    color: BankingTheme.contentPrimary,
                  ),
                ),
                if (widget.contextLabel != null || widget.accountLabel != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 1),
                    child: Row(
                      children: [
                        if (widget.contextLabel != null) ...[
                          Container(
                            padding: const EdgeInsets.symmetric(
                                horizontal: 7, vertical: 1),
                            decoration: BoxDecoration(
                              color: BankingTheme.surfaceSubtle,
                              borderRadius: BorderRadius.circular(6),
                            ),
                            child: Text(
                              widget.contextLabel!,
                              style: const TextStyle(
                                fontSize: 11,
                                fontWeight: FontWeight.w600,
                                color: BankingTheme.brandPrimary,
                              ),
                            ),
                          ),
                          if (widget.accountLabel != null)
                            const SizedBox(width: 6),
                        ],
                        if (widget.accountLabel != null)
                          Text(
                            widget.accountLabel!,
                            style: const TextStyle(
                              fontSize: 11,
                              color: BankingTheme.contentSecondary,
                            ),
                          ),
                      ],
                    ),
                  ),
              ],
            ),
          ),
        ],
      ),
      actions: [
        Observer(
          builder: (_) => _store.isProcessing
              ? const Padding(
                  padding: EdgeInsets.only(right: 16),
                  child: SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(
                      strokeWidth: 2,
                      color: BankingTheme.brandPrimary,
                    ),
                  ),
                )
              : const SizedBox.shrink(),
        ),
      ],
    );
  }
}

// ── Error banner ──────────────────────────────────────────────────────────────

class _ErrorBanner extends StatelessWidget {
  const _ErrorBanner({required this.message, required this.onDismiss});

  final String message;
  final VoidCallback onDismiss;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      color: BankingTheme.statusDanger.withValues(alpha: 0.08),
      child: Row(
        children: [
          const Icon(Icons.error_outline_rounded,
              size: 16, color: BankingTheme.statusDanger),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              message,
              style: const TextStyle(
                  color: BankingTheme.statusDanger, fontSize: 13),
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
            ),
          ),
          TextButton(
            onPressed: onDismiss,
            style: TextButton.styleFrom(
                foregroundColor: BankingTheme.statusDanger,
                padding: const EdgeInsets.symmetric(horizontal: 8)),
            child: const Text('Dismiss', style: TextStyle(fontSize: 12)),
          ),
        ],
      ),
    );
  }
}
