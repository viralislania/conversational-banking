#!/usr/bin/env python3
"""
generate_traces.py — Generate multi-turn journey traces for all 5 banking journeys.

Produces JSONL training examples that cover:
  UC1  balance + drill-down to transaction list
  UC2  FD / RD opening (multi-turn slot fill)
  UC3  knowledge / RAG answers with source citation
  UC4  fund transfer + OTP SCA loop
  UC5  complaint filing with insight extraction

Each trace is a full assistant-side conversation: system prompt → user turns →
assistant JSON (ask / tool_call) → mock tool result → format response.

The teacher LLM is only used to vary the *user* side (paraphrases in EN/HI/Hinglish).
All agent responses and tool payloads are deterministic templates derived from
the seed data and the mock backend — the model MUST learn to copy these exactly.

Run:
  AUG_BASE_URL=http://localhost:8001/v1 AUG_MODEL=Qwen/Qwen2.5-7B-Instruct \\
      python -m src.generate_traces [--journeys uc1,uc2,uc3,uc4,uc5] \\
                                    [--count 200] [--out data/traces.jsonl]
"""
from __future__ import annotations

import argparse, json, os, random, re, time
from typing import Any

random.seed(0)

BASE_URL = os.environ.get("AUG_BASE_URL",  "http://localhost:8001/v1")
MODEL    = os.environ.get("AUG_MODEL",     "out/bank-8b-merged")
PROVIDER = os.environ.get("AUG_PROVIDER",  "vllm")

# ── LLM helpers ───────────────────────────────────────────────────────────────

def call_llm(prompt: str) -> str:
    if PROVIDER == "gemini":
        return _gemini(prompt)
    return _vllm(prompt)


def _vllm(prompt: str) -> str:
    import requests
    r = requests.post(f"{BASE_URL}/chat/completions", json={
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.9, "max_tokens": 512,
    }, timeout=90)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _gemini(prompt: str) -> str:
    from google import genai
    from google.genai import types as gt
    client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY", ""))
    resp = client.models.generate_content(
        model="gemini-2.0-flash", contents=prompt,
        config=gt.GenerateContentConfig(temperature=0.9),
    )
    return resp.text


_VARY_TMPL = """\
Rewrite the following Indian banking customer message into {n} natural variations \
in {lang}. Keep the meaning and any numbers EXACTLY the same. Vary only phrasing \
and style. Return ONLY a JSON array of strings.

Original: {text}"""


def vary(text: str, n: int = 3, lang: str = "Hinglish (Roman script)") -> list[str]:
    try:
        raw = call_llm(_VARY_TMPL.format(n=n, lang=lang, text=text))
        raw = re.sub(r"```(json)?", "", raw).strip()
        m = re.search(r"\[.*\]", raw, re.DOTALL)
        if not m:
            return [text]
        arr = json.loads(m.group(0))
        return [s.strip() for s in arr if isinstance(s, str) and s.strip()] or [text]
    except Exception:
        return [text]


# ── Mock backend fixtures ──────────────────────────────────────────────────────

BALANCE_RESULT = {
    "account_id":    "ACC001",
    "account_type":  "savings",
    "nickname":      "Savings",
    "masked_number": "••1234",
    "balance":       84250.0,
    "currency":      "INR",
}

TXN_LIST = [
    {"txn_id": "TXN001", "date": "2025-06-13", "amount": -850, "merchant": "Swiggy",
     "category": "food", "rail": "UPI", "status": "success"},
    {"txn_id": "TXN002", "date": "2025-06-12", "amount": -5000, "merchant": "Rahul Mehta",
     "category": "transfer", "rail": "IMPS", "status": "failed"},
    {"txn_id": "TXN003", "date": "2025-06-11", "amount": -1200, "merchant": "BigBasket",
     "category": "shopping", "rail": "card", "status": "success"},
    {"txn_id": "TXN004", "date": "2025-06-10", "amount": 50000, "merchant": "Salary",
     "category": "salary", "rail": "NEFT", "status": "success"},
    {"txn_id": "TXN005", "date": "2025-06-09", "amount": -3500, "merchant": "Electricity Board",
     "category": "bills", "rail": "NEFT", "status": "success"},
]

