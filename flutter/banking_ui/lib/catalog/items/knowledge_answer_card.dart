import 'package:banking_ui/ui/theme.dart';
import 'package:flutter/material.dart';
import 'package:genui/genui.dart';
import 'package:json_schema_builder/json_schema_builder.dart';

final CatalogItem knowledgeAnswerCard = CatalogItem(
  name: 'KnowledgeAnswerCard',
  dataSchema: S.object(
    description: 'RAG-backed knowledge answer with sources and related questions.',
    properties: {
      'answer':            S.string(description: 'The answer text'),
      'sources':           S.string(description: 'JSON array of source strings'),
      'related_questions': S.string(description: 'JSON array of related question strings'),
    },
    required: ['answer'],
  ),
  exampleData: [
    () => '[{"id":"root","component":"KnowledgeAnswerCard","answer":"FD minimum is ₹10,000 for 7 days to 10 years.","sources":["Fixed Deposit FAQ"],"related_questions":["What is the maximum FD amount?","Can I break FD early?"]}]',
  ],
  widgetBuilder: (ctx) {
    final d = ctx.data as Map<String, dynamic>;
    final sources  = _parseList(d['sources']);
    final related  = _parseList(d['related_questions']);
    return _KnowledgeAnswerWidget(
      answer:   d['answer'] as String? ?? '',
      sources:  sources,
      related:  related,
      onAskRelated: (q) => ctx.dispatchEvent(UserActionEvent(
        name: 'ask_related', sourceComponentId: ctx.id, context: {'question': q})),
    );
  },
);

List<String> _parseList(dynamic val) {
  if (val is List) return val.cast<String>();
  return [];
}

class _KnowledgeAnswerWidget extends StatelessWidget {
  const _KnowledgeAnswerWidget({
    required this.answer,
    required this.sources,
    required this.related,
    required this.onAskRelated,
  });
  final String answer;
  final List<String> sources;
  final List<String> related;
  final void Function(String) onAskRelated;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          decoration: BoxDecoration(
            color: BankingTheme.surfaceCard,
            borderRadius: BorderRadius.circular(18),
            border: Border.all(color: BankingTheme.borderSubtle),
          ),
          padding: const EdgeInsets.all(18),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(answer,
                  style: const TextStyle(
                      fontSize: 15, height: 1.6, color: BankingTheme.contentPrimary)),
              if (sources.isNotEmpty) ...[
                const SizedBox(height: 12),
                const Text('Sources',
                    style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600,
                        color: BankingTheme.contentSecondary)),
                const SizedBox(height: 6),
                Wrap(
                  spacing: 6,
                  runSpacing: 4,
                  children: sources.map((s) => Container(
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                    decoration: BoxDecoration(
                      color: BankingTheme.surfaceSubtle,
                      borderRadius: BorderRadius.circular(999),
                    ),
                    child: Text(s,
                        style: const TextStyle(
                            fontSize: 12, color: BankingTheme.contentSecondary)),
                  )).toList(),
                ),
              ],
            ],
          ),
        ),
        if (related.isNotEmpty) ...[
          const SizedBox(height: 10),
          const Text('Related questions',
              style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600,
                  color: BankingTheme.contentSecondary)),
          const SizedBox(height: 6),
          ...related.map((q) => Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: GestureDetector(
              onTap: () => onAskRelated(q),
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                decoration: BoxDecoration(
                  color: BankingTheme.surfaceCard,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: BankingTheme.borderSubtle),
                ),
                child: Row(
                  children: [
                    Expanded(child: Text(q,
                        style: const TextStyle(
                            fontSize: 14, color: BankingTheme.contentPrimary))),
                    const Icon(Icons.arrow_forward_ios_rounded,
                        size: 14, color: BankingTheme.contentSecondary),
                  ],
                ),
              ),
            ),
          )),
        ],
      ],
    );
  }
}
