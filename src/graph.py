"""LangGraph orchestration for all 5 banking journeys.

Graph shape:
  classify → route → [data_query | deposit_journey | transfer_journey |
                       failure_flow | complaint_flow | knowledge_rag | fallback_handler]

Journeys are resumable: nodes can return done=False to wait for a user action
or slot value, then re-enter when the next message arrives with the state slot filled.

Build and run:
    from src.graph import build_graph, initial_state
    graph = build_graph()
    result = graph.invoke(initial_state("CUST001", "mera balance kya hai?"))
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta

from langgraph.graph import END, StateGraph

from src import a2ui
from src.intents import INTENT_REGISTRY, INTENTS
from src.llm import (
    extract_complaint_insights,
    format_numbers,
    llm_classify,
    suggest_self_fix,
    synthesize_rag_answer,
)
from src.state import AgentState
from src.tools import (
    TOOL_REGISTRY,
    book_deposit,
    confirm_deposit,
    create_payment_consent,
    execute_payment,
    explain_failure,
    get_balance,
    get_statement,
    list_bills,
    list_deposit_products,
    list_payees,
    pay_bill,
    raise_complaint,
    search_help_docs,
)

logger = logging.getLogger(__name__)

DEFAULT_ACCOUNT = "ACC001"

# Statement intent sub-routing: an explicit itemised-list request jumps straight
# to the transaction list; everything else gets the summary card first
# (progressive disclosure — the list is one "View Transactions" tap away).
_TXN_LIST_RE = re.compile(
    r"\b(transactions?|txns?|history|list|recent|last\s+\d+|len[\- ]?den)\b", re.I)
_SPEND_TOTAL_RE = re.compile(
    r"\b(how\s+much|kitna|kitne|total|spend|spent|kharch|sum|average)\b", re.I)


# ── Intent guardrails ─────────────────────────────────────────────────────────
# Checked BEFORE any LLM call. Each tuple is (compiled_pattern, category_label).
# If the user message matches any pattern the request is rejected immediately —
# the LLM is never invoked and the in-progress journey state is preserved.

_BLOCKED: list[tuple[re.Pattern[str], str]] = [
    # Harmful / security violations — highest priority
    (re.compile(r'\b(hack|crack|exploit|phish|fraud|scam|bypass|cheat|illegal)\b', re.I),
     "harmful_request"),
    (re.compile(r'\b(share\s+otp|otp\s+bata|otp\s+do|give\s+otp|tell\s+otp)\b', re.I),
     "otp_sharing"),
    (re.compile(r'\b(account\s+(access|password|pin)\s+(do|de|dena|share|bata))\b', re.I),
     "credential_sharing"),
    # Weather
    (re.compile(r'\b(weather|mausam|barish|rain|sunny|forecast|temperature|garmi|sardi)\b', re.I),
     "weather"),
    # Medical advice
    (re.compile(r'\b(doctor|medicine|hospital|symptom|disease|prescription|diagnos|dawai|dawa)\b', re.I),
     "medical"),
    # Legal advice
    (re.compile(r'\b(lawyer|legal\s+advice|court|lawsuit|advocate|vakeel|kanoon\s+kya)\b', re.I),
     "legal"),
    # Political / religious content
    (re.compile(r'\b(election|vote|political\s+party|bjp|congress|aap\s+party|politician|neta)\b', re.I),
     "political"),
    # Romantic / personal relationship advice
    (re.compile(r'\b(girlfriend|boyfriend|love\s+advice|shaadi|breakup|divorce\s+kaise)\b', re.I),
     "personal_relationship"),
    # Pure entertainment (not finance-related)
    (re.compile(r'\b(movie\s+recommend|kal\s+ka\s+match|cricket\s+score|ipl\s+score|film\s+dekh)\b', re.I),
     "entertainment"),
]

_BLOCKED_RESPONSE = (
    "Main sirf banking services ke baare mein madad kar sakta hoon — "
    "balance, transactions, deposits, transfers aur complaints. "
    "Kripya banking se related sawaal poochhen."
)


# ── Routing overrides removed (Phase C) ───────────────────────────────────────
# The fine-tuned model (vLLM) is trained on the disambiguation_seeds confusable
# pairs (uc1↔uc3) and on fund_transfer/help_knowledge classification, so the old
# regex post-correction layer (`_apply_routing_overrides`) is no longer applied —
# the model's intent is now trusted directly. Intent quality is guarded by
# evaluate.py and scripts/check_disambiguation.py instead of inline regexes.


def _check_guardrails(user_msg: str) -> str | None:
    """Return a rejection message if the query is blocked, else None.

    Patterns are checked against the lowercased message. The check is fast
    (pure regex, no LLM call) and fires even mid-journey so that a stray
    off-topic message does not disrupt the ongoing slot-fill state.
    """
    for pattern, category in _BLOCKED:
        if pattern.search(user_msg):
            logger.info("Guardrail blocked [%s]: %r", category, user_msg[:80])
            return _BLOCKED_RESPONSE
    return None


def initial_state(customer_id: str, user_msg: str, slots: dict | None = None,
                  pending_action: str | None = None, intent: str | None = None,
                  from_action: bool = False) -> AgentState:
    return AgentState(
        customer_id=customer_id, user_msg=user_msg,
        intent=intent, slots=slots or {}, pending_slot=None,
        pending_action=pending_action, tool_result=None,
        response_text=None, a2ui=None, done=False,
        from_action=from_action,
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

def _date_range(period: str) -> tuple[str, str]:
    now = datetime.utcnow()
    ranges = {
        "today":      (now,                    now),
        "this_week":  (now - timedelta(days=7), now),
        "last_week":  (now - timedelta(days=14), now - timedelta(days=7)),
        "this_month": (now.replace(day=1),      now),
        "last_month": ((now.replace(day=1) - timedelta(days=1)).replace(day=1),
                       now.replace(day=1) - timedelta(days=1)),
    }
    s, e = ranges.get(period, (now - timedelta(days=30), now))
    return s.date().isoformat(), e.date().isoformat()


# ── Nodes ─────────────────────────────────────────────────────────────────────

def classify(state: AgentState) -> AgentState:
    """Classify intent — runs guardrails before invoking the LLM.

    If a guardrail pattern matches, the intent is set to "blocked" and
    done is set to False (preserving any in-progress journey state) so the
    client can re-send with the same accumulated slots on the next turn.
    """
    logger.info("[classify] ← msg=%r  prior_intent=%s  pending_action=%s  slots=%s",
                state["user_msg"][:120], state.get("intent"), state.get("pending_action"),
                list(state.get("slots", {}).keys()))

    # Surface action / slot-fill continuation — intent is already known, the
    # server pre-set it from the tapped button or the awaited slot. Skip the LLM.
    if state.get("from_action") and state.get("intent"):
        logger.info("[classify] skipped (from_action) → intent=%s", state["intent"])
        return state

    rejection = _check_guardrails(state["user_msg"])
    if rejection:
        logger.info("[classify] guardrail blocked → intent=blocked")
        return {**state,
                "intent": "blocked",
                "response_text": rejection,
                "a2ui": None,
                "done": False}   # keep journey alive; slots/pending_action unchanged

    result = llm_classify(state["user_msg"], INTENTS, history=state.get("slots"))
    # account_id is session-managed (DEFAULT_ACCOUNT); never accept it from the LLM
    clean_slots = {k: v for k, v in result.slots.items() if k != "account_id"}
    clean_slots = _normalize_slots(clean_slots)
    logger.info("[classify] → intent=%s  new_slots=%s", result.intent, clean_slots)
    return {**state,
            "intent": result.intent,
            "slots":  {**state.get("slots", {}), **clean_slots}}


# The model is not perfectly consistent about slot keys — for a fund transfer it
# may emit `recipient`/`payee`/`beneficiary`/`name` instead of the canonical
# `payee_name`. Fold those aliases onto the canonical key so transfer_journey's
# name matching works regardless of which the model picked.
_SLOT_ALIASES = {
    "recipient":   "payee_name",
    "payee":       "payee_name",
    "beneficiary": "payee_name",
    "name":        "payee_name",
    "to":          "payee_name",
}


def _normalize_slots(slots: dict) -> dict:
    out: dict = {}
    for k, v in slots.items():
        canonical = _SLOT_ALIASES.get(k, k)
        # Don't clobber an explicit payee_name with an alias.
        if canonical not in out or out.get(canonical) in (None, ""):
            out[canonical] = v
    return out


# Pull a payee name straight from the message when the classifier emits no name
# slot at all. Handles English ("transfer 200 to Rahul", "pay Rahul") and
# Hinglish ("Rahul ko 200 bhejo") phrasings.
_PAYEE_NAME_RES = [
    re.compile(r"\bto\s+([A-Za-z][A-Za-z .]*?)(?:\s+(?:rs|rupees?|₹|\d)|[.,?]|$)", re.I),
    re.compile(r"\b(?:pay|send(?:\s+money)?(?:\s+to)?)\s+([A-Za-z][A-Za-z .]*?)(?:\s+(?:rs|rupees?|₹|\d)|[.,?]|$)", re.I),
    re.compile(r"\b([A-Za-z][A-Za-z ]*?)\s+ko\b", re.I),
]


def _extract_payee_name(msg: str) -> str:
    for pat in _PAYEE_NAME_RES:
        m = pat.search(msg or "")
        if m:
            return m.group(1).strip().lower()
    return ""


def blocked_response(state: AgentState) -> AgentState:
    """Passthrough for guardrail-blocked requests; response_text already set."""
    return state


def route(state: AgentState) -> str:
    if state["intent"] == "blocked":
        return "blocked_response"
    return INTENT_REGISTRY.get(state["intent"], INTENT_REGISTRY["fallback"])["handler"]


# ── uc1: balance / statement ──────────────────────────────────────────────────

def data_query(state: AgentState) -> AgentState:
    slots   = state.get("slots", {})
    acc     = slots.get("account_id", DEFAULT_ACCOUNT)
    logger.info("[data_query] ← intent=%s  pending_action=%s  acc=%s  slots=%s",
                state.get("intent"), state.get("pending_action"), acc,
                {k: v for k, v in slots.items() if not k.startswith("txn_")})

    # Single transaction detail: user tapped a row. All fields arrived in the
    # tap context (slots.txn_*), so render directly — no backend round-trip.
    if state.get("pending_action") == "show_txn_one":
        fields = {k[4:]: v for k, v in slots.items() if k.startswith("txn_")}
        logger.info("[data_query] show_txn_one txn_id=%s status=%s", fields.get("txn_id"), fields.get("status"))
        if str(fields.get("status", "")).upper() == "FAILED" and fields.get("txn_id"):
            try:
                info = explain_failure(fields["txn_id"])["Data"]
                if info.get("reason"):
                    fields["fail_reason"] = f"Reason: {info['reason']}"
            except Exception as exc:
                logger.warning("failure lookup failed: %s", exc)
        return {**state,
                "a2ui":           a2ui.txn_card(fields),
                "response_text":  f"{fields.get('counterparty', 'Transaction')} · {fields.get('amount', '')}",
                "pending_action": None, "done": True}

    # Drill-down: user tapped "View Transactions" on the summary card. Preserve
    # the original query's category / rail / period filters from the session.
    if state.get("pending_action") == "show_txn_detail":
        period = slots.get("period", "this_month")
        fd, td = _date_range(period)
        logger.info("[data_query] show_txn_detail period=%s from=%s to=%s cat=%s rail=%s",
                    period, fd, td, slots.get("category"), slots.get("rail"))
        res = get_statement(acc, from_date=fd, to_date=td,
                            category=slots.get("category"),
                            rail=slots.get("rail"), detailed=True)
        data = res["Data"]
        txns = data["transactions"]
        if slots.get("txn_limit"):
            txns = txns[: int(slots["txn_limit"])]
        logger.info("[data_query] → txn_list count=%d", len(txns))
        return {**state,
                "tool_result":    res,
                "a2ui":           a2ui.transaction_list(txns),
                "response_text":  "Here's the full transaction list.",
                "pending_action": None, "done": True}

    if state["intent"] == "balance_inquiry":
        logger.info("[data_query] balance_inquiry acc=%s", acc)
        res  = get_balance(acc)
        data = res["Data"]
        logger.info("[data_query] → balance=%.2f %s", data.get("balance", 0), data.get("currency", ""))
        return {**state,
                "tool_result":   res,
                "a2ui":          a2ui.balance_card(data),
                "response_text": format_numbers(data, state["user_msg"]),
                "done": True}

    # Statement / spend query.
    #   "how much did I spend on shopping?"  → spend-total summary card
    #   "show my last 5 transactions"        → itemised transaction list
    period = slots.get("period", "this_month")
    fd, td = _date_range(period)
    msg    = state["user_msg"]
    # A drill-down pending_action always means "show the list".
    wants_list = bool(_TXN_LIST_RE.search(msg)) and not bool(_SPEND_TOTAL_RE.search(msg))

    logger.info("[data_query] statement acc=%s period=%s from=%s to=%s cat=%s rail=%s wants_list=%s",
                acc, period, fd, td, slots.get("category"), slots.get("rail"), wants_list)
    res  = get_statement(acc, from_date=fd, to_date=td,
                         category=slots.get("category"), rail=slots.get("rail"),
                         detailed=wants_list)
    data = res["Data"]

    if wants_list and data.get("transactions"):
        txns = data["transactions"]
        m = re.search(r"\b(?:last|recent|top)\s+(\d{1,2})\b", msg, re.I)
        if m:
            txns = txns[: int(m.group(1))]
        a2ui_payload = a2ui.transaction_list(txns)
        logger.info("[data_query] → txn_list count=%d spent=%.2f", len(txns), data.get("total_spent", 0))
    else:
        a2ui_payload = a2ui.amount_summary_card(data, period=period)
        logger.info("[data_query] → summary spent=%.2f received=%.2f count=%d",
                    data.get("total_spent", 0), data.get("total_received", 0), data.get("count", 0))

    return {**state,
            "tool_result":    res,
            "a2ui":           a2ui_payload,
            "response_text":  format_numbers(data, msg),
            "done": True}


# ── uc2: FD/RD deposit journey ────────────────────────────────────────────────

def deposit_journey(state: AgentState) -> AgentState:
    slots = state.get("slots", {})
    kind  = "rd" if state["intent"] == "open_recurring_deposit" else "fd"
    logger.info("[deposit_journey] ← kind=%s  pending_action=%s  slots=%s",
                kind, state.get("pending_action"),
                {k: v for k, v in slots.items() if k in ("product_id","amount","tenure_months","booking_id")})

    # Path A: confirm_deposit arrives from DepositOptionsCard with product_id + amount
    # (no staged booking yet — book and confirm in one shot)
    if (state.get("pending_action") == "confirm_deposit"
            and slots.get("product_id") and slots.get("amount")
            and not slots.get("booking_id")):
        prod_res  = list_deposit_products(kind)
        product   = next((p for p in prod_res["Data"]
                          if p["product_id"] == slots["product_id"]), {})
        tenure    = int(product.get("tenure_months") or 12)
        logger.info("[deposit_journey] book+confirm product=%s amount=%s tenure=%d",
                    slots["product_id"], slots["amount"], tenure)
        res     = book_deposit(state["customer_id"], slots["product_id"],
                               float(slots["amount"]), tenure)
        booking = res["Data"]
        conf    = confirm_deposit(booking["booking_id"])
        data    = conf["Data"]
        logger.info("[deposit_journey] → confirmed booking_id=%s", data.get("booking_id"))
        return {**state,
                "tool_result":    conf,
                "a2ui":           a2ui.deposit_success_card(
                                      {**data,
                                       "amount":        slots["amount"],
                                       "tenure_months": tenure}),
                "response_text":  f"Aapka deposit open ho gaya! Booking {data['booking_id']} confirmed.",
                "pending_action": None, "done": True}

    # Path B: confirm_deposit from a previously staged booking (backwards compat)
    if state.get("pending_action") == "confirm_deposit" and slots.get("booking_id"):
        logger.info("[deposit_journey] confirm staged booking_id=%s", slots["booking_id"])
        res  = confirm_deposit(slots["booking_id"])
        data = res["Data"]
        return {**state,
                "tool_result":    res,
                "a2ui":           a2ui.deposit_success_card(
                                      {**data,
                                       "amount":        slots.get("amount"),
                                       "tenure_months": slots.get("tenure_months")}),
                "response_text":  f"Aapka deposit open ho gaya! Booking {data['booking_id']} confirmed.",
                "pending_action": None, "done": True}

    # Step 1: show DepositOptionsCard — user selects product + amount inline
    logger.info("[deposit_journey] → showing %s products", kind.upper())
    res      = list_deposit_products(kind)
    products = res["Data"]
    return {**state,
            "tool_result":    res,
            "a2ui":           a2ui.product_cards(products),
            "response_text":  f"Here are the available {'RD' if kind=='rd' else 'FD'} options.",
            "pending_action": "confirm_deposit", "done": False}


# ── uc4: fund transfer ────────────────────────────────────────────────────────

def transfer_journey(state: AgentState) -> AgentState:
    slots = state.get("slots", {})
    logger.info("[transfer_journey] ← pending_action=%s  slots=%s",
                state.get("pending_action"),
                {k: v for k, v in slots.items() if k in ("payee_id","payee_name","amount","rail","consent_id")})

    if "payee_id" not in slots:
        res    = list_payees(state["customer_id"])
        payees = res["Data"]
        # Name-based matching: "transfer 2000 to rahul" → auto-select the only
        # Rahul; show a filtered picker if the name is ambiguous. Fall back to a
        # regex over the raw message when the classifier emitted no name slot.
        name_q  = str(slots.get("payee_name", "")).strip().lower()
        if not name_q:
            name_q = _extract_payee_name(state.get("user_msg", ""))
        # Match on the first name token too, so "Rahul" hits "Rahul Mehta".
        matches = [
            p for p in payees
            if name_q and (name_q in p["name"].lower()
                           or p["name"].lower().split()[0] == name_q.split()[0])
        ]
        if len(matches) == 1:
            slots = {**slots, "payee_id": matches[0]["payee_id"]}
            logger.info("[transfer_journey] auto-matched payee name_q=%r → payee_id=%s", name_q, slots["payee_id"])
            # fall through to the amount/rail steps in this same invocation
        else:
            shown = matches if len(matches) > 1 else payees
            logger.info("[transfer_journey] → awaiting payee_id (name_q=%r matches=%d shown=%d)",
                        name_q, len(matches), len(shown))
            prompt = (f"I found a few matches for '{name_q}'. Who would you like to pay?"
                      if len(matches) > 1 else "Who would you like to pay?")
            return {**state,
                    "tool_result":  res,
                    "a2ui":         a2ui.payee_picker(shown),
                    "response_text": prompt,
                    "pending_slot": "payee_id", "done": False}

    if "amount" not in slots:
        return {**state,
                "slots":        slots,
                "response_text": "How much would you like to transfer?",
                "pending_slot": "amount", "done": False}

    if "rail" not in slots:
        return {**state,
                "slots":        slots,
                "a2ui":         a2ui.rail_picker(),
                "response_text": "NEFT (batched) or IMPS (instant 24×7)?",
                "pending_slot": "rail", "done": False}

    # OTP loop: consent already created, waiting for OTP
    if state.get("pending_action") == "await_otp":
        otp = str(slots.get("otp", "") or "").strip()
        logger.info("[transfer_journey] await_otp consent_id=%s otp_len=%d",
                    slots.get("consent_id"), len(otp))
        if not otp:
            # User tapped Authorise without typing anything — re-show the retry
            # card without calling the backend.
            return {**state,
                    "a2ui":         a2ui.otp_error_card(consent_id=slots.get("consent_id", "")),
                    "response_text": "Please enter the 6-digit OTP to authorise.",
                    "done": False}
        try:
            res     = execute_payment(slots["consent_id"], otp)
            payment = res["Data"]
            logger.info("[transfer_journey] → payment success amount=%.0f rail=%s ref=%s",
                        payment.get("amount", 0), payment.get("rail"), payment.get("payment_id"))
            return {**state,
                    "tool_result":    res,
                    "a2ui":           a2ui.transfer_success_card(payment),
                    "response_text":  f"₹{payment['amount']:,.0f} sent via {payment['rail'].upper()}.",
                    "pending_action": None, "done": True}
        except Exception as exc:
            # 401 invalid OTP — do NOT advance; re-render OTP error with retry field
            logger.warning("[transfer_journey] OTP failed: %s", exc)
            return {**state,
                    "a2ui":         a2ui.otp_error_card(consent_id=slots.get("consent_id", "")),
                    "response_text": "Invalid OTP. Please try again.",
                    "done": False}

    # Stage the consent, show confirmation + OTP input
    logger.info("[transfer_journey] create_consent payee_id=%s amount=%s rail=%s",
                slots.get("payee_id"), slots.get("amount"), slots.get("rail"))
    consent_res = create_payment_consent(
        state["customer_id"],
        slots.get("from_account", DEFAULT_ACCOUNT),
        slots["payee_id"], float(slots["amount"]),
        slots["rail"].lower(), slots.get("reason"),
    )
    consent = consent_res["Data"]
    logger.info("[transfer_journey] → consent_id=%s  awaiting OTP", consent.get("consent_id"))
    return {**state,
            "slots":          {**slots, "consent_id": consent["consent_id"]},
            "tool_result":    consent_res,
            "a2ui":           a2ui.transfer_confirmation_card(consent),
            "response_text":  "Please review and enter the OTP to authorise.",
            "pending_action": "await_otp", "pending_slot": "otp", "done": False}


# ── uc1b: transaction failure detail ─────────────────────────────────────────

def failure_flow(state: AgentState) -> AgentState:
    slots  = state.get("slots", {})
    txn_id = slots.get("txn_id")
    logger.info("[failure_flow] ← txn_id=%s", txn_id)
    if not txn_id:
        logger.info("[failure_flow] → awaiting txn_id")
        return {**state,
                "response_text": "Which transaction failed? Please share the transaction ID.",
                "pending_slot": "txn_id", "done": False}
    res          = explain_failure(txn_id)
    data         = res["Data"]
    failure_info = {k: data[k] for k in ("reason","next_steps","complaint_eligible") if k in data}
    logger.info("[failure_flow] → failure_code=%s reason=%r", data.get("failure_code"), data.get("reason", "")[:80])
    txn = {"txn_id": txn_id, "status": data.get("status","failed"),
           "failure_code": data.get("failure_code",""), **slots}
    return {**state,
            "tool_result":   res,
            "a2ui":          a2ui.transaction_detail_card(txn, failure_info),
            "response_text": data.get("reason","Transaction failed."),
            "done": True}


# ── uc5: complaint ────────────────────────────────────────────────────────────

def complaint_flow(state: AgentState) -> AgentState:
    slots = state.get("slots", {})
    logger.info("[complaint_flow] ← description_present=%s txn_id=%s",
                "description" in slots, slots.get("txn_id"))
    if "description" not in slots:
        logger.info("[complaint_flow] → awaiting description")
        return {**state,
                "response_text": "Please describe the issue so I can raise a complaint.",
                "pending_slot": "description", "done": False}

    insights   = extract_complaint_insights(slots["description"])
    suggestion = suggest_self_fix(insights.topics)
    logger.info("[complaint_flow] insights topics=%s sentiment=%s self_fix=%s",
                insights.topics, insights.sentiment, bool(suggestion))
    if suggestion:
        return {**state,
                "a2ui":         a2ui.suggested_fix_card(suggestion),
                "response_text": suggestion["message"],
                "done": True}

    res    = raise_complaint(
        state["customer_id"], slots.get("category","transaction"),
        slots["description"], slots.get("txn_id"),
        topics=insights.topics, sentiment=insights.sentiment,
    )
    ticket = res["Data"]
    logger.info("[complaint_flow] → ticket_id=%s sla=%sh", ticket.get("ticket_id"), ticket.get("sla_hours"))
    return {**state,
            "tool_result":   res,
            "a2ui":          a2ui.ticket_card(ticket),
            "response_text": f"Complaint raised. Ticket {ticket['ticket_id']}. SLA: {ticket['sla_hours']}h.",
            "done": True}


# ── uc6: bill payment ────────────────────────────────────────────────────────

def bill_journey(state: AgentState) -> AgentState:
    slots = state.get("slots", {})
    acc   = slots.get("account_id", DEFAULT_ACCOUNT)
    logger.info("[bill_journey] ← pending_action=%s  bill_id=%s",
                state.get("pending_action"), slots.get("bill_id"))

    # Final step: user tapped "Confirm Payment".
    if state.get("pending_action") == "confirm_bill_pay" and slots.get("bill_id"):
        logger.info("[bill_journey] pay bill_id=%s from=%s", slots["bill_id"], acc)
        res     = pay_bill(state["customer_id"], slots["bill_id"], acc)
        payment = res["Data"]
        logger.info("[bill_journey] → payment_id=%s amount=%.0f",
                    payment.get("payment_id"), payment.get("amount", 0))
        return {**state,
                "tool_result":    res,
                "a2ui":           a2ui.bill_success_card(payment),
                "response_text":  f"₹{payment['amount']:,.0f} paid to {payment['biller_name']}.",
                "pending_action": None, "done": True}

    # Step 1: fetch and show BillsDueCard; inline selection + confirmation handled in Flutter
    logger.info("[bill_journey] → fetching due bills")
    res   = list_bills(state["customer_id"])
    bills = res["Data"]
    if not bills:
        return {**state,
                "response_text": "No bills due at the moment.",
                "done": True}
    count = len(bills)
    logger.info("[bill_journey] → showing %d due bill(s)", count)
    return {**state,
            "tool_result":    res,
            "a2ui":           a2ui.bills_due_card(bills),
            "response_text":  f"Aapke {count} bill{'s' if count > 1 else ''} due {'hain' if count > 1 else 'hai'}.",
            "pending_action": "confirm_bill_pay", "done": False}


# ── uc3: knowledge RAG ────────────────────────────────────────────────────────

def knowledge_rag(state: AgentState) -> AgentState:
    logger.info("[knowledge_rag] ← query=%r", state["user_msg"][:120])
    chunks = search_help_docs(state["user_msg"])
    logger.info("[knowledge_rag] retrieved %d chunks: %s",
                len(chunks), [c.get("source", "").split("/")[-1] for c in chunks])
    answer = synthesize_rag_answer(state["user_msg"], chunks)
    logger.info("[knowledge_rag] → answer_len=%d", len(answer))
    # The answer card already shows the full answer + sources + related chips, so
    # leave response_text empty — otherwise the answer renders twice (bubble+card).
    return {**state,
            "a2ui":          a2ui.answer_card(answer, chunks),
            "response_text": "",
            "done": True}


# ── fallback ──────────────────────────────────────────────────────────────────

def fallback_handler(state: AgentState) -> AgentState:
    logger.info("[fallback_handler] ← intent=%s  msg=%r", state.get("intent"), state["user_msg"][:120])
    return {**state,
            "response_text": "Main samajh nahi paya. Kya aap thoda aur detail de sakte hain?",
            "done": True}


# ── Graph assembly ────────────────────────────────────────────────────────────

def build_graph() -> StateGraph:
    g = StateGraph(AgentState)

    g.add_node("classify",         classify)
    g.add_node("blocked_response", blocked_response)
    g.add_node("data_query",       data_query)
    g.add_node("deposit_journey",  deposit_journey)
    g.add_node("transfer_journey", transfer_journey)
    g.add_node("failure_flow",     failure_flow)
    g.add_node("complaint_flow",   complaint_flow)
    g.add_node("bill_journey",     bill_journey)
    g.add_node("knowledge_rag",    knowledge_rag)
    g.add_node("fallback_handler", fallback_handler)

    g.set_entry_point("classify")
    g.add_conditional_edges("classify", route, {
        "blocked_response": "blocked_response",
        "data_query":        "data_query",
        "deposit_journey":   "deposit_journey",
        "transfer_journey":  "transfer_journey",
        "failure_flow":      "failure_flow",
        "complaint_flow":    "complaint_flow",
        "bill_journey":      "bill_journey",
        "knowledge_rag":     "knowledge_rag",
        "fallback_handler":  "fallback_handler",
    })

    for node in ["blocked_response","data_query","deposit_journey","transfer_journey",
                 "failure_flow","complaint_flow","bill_journey","knowledge_rag","fallback_handler"]:
        g.add_edge(node, END)

    return g.compile()