STATEMENT_RESULT = {
    "total_debit": 7840, "total_credit": 50000,
    "prev_period_spent": 8910, "pct_change": -12,
    "transactions": TXN_LIST,
    "from_date": "2025-06-06", "to_date": "2025-06-13",
}

FD_PRODUCTS = [
    {"product_id": "FDP001", "name": "Short-Term FD", "rate": 6.5, "tenure_months": 6,
     "min_amount": 10000, "max_amount": 1000000},
    {"product_id": "FDP002", "name": "Standard FD",   "rate": 7.1, "tenure_months": 12,
     "min_amount": 10000, "max_amount": 5000000},
    {"product_id": "FDP003", "name": "Long-Term FD",  "rate": 7.4, "tenure_months": 36,
     "min_amount": 25000, "max_amount": 10000000},
]

PAYEES = [
    {"payee_id": "PAY001", "name": "Rahul Mehta",   "bank": "HDFC Bank"},
    {"payee_id": "PAY002", "name": "Priya Sharma",  "bank": "SBI"},
    {"payee_id": "PAY003", "name": "Ankit Gupta",   "bank": "ICICI Bank"},
]

TRANSFER_CONSENT = {
    "consent_id": "CNS001", "amount": 5000,
    "payee_name": "Rahul Mehta", "rail": "IMPS",
    "otp_required": True, "status": "pending",
}

COMPLAINT_RESULT = {
    "ticket_id": "CMP3F9A21", "status": "open",
    "sla_hours": 48, "category": "transaction",
    "description": "IMPS transfer failed but amount was debited",
}

RAG_CHUNKS = {
    "neft_imps": [
        {"source": "fund_transfer_neft_vs_imps.md",
         "text": "NEFT: settlement in batches every 30 min, ₹2.50–₹25 fee. "
                 "IMPS: real-time 24×7, ₹5–₹15 fee, up to ₹2 lakh per txn. "
                 "Prefer IMPS for urgent transfers ≤ ₹2L, NEFT for larger amounts."},
    ],
    "fd_rates": [
        {"source": "how_to_open_fd.md",
         "text": "Current FD rates: 6.5% for 6 months, 7.1% for 12 months, "
                 "7.4% for 36 months. Minimum deposit ₹10,000. "
                 "Interest paid at maturity for tenure ≤ 12 months; quarterly otherwise."},
    ],
    "kyc": [
        {"source": "kyc_requirements.md",
         "text": "KYC documents: Aadhaar card (mandatory), PAN card (mandatory for deposits > ₹50,000), "
                 "passport-size photo, address proof (electricity bill / rental agreement)."},
    ],
}


# ── Journey builders ──────────────────────────────────────────────────────────
# Each builder returns a list[dict] in messages format — a complete trace.
# User turns are placeholders; caller replaces them with LLM paraphrases.

def _j(role: str, content: Any) -> dict:
    return {"role": role, "content": content if isinstance(content, str)
            else json.dumps(content, ensure_ascii=False)}


CLASSIFY_SYSTEM = (
    "You are a banking assistant. Classify the user's intent into one of: "
    "balance_inquiry, account_statement, open_fixed_deposit, open_recurring_deposit, "
    "open_savings, fund_transfer, transaction_failure, raise_complaint, help_knowledge, fallback. "
    "Extract any slots present. Respond ONLY with JSON: {\"intent\": ..., \"slots\": {...}}."
)

FORMAT_SYSTEM = (
    "You are a friendly Indian banking assistant. Format the tool result as a brief, "
    "clear response in the same language as the user (EN/HI/Hinglish). "
    "Use ONLY numbers from the Data field — never invent figures."
)


def build_uc1_balance(user_msg: str) -> list[dict]:
    """UC1-A: balance inquiry — classify → get_balance → format."""
    return [
        _j("system",    CLASSIFY_SYSTEM),
        _j("user",      user_msg),
        _j("assistant", {"intent": "balance_inquiry", "slots": {}}),
        _j("tool",      {"Data": BALANCE_RESULT}),
        _j("system",    FORMAT_SYSTEM),
        _j("assistant", f"Aapke Savings ••1234 mein ₹84,250 available hai."),
    ]


