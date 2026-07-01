"""A2UI v0.9 payload builders — Design System v2 (custom catalog items).

Each builder emits:
  - createSurface   (binds catalogId)
  - updateComponents (single custom CatalogItem with ALL data embedded in props)

Data is embedded directly in the component props (not via updateDataModel path refs)
because each turn creates a uniquified surface, so the component definition is
always fresh and path ref indirection adds no value.

Call to_parts() to wrap message dicts into A2A DataParts for the wire.
"""
from __future__ import annotations

from datetime import datetime

from a2a.types import Part
from a2ui.a2a.parts import A2UI_MIME_TYPE, create_a2ui_part  # noqa: F401
from a2ui.basic_catalog.provider import BasicCatalog
from a2ui.schema.constants import VERSION_0_9

_catalog_schema = BasicCatalog.get_config(VERSION_0_9).provider.load()
CATALOG_ID: str = _catalog_schema["catalogId"]


def to_parts(msgs: list[dict]) -> list[Part]:
    """Wrap A2UI message dicts into a2a DataParts tagged application/json+a2ui."""
    return [create_a2ui_part(m) for m in msgs]


# ── Protocol primitives ───────────────────────────────────────────────────────

def _cs(surface_id: str) -> dict:
    return {"version": "v0.9", "createSurface": {
        "surfaceId": surface_id, "catalogId": CATALOG_ID,
        "sendDataModel": False,
    }}


def _uc(surface_id: str, components: list[dict]) -> dict:
    return {"version": "v0.9", "updateComponents": {
        "surfaceId": surface_id, "components": components,
    }}


# ── Formatting helpers ────────────────────────────────────────────────────────

def _fmt_inr(amount: float | int) -> str:
    return f"₹{amount:,.0f}"


