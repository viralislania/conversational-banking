export 'items/balance_summary_card.dart';
export 'items/transfer_options_card.dart';
export 'items/transfer_review_card.dart';
export 'items/auth_otp_card.dart';
export 'items/deposit_options_card.dart';
export 'items/knowledge_answer_card.dart';
export 'items/statement_summary_card.dart';
export 'items/statement_list_card.dart';
export 'items/support_ticket_card.dart';
export 'items/bills_due_card.dart';

import 'package:genui/genui.dart';

import 'items/balance_summary_card.dart';
import 'items/transfer_options_card.dart';
import 'items/transfer_review_card.dart';
import 'items/auth_otp_card.dart';
import 'items/deposit_options_card.dart';
import 'items/knowledge_answer_card.dart';
import 'items/statement_summary_card.dart';
import 'items/statement_list_card.dart';
import 'items/support_ticket_card.dart';
import 'items/bills_due_card.dart';

// catalogId must match Python's CATALOG_ID in src/a2ui.py
const String _kAgentCatalogId =
    'https://a2ui.org/specification/v0_9/catalogs/basic/catalog.json';

abstract final class BankingCatalog {
  BankingCatalog._();

  static Catalog asCatalog() => BasicCatalogItems.asCatalog().copyWith(
        catalogId: _kAgentCatalogId,
        newItems: [
          balanceSummaryCard,
          transferOptionsCard,
          transferReviewCard,
          authOtpCard,
          depositOptionsCard,
          knowledgeAnswerCard,
          statementSummaryCard,
          statementListCard,
          supportTicketCard,
          billsDueCard,
        ],
      );
}