def build_uc1_drilldown(user_msg: str) -> list[dict]:
    """UC1-B: statement + transaction drill-down."""
    return [
        _j("system",    CLASSIFY_SYSTEM),
        _j("user",      user_msg),
        _j("assistant", {"intent": "account_statement", "slots": {"period": "this_week"}}),
        _j("tool",      {"Data": STATEMENT_RESULT}),
        _j("system",    FORMAT_SYSTEM),
        _j("assistant",
           "Is hafte ₹7,840 kharch hua — pichle hafte se 12% kam. "
           "Sabse bada kharch: Electricity Board ₹3,500, BigBasket ₹1,200, Swiggy ₹850."),
    ]


def build_uc2_fd_slot_fill(user_msg: str, filled: dict | None = None) -> list[dict]:
    """UC2: FD slot-fill — one step of the multi-turn chain."""
    filled = filled or {}
    required = {"product_id", "amount", "tenure_months"}
    missing  = required - set(filled.keys())

    fd_sys = (
        f"You are a banking assistant guiding an FD booking. "
        f"Required slots: product_id, amount, tenure_months. "
        + (f"Already filled: {json.dumps(filled)}. " if filled else "")
        + "Ask for ONE missing slot at a time. When all slots are filled, emit a tool_call. "
        "Respond ONLY with JSON: {\"action\": \"ask\", \"slot\": ..., \"message\": ...} "
        "or {\"action\": \"tool_call\", \"tool\": \"book_fd\", \"args\": {...}}."
    )

    if not missing:
        target = {
            "action": "tool_call", "tool": "book_fd",
            "args": {**filled},
        }
    elif "product_id" in missing:
        target = {
            "action": "ask", "slot": "product_id",
            "message": (
                "Sure! Hamare paas teen FD options hain:\n"
                "• Short-Term (6.5%, 6 months) — FDP001\n"
                "• Standard (7.1%, 12 months) — FDP002\n"
                "• Long-Term (7.4%, 36 months) — FDP003\n"
                "Aap kaunsa lena chahenge?"
            ),
        }
    elif "amount" in missing:
        target = {
            "action": "ask", "slot": "amount",
            "message": "Aap kitni rakam jama karna chahenge? (minimum ₹10,000)",
        }
    else:
        target = {
            "action": "ask", "slot": "tenure_months",
            "message": "Kitne mahine ke liye FD rakhna chahenge?",
        }

    return [
        _j("system",    fd_sys),
        _j("user",      user_msg),
        _j("assistant", target),
    ]


def build_uc2_fd_confirm(user_msg: str, args: dict) -> list[dict]:
    """UC2: After tool_call — mock FD booking result → format response."""
    prod = next((p for p in FD_PRODUCTS if p["product_id"] == args.get("product_id")), FD_PRODUCTS[1])
    maturity = int(args.get("amount", 50000) * (1 + prod["rate"] / 100 * prod["tenure_months"] / 12))
    result = {
        "fd_id": "FD2025001", "status": "success",
        "product": prod["name"], "rate": prod["rate"],
        "amount": args.get("amount", 50000),
        "tenure_months": prod["tenure_months"],
        "maturity_amount": maturity,
        "maturity_date": "2026-06-13",
    }
    return [
        _j("tool",      {"Data": result}),
        _j("system",    FORMAT_SYSTEM),
        _j("assistant",
           f"Aapki {prod['name']} successfully book ho gayi hai! "
           f"₹{args.get('amount', 50000):,} ka FD {prod['rate']}% p.a. par {prod['tenure_months']} mahine ke liye. "
           f"Maturity amount: ₹{maturity:,} on 13 Jun 2026."),
    ]