def _fmt_date(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        return datetime.fromisoformat(iso[:10]).strftime("%-d %b")
    except Exception:
        return iso[:10]


def _txn_meta(t: dict) -> str:
    cat  = t.get("category", "")
    rail = t.get("rail", "").upper()
    date = _fmt_date(t.get("created_at"))
    return " · ".join(filter(None, [cat.capitalize() if cat else None, rail, date]))


# ── uc1: Balance ──────────────────────────────────────────────────────────────

def balance_card(data: dict, surface_id: str = "balance") -> list[dict]:
    nickname = data.get("nickname") or data.get("account_type", "Savings").capitalize()
    masked   = data.get("masked_number") or f"••{str(data.get('account_id', ''))[-4:]}"
    comp = {
        "id":            "root",
        "component":     "BalanceSummaryCard",
        "account_label": f"{nickname} {masked}",
        "balance":       _fmt_inr(data.get("balance", 0)),
    }
    return [_cs(surface_id), _uc(surface_id, [comp])]


# ── uc1: Statement summary ────────────────────────────────────────────────────

_PERIOD_LABEL = {
    "today":      "today",
    "this_week":  "this week",
    "last_week":  "last week",
    "this_month": "this month",
    "last_month": "last month",
}


def amount_summary_card(data: dict, period: str | None = None,
                        surface_id: str = "stmt_summary") -> list[dict]:
    spent   = data.get("total_spent", 0)
    count   = data.get("count", 0)
    when    = _PERIOD_LABEL.get(period or "", "recently")
    cat     = data.get("category") or data.get("rail")
    period_label = (f"{cat.capitalize()} · " if cat else "") + when.capitalize()
    pct     = data.get("pct_change")
    pct_str = (f"{'↑' if pct > 0 else '↓'}{abs(pct)}%") if pct is not None else ""
    comp = {
        "id":          "root",
        "component":   "StatementSummaryCard",
        "period":      period_label,
        "total_spent": _fmt_inr(spent),
        "txn_count":   str(count),
        "change_pct":  pct_str,
        "change_dir":  "up" if (pct or 0) > 0 else "down",
    }
    return [_cs(surface_id), _uc(surface_id, [comp])]


# ── uc1: Transaction list ─────────────────────────────────────────────────────

def transaction_list(transactions: list[dict], surface_id: str = "txn_list") -> list[dict]:
    items = []
    for t in transactions:
        sign   = "−" if t.get("direction") == "debit" else "+"
        failed = t.get("status") == "failed"
        items.append({
            "txn_id":   t["txn_id"],
            "merchant": t.get("counterparty", ""),
            "date":     _fmt_date(t.get("created_at")),
            "amount":   "Failed" if failed else f"{sign}{_fmt_inr(t['amount'])}",
            "status":   t.get("status", "success"),
            "category": t.get("category", ""),
            "note":     t.get("reference_no", ""),
        })
    comp = {
        "id":           "root",
        "component":    "StatementListCard",
        "transactions": items,
    }
    return [_cs(surface_id), _uc(surface_id, [comp])]


# ── uc1: Transaction detail (fallback for show_txn_one action) ────────────────

_TXN_DETAIL_ROWS = ["Amount", "Status", "Rail", "Counterparty", "Date", "Reference"]

_TXN_DETAIL_COMPS = [
    {"id": "root", "component": "Card",   "child": "col"},
    {"id": "col",  "component": "Column",
     "children": ["hdg"] + [f"r_{k.lower()}" for k in _TXN_DETAIL_ROWS] + ["fail_reason"]},
    {"id": "hdg",  "component": "Text",   "text": {"path": "/heading"}, "variant": "h3"},
    *[comp
      for k in _TXN_DETAIL_ROWS
      for comp in [
          {"id": f"r_{k.lower()}",   "component": "Row",  "justify": "spaceBetween",
           "children": [f"lbl_{k.lower()}", f"val_{k.lower()}"]},
          {"id": f"lbl_{k.lower()}", "component": "Text", "text": k, "variant": "caption"},
          {"id": f"val_{k.lower()}", "component": "Text", "text": {"path": f"/{k.lower()}"}},
      ]],
    {"id": "fail_reason", "component": "Text", "text": {"path": "/fail_reason"}, "variant": "caption"},
]


def _udm(surface_id: str, path: str, value: object) -> dict:
    return {"version": "v0.9", "updateDataModel": {
        "surfaceId": surface_id, "path": path, "value": value,
    }}


def txn_card(fields: dict, surface_id: str = "txn_detail") -> list[dict]:
    cs = {"version": "v0.9", "createSurface": {
        "surfaceId": surface_id, "catalogId": CATALOG_ID, "sendDataModel": True}}
    dm = {
        "heading":      fields.get("counterparty") or "Transaction",
        "amount":       fields.get("amount", ""),
        "status":       (fields.get("status") or "").upper(),
        "rail":         (fields.get("rail") or "").upper() or "—",
        "counterparty": fields.get("counterparty", ""),
        "date":         fields.get("date", ""),
        "reference":    fields.get("reference") or "—",
        "fail_reason":  fields.get("fail_reason", ""),
    }
    return [cs, _uc(surface_id, _TXN_DETAIL_COMPS), _udm(surface_id, "/", dm)]


def transaction_detail_card(txn: dict, failure_info: dict | None = None,
                             surface_id: str = "txn_detail") -> list[dict]:
    sign = "−" if txn.get("direction") == "debit" else "+"
    cs = {"version": "v0.9", "createSurface": {
        "surfaceId": surface_id, "catalogId": CATALOG_ID, "sendDataModel": True}}
    dm = {
        "heading":      txn.get("counterparty", "Transaction"),
        "amount":       f"{sign}{_fmt_inr(txn.get('amount', 0))}",
        "status":       txn.get("status", "").upper(),
        "rail":         txn.get("rail", "").upper(),
        "counterparty": txn.get("counterparty", ""),
        "date":         _fmt_date(txn.get("created_at")),
        "reference":    txn.get("reference_no", ""),
        "fail_reason":  f"Reason: {failure_info['reason']}" if failure_info else "",
    }
    comps = list(_TXN_DETAIL_COMPS)
    if failure_info and failure_info.get("complaint_eligible"):
        comps[1]["children"].append("btn_complaint")  # type: ignore[index]
        from a2ui.a2a.parts import create_a2ui_part  # already imported at top
        btn: dict = {
            "id": "btn_complaint", "component": "Button",
            "child": "btn_complaint_lbl",
            "action": {"event": {"name": "raise_complaint",
                                  "context": {"txn_id": txn["txn_id"]}}},
        }
        comps += [btn, {"id": "btn_complaint_lbl", "component": "Text", "text": "Raise Complaint"}]
    return [cs, _uc(surface_id, comps), _udm(surface_id, "/", dm)]


# ── uc2: Deposits — product list ──────────────────────────────────────────────

def product_cards(products: list[dict], surface_id: str = "deposit_products") -> list[dict]:
    """Emit DepositOptionsCard with all products + inline confirmation section."""
    items = []
    for p in products:
        min_k = p["min_amount"] / 1000
        max_k = p["max_amount"] / 1000
        range_ = (f"₹{min_k:.0f}k–₹{max_k:.0f}k" if max_k < 10000
                  else f"₹{min_k:.0f}k–₹{p['max_amount'] / 100000:.0f}L")
        items.append({
            "id":            p["product_id"],
            "name":          p["name"],
            "duration":      f"{p['tenure_months']} months",
            "range":         range_,
            "rate":          str(p["interest_rate"]),
            "rate_f":        float(p["interest_rate"]),
            "tenure_months": p["tenure_months"],
        })
    comp = {
        "id":        "root",
        "component": "DepositOptionsCard",
        "items":     items,
        "principal": "₹1,00,000",
    }
    return [_cs(surface_id), _uc(surface_id, [comp])]


def deposit_success_card(booking: dict, surface_id: str = "dep_success") -> list[dict]:
    amt = booking.get("amount")
    mv  = booking.get("maturity_value")
    comps = [
        {"id": "root",   "component": "Card",   "child": "col"},
        {"id": "col",    "component": "Column", "children": ["ico", "hdg", "amount", "ref"], "align": "center"},
        {"id": "ico",    "component": "Icon",   "name": "check"},
        {"id": "hdg",    "component": "Text",   "text": "Deposit Opened", "variant": "h3"},
        {"id": "amount", "component": "Text",   "text": _fmt_inr(amt) if amt else "Deposit confirmed", "variant": "h2"},
        {"id": "ref",    "component": "Text",
         "text": (f"Matures at {_fmt_inr(mv)} · Booking {booking.get('booking_id', '')}"
                  if mv else f"Booking {booking.get('booking_id', '')}"),
         "variant": "caption"},
    ]
    return [_cs(surface_id), _uc(surface_id, comps)]


# ── uc3: Knowledge RAG ────────────────────────────────────────────────────────

_RELATED_MAP: dict[str, list[str]] = {
    "how_to_open_fd":             ["How is FD interest taxed?", "Penalty for breaking an FD?"],
    "how_to_open_rd":             ["What if I miss an RD instalment?"],
    "safe_upi_practices":         ["Daily UPI limit?", "How to block a UPI PIN?"],
    "fund_transfer_neft_vs_imps": ["NEFT vs IMPS charges?", "RTGS kab use karein?"],
    "kyc_requirements":           ["How long does KYC take?", "Can I do video KYC?"],
    "fees_and_charges":           ["ATM withdrawal charges?", "Cheque bounce fee?"],
}


def _derive_related(chunks: list[dict]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for c in chunks[:2]:
        key = c.get("source", "").replace("src/backend/docs/", "").replace(".md", "")
        for q in _RELATED_MAP.get(key, []):
            if q not in seen and len(result) < 3:
                seen.add(q)
                result.append(q)
    return result


def answer_card(answer: str, chunks: list[dict], surface_id: str = "rag_answer") -> list[dict]:
    sources = [
        c["source"].replace("src/backend/docs/", "").replace(".md", "").replace("_", " ").title()
        for c in chunks
    ]
    comp = {
        "id":               "root",
        "component":        "KnowledgeAnswerCard",
        "answer":           answer,
        "sources":          sources,
        "related_questions": _derive_related(chunks),
    }
    return [_cs(surface_id), _uc(surface_id, [comp])]


# ── uc4: Fund Transfer — payee list ──────────────────────────────────────────

_PAYEE_LIST_COMPS = [
    {"id": "root",         "component": "Column", "children": ["hdg", "list"]},
    {"id": "hdg",          "component": "Text",   "text": "Who would you like to pay?", "variant": "h3"},
    {"id": "list",         "component": "List",   "direction": "vertical", "align": "stretch",
     "children": {"componentId": "payee-row-tpl", "path": "/items"}},
    {"id": "payee-row-tpl","component": "Button", "child": "payee-inner",
     "variant": "borderless",
     "action": {"event": {"name": "select_payee", "context": {"payee_id": {"path": "payee_id"}}}}},
    {"id": "payee-inner",  "component": "Row",    "children": ["payee-ico", "payee-info"]},
    {"id": "payee-ico",    "component": "Icon",   "name": "person"},
    {"id": "payee-info",   "component": "Column", "children": ["payee-name", "payee-acct"]},
    {"id": "payee-name",   "component": "Text",   "text": {"path": "name"}},
    {"id": "payee-acct",   "component": "Text",   "text": {"path": "acct_label"}, "variant": "caption"},
]


def payee_picker(payees: list[dict], surface_id: str = "payee_picker") -> list[dict]:
    cs = {"version": "v0.9", "createSurface": {
        "surfaceId": surface_id, "catalogId": CATALOG_ID, "sendDataModel": True}}
    items = [
        {
            "payee_id":   p["payee_id"],
            "name":       p["name"],
            "acct_label": f"••{p.get('account_number', '')[-4:]} · {p.get('ifsc', '')[:8]}",
        }
        for p in payees
    ]
    return [cs, _uc(surface_id, _PAYEE_LIST_COMPS), _udm(surface_id, "/items", items)]


def rail_picker(surface_id: str = "rail_picker") -> list[dict]:
    """Emit TransferOptionsCard — NEFT/IMPS local selector."""
    comp = {
        "id":             "root",
        "component":      "TransferOptionsCard",
        "default_option": "imps",
    }
    return [_cs(surface_id), _uc(surface_id, [comp])]


def transfer_confirmation_card(consent: dict, surface_id: str = "xfer_confirm") -> list[dict]:
    """Emit TransferReviewCard (details) + AuthOtpCard (OTP input) as two surfaces."""
    payee    = consent.get("payee", {})
    from_acc = consent.get("from_account", "")
    demo_otp = consent.get("_demo_otp", "")

    review_comp = {
        "id":            "root",
        "component":     "TransferReviewCard",
        "from_label":    f"Savings ••{from_acc[-4:]}" if from_acc else "Savings",
        "to_label":      f"{payee.get('name', '')} ••{str(payee.get('account_number', ''))[-4:]}",
        "amount":        _fmt_inr(consent["amount"]),
        "transfer_type": consent.get("rail", "").upper(),
        "reason":        consent.get("reason") or "—",
    }

    otp_comp = {
        "id":            "root",
        "component":     "AuthOtpCard",
        "amount_label":  _fmt_inr(consent["amount"]),
        "consent_id":    consent["consent_id"],
        "demo_otp_hint": f"[Demo] OTP: {demo_otp}" if demo_otp else "",
        "error_msg":     "",
    }

    otp_sid = surface_id + "_otp"
    return [
        _cs(surface_id),     _uc(surface_id, [review_comp]),
        _cs(otp_sid),        _uc(otp_sid,    [otp_comp]),
    ]


def otp_error_card(consent_id: str = "", surface_id: str = "otp_error") -> list[dict]:
    """AuthOtpCard with error message — re-rendered on wrong OTP."""
    comp = {
        "id":            "root",
        "component":     "AuthOtpCard",
        "amount_label":  "payment",
        "consent_id":    consent_id,
        "demo_otp_hint": "",
        "error_msg":     "Invalid OTP. Please try again.",
    }
    return [_cs(surface_id), _uc(surface_id, [comp])]


_XFER_SUCCESS_COMPS = [
    {"id": "root",   "component": "Card",   "child": "col"},
    {"id": "col",    "component": "Column", "children": ["ico", "hdg", "amount", "ref"], "align": "center"},
    {"id": "ico",    "component": "Icon",   "name": "check"},
    {"id": "hdg",    "component": "Text",   "text": "Transfer Successful", "variant": "h3"},
    {"id": "amount", "component": "Text",   "text": {"path": "/amount_label"}, "variant": "h2"},
    {"id": "ref",    "component": "Text",   "text": {"path": "/ref_label"},    "variant": "caption"},
]


def transfer_success_card(payment: dict, surface_id: str = "xfer_success") -> list[dict]:
    cs = {"version": "v0.9", "createSurface": {
        "surfaceId": surface_id, "catalogId": CATALOG_ID, "sendDataModel": True}}
    dm = {
        "amount_label": f"{_fmt_inr(payment['amount'])} via {payment.get('rail', '').upper()}",
        "ref_label":    f"Ref: {payment.get('payment_id', '')}",
    }
    return [cs, _uc(surface_id, _XFER_SUCCESS_COMPS), _udm(surface_id, "/", dm)]


# ── uc5: Complaints ───────────────────────────────────────────────────────────

def ticket_card(ticket: dict, surface_id: str = "ticket") -> list[dict]:
    sla    = ticket.get("sla_hours", 48)
    status = ticket.get("status", "open")
    topics = ticket.get("topics", [])
    comp = {
        "id":          "root",
        "component":   "SupportTicketCard",
        "ticket_id":   ticket["ticket_id"],
        "status":      status,
        "sla":         f"within {sla}h",
        "txn_id":      ticket.get("txn_id") or "",
        "description": ticket.get("description") or ticket.get("note") or "",
        "topic":       topics[0].replace("_", " ").title() if topics else "",
    }
    return [_cs(surface_id), _uc(surface_id, [comp])]


def suggested_fix_card(suggestion: dict, surface_id: str = "fix_card") -> list[dict]:
    comps = [
        {"id": "root", "component": "Card",   "child": "col"},
        {"id": "col",  "component": "Column", "children": ["hdg", "msg"]},
        {"id": "hdg",  "component": "Text",   "text": "Suggested Fix", "variant": "h4"},
        {"id": "msg",  "component": "Text",   "text": suggestion.get("message", "")},
    ]
    return [_cs(surface_id), _uc(surface_id, comps)]


# ── uc6: Bill payment ─────────────────────────────────────────────────────────

def bills_due_card(bills: list[dict], surface_id: str = "bills_due") -> list[dict]:
    """Emit BillsDueCard with inline selection and payment review."""
    items = []
    for b in bills:
        cat = b.get("biller_type", "utility").lower()
        if "credit" in b.get("biller_name", "").lower():
            cat = "credit_card"
        elif "electric" in b.get("biller_name", "").lower() or "msedcl" in b.get("biller_name", "").lower():
            cat = "electricity"
        elif "gas" in b.get("biller_name", "").lower():
            cat = "gas"
        elif "water" in b.get("biller_name", "").lower():
            cat = "water"
        items.append({
            "bill_id":  b["bill_id"],
            "biller":   b["biller_name"],
            "amount":   _fmt_inr(b["amount"]),
            "due_date": _fmt_date(b.get("due_date")),
            "category": cat,
        })
    comp = {
        "id":        "root",
        "component": "BillsDueCard",
        "bills":     items,
    }
    return [_cs(surface_id), _uc(surface_id, [comp])]


_BILL_SUCCESS_COMPS = [
    {"id": "root",   "component": "Card",   "child": "col"},
    {"id": "col",    "component": "Column", "children": ["ico", "hdg", "amount", "ref"], "align": "center"},
    {"id": "ico",    "component": "Icon",   "name": "check"},
    {"id": "hdg",    "component": "Text",   "text": "Payment Successful", "variant": "h3"},
    {"id": "amount", "component": "Text",   "text": {"path": "/amount_label"}, "variant": "h2"},
    {"id": "ref",    "component": "Text",   "text": {"path": "/ref_label"},    "variant": "caption"},
]


def bill_success_card(payment: dict, surface_id: str = "bill_success") -> list[dict]:
    cs = {"version": "v0.9", "createSurface": {
        "surfaceId": surface_id, "catalogId": CATALOG_ID, "sendDataModel": True}}
    dm = {
        "amount_label": f"{_fmt_inr(payment['amount'])} paid",
        "ref_label":    f"{payment['biller_name']} · Ref: {payment.get('payment_id', '')}",
    }
    return [cs, _uc(surface_id, _BILL_SUCCESS_COMPS), _udm(surface_id, "/", dm)]


# ── Error / fallback ──────────────────────────────────────────────────────────

def error_card(message: str, surface_id: str = "error") -> list[dict]:
    comps = [
        {"id": "root", "component": "Card",   "child": "col"},
        {"id": "col",  "component": "Column", "children": ["ico", "msg"]},
        {"id": "ico",  "component": "Icon",   "name": "error"},
        {"id": "msg",  "component": "Text",   "text": message},
    ]
    return [_cs(surface_id), _uc(surface_id, comps)]