def build_uc3_knowledge(user_msg: str, topic: str = "neft_imps") -> list[dict]:
    """UC3: Knowledge RAG — classify → search_help_docs → synthesize answer."""
    chunks = RAG_CHUNKS.get(topic, RAG_CHUNKS["fd_rates"])
    rag_sys = (
        "Answer the user's question using ONLY the provided document excerpts. "
        "Cite the source filename. If the answer is not in the excerpts, say so concisely."
    )
    answer_map = {
        "neft_imps": (
            "NEFT aur IMPS dono money transfer ke liye use hote hain:\n"
            "• NEFT: batch processing (har 30 min), fee ₹2.50–₹25, bade amounts ke liye.\n"
            "• IMPS: real-time 24×7, fee ₹5–₹15, ≤ ₹2 lakh tak urgent transfers ke liye.\n"
            "(Source: fund_transfer_neft_vs_imps.md)"
        ),
        "fd_rates": (
            "Current FD rates: 6.5% (6 months), 7.1% (12 months), 7.4% (36 months). "
            "Minimum ₹10,000. Interest at maturity (≤12m) or quarterly.\n"
            "(Source: how_to_open_fd.md)"
        ),
        "kyc": (
            "KYC ke liye chahiye: Aadhaar card, PAN card (₹50k+ deposits ke liye), "
            "photo, aur address proof (electricity bill ya rental agreement).\n"
            "(Source: kyc_requirements.md)"
        ),
    }
    return [
        _j("system",    CLASSIFY_SYSTEM),
        _j("user",      user_msg),
        _j("assistant", {"intent": "help_knowledge", "slots": {}}),
        _j("tool",      chunks),
        _j("system",    rag_sys),
        _j("assistant", answer_map.get(topic, answer_map["fd_rates"])),
    ]


def build_uc4_transfer(user_msg: str, payee_name: str = "Rahul Mehta", amount: int = 5000) -> list[dict]:
    """UC4: Fund transfer — classify → consent → OTP → execute."""
    classify_target = {
        "intent": "fund_transfer",
        "slots": {"payee_name": payee_name, "amount": amount, "rail": "IMPS"},
    }
    consent = {**TRANSFER_CONSENT, "amount": amount, "payee_name": payee_name}
    execute_result = {
        "txn_id": "TXN999", "status": "success",
        "amount": amount, "payee": payee_name,
        "rail": "IMPS", "timestamp": "2025-06-13T14:22:00",
    }
    return [
        _j("system",    CLASSIFY_SYSTEM),
        _j("user",      user_msg),
        _j("assistant", classify_target),
        # Consent card shown to user; they confirm
        _j("tool",      {"Data": consent}),
        _j("system",    FORMAT_SYSTEM),
        _j("assistant",
           f"₹{amount:,} {payee_name} ko IMPS se bhejne ke liye OTP enter karein. "
           "6-digit OTP aapke registered mobile par bheja gaya hai."),
        # OTP turn
        _j("user",      "123456"),
        _j("assistant", {"action": "tool_call", "tool": "execute_transfer",
                         "args": {"consent_id": "CNS001", "otp": "123456"}}),
        _j("tool",      {"Data": execute_result}),
        _j("system",    FORMAT_SYSTEM),
        _j("assistant",
           f"₹{amount:,} successfully transfer ho gaya {payee_name} ko via IMPS. "
           "Transaction ID: TXN999."),
    ]


def build_uc4_otp_fail(user_msg: str) -> list[dict]:
    """UC4: OTP wrong — 401 loop, do NOT advance."""
    return [
        _j("system",    CLASSIFY_SYSTEM),
        _j("user",      user_msg),
        _j("assistant", {"intent": "fund_transfer",
                         "slots": {"payee_name": "Rahul Mehta", "amount": 5000, "rail": "IMPS"}}),
        _j("tool",      {"Data": TRANSFER_CONSENT}),
        _j("system",    FORMAT_SYSTEM),
        _j("assistant",
           "₹5,000 Rahul Mehta ko bhejne ke liye OTP enter karein."),
        _j("user",      "999999"),
        _j("assistant", {"action": "tool_call", "tool": "execute_transfer",
                         "args": {"consent_id": "CNS001", "otp": "999999"}}),
        # 401 — must NOT advance; ask for OTP again
        _j("tool",      {"error": "401", "message": "Invalid OTP"}),
        _j("system",    FORMAT_SYSTEM),
        _j("assistant",
           "OTP galat hai. Please sahi 6-digit OTP enter karein. "
           "Aapke registered mobile par fir se OTP bheja gaya hai."),
    ]


def build_uc5_complaint(user_msg: str) -> list[dict]:
    """UC5: Complaint — classify → extract insights → raise_complaint tool call → format."""
    insight_sys = (
        "Extract complaint topics and sentiment. "
        "Return ONLY JSON: {\"topics\": [...], \"sentiment\": \"angry\"|\"frustrated\"|\"neutral\"}"
    )
    insight_result = {
        "topics": ["failed_transfer", "debited_amount"],
        "sentiment": "frustrated",
    }
    return [
        _j("system",    CLASSIFY_SYSTEM),
        _j("user",      user_msg),
        _j("assistant", {"intent": "raise_complaint",
                         "slots": {"description": user_msg}}),
        _j("system",    insight_sys),
        _j("tool",      {"Data": insight_result}),
        _j("assistant", {"action": "tool_call", "tool": "raise_complaint",
                         "args": {"category": "transaction",
                                  "txn_id": "TXN002",
                                  "description": "Amount debited but IMPS transfer failed",
                                  "topics": ["failed_transfer", "debited_amount"],
                                  "sentiment": "frustrated"}}),
        _j("tool",      {"Data": COMPLAINT_RESULT}),
        _j("system",    FORMAT_SYSTEM),
        _j("assistant",
           "Aapki complaint register ho gayi hai. Ticket ID: CMP3F9A21. "
           "Hamar team 48 ghante mein resolve karegi. Inconvenience ke liye sorry."),
    ]


# ── Seed user messages for each journey ──────────────────────────────────────

SEEDS: dict[str, list[tuple[str, dict]]] = {
    "uc1_balance": [
        ("What's my account balance?", {}),
        ("Mera balance kya hai?", {}),
        ("Balance check karna hai", {}),
        ("Kitna paisa hai mere account mein?", {}),
    ],
    "uc1_statement": [
        ("Is hafte kitna kharch hua?", {}),
        ("Show me this week's transactions", {}),
        ("Last week ka statement dikhao", {}),
        ("Monthly spending kitna raha?", {}),
    ],
    "uc2_fd_empty": [
        ("FD kholni hai", {}),
        ("I want to open a fixed deposit", {}),
        ("Fixed deposit ke liye apply karna hai", {}),
        ("Term deposit open karna chahta hoon", {}),
    ],
    "uc2_fd_with_product": [
        ("Standard FD mein invest karna hai", {"product_id": "FDP002"}),
        ("Short-Term FD lena hai ek saal ke liye", {"product_id": "FDP001"}),
    ],
    "uc2_fd_all_slots": [
        ("Standard FD mein 1 lakh daalna hai 12 mahine ke liye",
         {"product_id": "FDP002", "amount": 100000, "tenure_months": 12}),
        ("Book me a 50000 FD for 6 months",
         {"product_id": "FDP001", "amount": 50000, "tenure_months": 6}),
    ],
    "uc3_neft_imps": [
        ("NEFT aur IMPS mein kya difference hai?", {"topic": "neft_imps"}),
        ("Which is faster — NEFT or IMPS?", {"topic": "neft_imps"}),
        ("Transfer ke liye NEFT ya IMPS use karna chahiye?", {"topic": "neft_imps"}),
    ],
    "uc3_fd_rates": [
        ("FD pe kitna interest milta hai?", {"topic": "fd_rates"}),
        ("What are the current FD rates?", {"topic": "fd_rates"}),
        ("FD ki minimum duration kya hai?", {"topic": "fd_rates"}),
    ],
    "uc3_kyc": [
        ("Savings account kholne ke liye kya documents chahiye?", {"topic": "kyc"}),
        ("KYC ke liye kya chahiye?", {"topic": "kyc"}),
        ("What documents do I need to open an account?", {"topic": "kyc"}),
    ],
    "uc4_transfer": [
        ("Rahul ko 5000 bhejna hai", {"payee_name": "Rahul Mehta", "amount": 5000}),
        ("Transfer ₹2000 to Priya", {"payee_name": "Priya Sharma", "amount": 2000}),
        ("Send 3000 rupees to Ankit via IMPS", {"payee_name": "Ankit Gupta", "amount": 3000}),
    ],
    "uc4_otp_fail": [
        ("Rahul ko paisa bhejna hai, OTP aaya nahi sahi", {}),
        ("Wrong OTP enter kar diya, ab kya karein?", {}),
    ],
    "uc5_complaint": [
        ("Mera transfer fail ho gaya lekin paisa kat gaya",   {}),
        ("IMPS failed but amount was debited",                 {}),
        ("Complaint file karni hai — money debited no credit", {}),
        ("Paise gaye account se par recipient ko mila nahi",   {}),
    ],
}

# ── Builder dispatch ──────────────────────────────────────────────────────────

def build_trace(journey: str, user_msg: str, ctx: dict) -> list[dict] | None:
    if journey == "uc1_balance":
        return build_uc1_balance(user_msg)
    if journey == "uc1_statement":
        return build_uc1_drilldown(user_msg)
    if journey == "uc2_fd_empty":
        return build_uc2_fd_slot_fill(user_msg, {})
    if journey == "uc2_fd_with_product":
        return build_uc2_fd_slot_fill(user_msg, {"product_id": ctx.get("product_id", "FDP002")})
    if journey == "uc2_fd_all_slots":
        trace = build_uc2_fd_slot_fill(
            user_msg,
            {"product_id": ctx.get("product_id", "FDP002"),
             "amount": ctx.get("amount", 100000),
             "tenure_months": ctx.get("tenure_months", 12)},
        )
        trace += build_uc2_fd_confirm(
            user_msg,
            {"product_id": ctx.get("product_id", "FDP002"),
             "amount": ctx.get("amount", 100000),
             "tenure_months": ctx.get("tenure_months", 12)},
        )
        return trace
    if journey in ("uc3_neft_imps", "uc3_fd_rates", "uc3_kyc"):
        return build_uc3_knowledge(user_msg, ctx.get("topic", "neft_imps"))
    if journey == "uc4_transfer":
        return build_uc4_transfer(
            user_msg,
            payee_name=ctx.get("payee_name", "Rahul Mehta"),
            amount=ctx.get("amount", 5000),
        )
    if journey == "uc4_otp_fail":
        return build_uc4_otp_fail(user_msg)
    if journey == "uc5_complaint":
        return build_uc5_complaint(user_msg)
    return None


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--journeys", default="all",
                        help="Comma-separated journey keys or 'all'")
    parser.add_argument("--count", type=int, default=200,
                        help="Target examples per journey (via paraphrases)")
    parser.add_argument("--out", default="data/clean_data/traces.jsonl")
    parser.add_argument("--langs", default="Hinglish,English,Hindi",
                        help="Paraphrase languages (comma-separated)")
    parser.add_argument("--no-paraphrase", action="store_true",
                        help="Use seed user messages only, no LLM paraphrases")
    args = parser.parse_args()

    journeys = list(SEEDS.keys()) if args.journeys == "all" \
        else [j.strip() for j in args.journeys.split(",")]
    langs = [l.strip() for l in args.langs.split(",")]

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    written = 0
    seen: set[str] = set()

    with open(args.out, "w", encoding="utf-8") as fout:
        for journey in journeys:
            seeds = SEEDS.get(journey, [])
            if not seeds:
                print(f"  unknown journey: {journey}; skipping")
                continue

            per_seed = max(1, args.count // len(seeds))
            print(f"journey={journey}  seeds={len(seeds)}  target_per_seed={per_seed}")

            for seed_msg, ctx in seeds:
                # Collect user messages: original + paraphrases
                user_msgs = [seed_msg]
                if not args.no_paraphrase and per_seed > 1:
                    for lang in langs:
                        n = max(1, per_seed // len(langs))
                        paraphrases = vary(seed_msg, n, lang)
                        user_msgs.extend(paraphrases)
                        time.sleep(0.05)

                for u_msg in user_msgs[:per_seed]:
                    if u_msg in seen:
                        continue
                    seen.add(u_msg)
                    trace = build_trace(journey, u_msg, ctx)
                    if trace is None:
                        continue
                    ex = {"messages": trace, "_journey": journey}
                    fout.write(json.dumps(ex, ensure_ascii=False) + "\n")
                    written += 1

    print(f"\nwrote {written} journey traces → {args.out}")
    print("Add to training set with:")
    print(f"  cat {args.out} >> data/clean_data/train.jsonl")


if __name__ == "__main__":
    main()
