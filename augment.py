#!/usr/bin/env python3
"""
augment.py — Expand hand-written seeds + banking77 into a full training set.

Pipeline
────────
1. Load hand-written seeds from data/*.jsonl.
2. Load banking77 — tries local banking_data/ CSV first (no network),
   then falls back to HuggingFace parquet (datasets >= 3.0; legacy scripts removed).
3. Map banking77's 77 category names to our 10-intent schema; keep only
   high-confidence mappings (BANKING77_MAP below).
4. For each classification/slot seed: ask a teacher LLM to generate N
   paraphrases in EN / HI (Devanagari) / Hinglish (Roman) — targets unchanged.
5. For banking77 examples: Hinglish paraphrases only (originals are English).
6. Validate → deduplicate → 85/15 shuffle-split →
   data/clean_data/train.jsonl + data/clean_data/eval.jsonl.

Run:
  # Teacher LLM served locally (vLLM, Ollama, etc.)
  AUG_BASE_URL=http://localhost:8001/v1 AUG_MODEL=Qwen/Qwen3-30B-A3B-Instruct-2507 \\
      python -m src.finetune.augment

  # Or with Gemini (set GEMINI_API_KEY)
  AUG_PROVIDER=gemini python -m src.finetune.augment
"""
from __future__ import annotations

import csv, glob, json, os, random, re, time
from collections import defaultdict

random.seed(42)

# ── Config ────────────────────────────────────────────────────────────────────
BASE_URL              = os.environ.get("AUG_BASE_URL",  "http://localhost:8001/v1")
MODEL                 = os.environ.get("AUG_MODEL",     "Qwen/Qwen3-30B-A3B-Instruct-2507")
PROVIDER              = os.environ.get("AUG_PROVIDER",  "vllm")   # vllm | gemini
PARAPHRASES_PER_SEED  = int(os.environ.get("PARAPHRASES_PER_SEED",  "6"))
BANKING77_PER_EXAMPLE = int(os.environ.get("BANKING77_PER_EXAMPLE", "2"))
# Max augmented examples per intent label across ALL sources (seeds + paraphrases + banking77).
# Seeds themselves are always kept; only paraphrased copies are capped.
# Default 30: balances the 10-intent schema without under-representing rare intents.
MAX_PER_INTENT        = int(os.environ.get("MAX_PER_INTENT",        "30"))
# Must match only seed files — NOT data/train.jsonl or data/eval.jsonl.
# Using *_seeds.jsonl prevents re-augmenting previously generated output on
# every run, which would compound class imbalance exponentially.
SEED_GLOB             = os.environ.get("SEED_GLOB",     "data/*_seeds.jsonl")
BANKING_DATA_DIR      = os.environ.get("BANKING_DATA_DIR", "banking_data")
OUT_DIR               = os.environ.get("OUT_DIR",       "data/clean_data")
INCLUDE_BANKING77     = os.environ.get("INCLUDE_BANKING77", "1") != "0"

ALLOWED_INTENTS = {
    "open_fixed_deposit", "open_recurring_deposit", "open_savings",
    "account_statement", "balance_inquiry",
    "transaction_failure", "raise_complaint",
    "fund_transfer", "help_knowledge", "fallback",
}

LANG_MIX = [
    "English",
    "Hindi (Devanagari script)",
    "Hinglish (Hindi-English code-mixed, Roman script)",
]

CLASSIFY_SYSTEM = (
    "You are a banking assistant. Classify the user's intent into one of: "
    + ", ".join(sorted(ALLOWED_INTENTS))
    + ". Extract any slots present. "
    "Respond ONLY with JSON: {\"intent\": ..., \"slots\": {...}}."
)

# ── banking77 → our intent mapping ────────────────────────────────────────────
# Only keep intents that clearly map to our schema; discard card/PIN/KYC
# journeys not present in our banking POC.
BANKING77_MAP: dict[str, str] = {
    # balance_inquiry
    "balance_not_updated_after_bank_transfer":          "balance_inquiry",
    "balance_not_updated_after_cheque_or_cash_deposit": "balance_inquiry",
    "refund_not_showing_up":                            "balance_inquiry",

    # account_statement
    "pending_card_payment":                             "account_statement",
    "pending_cash_withdrawal":                          "account_statement",
    "pending_top_up":                                   "account_statement",
    "pending_transfer":                                 "account_statement",

    # fund_transfer
    "transfer_into_account":                            "fund_transfer",
    "topping_up_by_card":                               "fund_transfer",
    "receiving_money":                                  "fund_transfer",

    # transaction_failure
    "card_payment_not_recognised":                      "transaction_failure",
    "cash_withdrawal_not_recognised":                   "transaction_failure",
    "contactless_not_working":                          "transaction_failure",
    "declined_card_payment":                            "transaction_failure",
    "declined_cash_withdrawal":                         "transaction_failure",
    "declined_transfer":                                "transaction_failure",
    "direct_debit_payment_not_recognised":              "transaction_failure",
    "failed_transfer":                                  "transaction_failure",
    "top_up_failed":                                    "transaction_failure",
    "top_up_reverted":                                  "transaction_failure",
    "transfer_not_received_by_recipient":               "transaction_failure",
    "virtual_card_not_working":                         "transaction_failure",
    "why_is_my_card_not_working":                       "transaction_failure",
    "reverted_card_payment":                            "transaction_failure",

    # raise_complaint
    "card_payment_fee_charged":                         "raise_complaint",
    "extra_charge_on_statement":                        "raise_complaint",
    "compromised_card":                                 "raise_complaint",
    "lost_or_stolen_card":                              "raise_complaint",
    "pin_blocked":                                      "raise_complaint",
    "request_refund":                                   "raise_complaint",
    "transaction_charged_twice":                        "raise_complaint",
    "transfer_fee_charged":                             "raise_complaint",
    "wrong_amount_of_cash_received":                    "raise_complaint",
    "wrong_exchange_rate_for_cash_withdrawal":          "raise_complaint",

    # help_knowledge
    "country_support":                                  "help_knowledge",
    "disposable_card_limits":                           "help_knowledge",
    "exchange_charge":                                  "help_knowledge",
    "exchange_rate":                                    "help_knowledge",
    "fiat_currency_support":                            "help_knowledge",
    "supported_cards_and_currencies":                   "help_knowledge",
    "top_up_by_bank_transfer_charge":                   "help_knowledge",
    "top_up_by_card_charge":                            "help_knowledge",
    "top_up_limits":                                    "help_knowledge",
    "transfer_timing":                                  "help_knowledge",
    "visa_or_mastercard":                               "help_knowledge",
}

# ── LLM call ──────────────────────────────────────────────────────────────────

def _call_vllm(prompt: str) -> str:
    import requests
    r = requests.post(f"{BASE_URL}/chat/completions", json={
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.85, "max_tokens": 512,
    }, headers={"bypass-tunnel-reminder": "1"}, timeout=90)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _call_gemini(prompt: str) -> str:
    from google import genai
    from google.genai import types as gt
    key = os.environ.get("GEMINI_API_KEY", "")
    client = genai.Client(api_key=key)
    resp = client.models.generate_content(
        model="gemini-2.0-flash",
        contents=prompt,
        config=gt.GenerateContentConfig(temperature=0.85),
    )
    return resp.text


def call_llm(prompt: str) -> str:
    if PROVIDER == "gemini":
        return _call_gemini(prompt)
    return _call_vllm(prompt)


PARAPHRASE_TMPL = """\
You are generating training data for an Indian banking assistant that handles \
English, Hindi, and Hinglish queries.

Rewrite the following user message into {n} natural variations in {lang}.
- Keep the MEANING and any numbers / amounts / periods EXACTLY the same.
- Vary phrasing, politeness level, filler words, and word order.
- Use everyday spoken language as a real Indian bank customer would type.
- Return ONLY a JSON array of strings, no explanation.

Original message: {text}"""


def paraphrase(text: str, n: int, lang: str) -> list[str]:
    raw = call_llm(PARAPHRASE_TMPL.format(n=n, lang=lang, text=text))
    raw = re.sub(r"```(json)?", "", raw).strip()
    m = re.search(r"\[.*\]", raw, re.DOTALL)
    if not m:
        return []
    try:
        arr = json.loads(m.group(0))
        return [s for s in arr if isinstance(s, str) and s.strip()]
    except json.JSONDecodeError:
        return []


# ── Seed helpers ──────────────────────────────────────────────────────────────

def load_seeds() -> list[dict]:
    out = []
    for path in sorted(glob.glob(SEED_GLOB)):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def get_user_turn(ex: dict) -> str | None:
    for m in ex["messages"]:
        if m["role"] == "user":
            return m["content"]
    return None


def set_user_turn(ex: dict, text: str) -> dict:
    ex = json.loads(json.dumps(ex))
    for m in ex["messages"]:
        if m["role"] == "user":
            m["content"] = text
            break
    return ex


def is_classification_seed(ex: dict) -> bool:
    return not any(m["role"] == "tool" for m in ex["messages"])


def is_intent_seed(ex: dict) -> bool:
    """True only for intent-classification seeds (assistant target has an
    "intent" key). Slot-fill seeds target {"action": ...} and are excluded —
    they keep their own task-specific system prompt."""
    try:
        return "intent" in json.loads(ex["messages"][-1]["content"])
    except Exception:
        return False


def canonicalize_intent_system(ex: dict) -> dict:
    """Rewrite an intent-classification seed's system prompt to the canonical
    CLASSIFY_SYSTEM so training matches the inference prompt byte-for-byte.

    Seed files hard-code their own intent list in the system turn (e.g.
    disambiguation_seeds.jsonl omits fund_transfer/open_recurring_deposit and
    sorts differently). Left as-is, the LoRA learns the critical uc1/uc2 ↔ uc3
    confusables under a prompt that never appears at inference time, which
    degrades exactly that routing. Normalising here fixes it at the source."""
    if not is_intent_seed(ex):
        return ex
    ex = json.loads(json.dumps(ex))
    if ex["messages"] and ex["messages"][0]["role"] == "system":
        ex["messages"][0]["content"] = CLASSIFY_SYSTEM
    else:
        ex["messages"].insert(0, {"role": "system", "content": CLASSIFY_SYSTEM})
    return ex


def get_intent_label(ex: dict) -> str:
    """Extract the intent/action label for per-intent capping."""
    try:
        obj = json.loads(ex["messages"][-1]["content"])
        return obj.get("intent", obj.get("action", "other"))
    except Exception:
        return "other"


def validate(ex: dict) -> bool:
    target = ex["messages"][-1]["content"]
    try:
        obj = json.loads(target)
    except json.JSONDecodeError:
        return False
    if "intent" in obj:
        return obj["intent"] in ALLOWED_INTENTS
    if "action" in obj:
        return obj["action"] in {"ask", "tool_call"}
    return True


def _make_example(text: str, intent: str) -> dict:
    return {
        "messages": [
            {"role": "system",    "content": CLASSIFY_SYSTEM},
            {"role": "user",      "content": text},
            {"role": "assistant", "content": json.dumps(
                {"intent": intent, "slots": {}}, ensure_ascii=False,
            )},
        ],
        "_source": "banking77",
    }


# ── banking77 loader — local CSV first, HuggingFace parquet fallback ──────────

def _load_from_local(data_dir: str) -> list[dict] | None:
    """Load from banking_data/{train,test}.csv.

    CSV format (PolyAI original): text,category
    Category is the string label name, not an integer — no label-map lookup needed.
    Returns None if the directory or files are missing.
    """
    train_path = os.path.join(data_dir, "train.csv")
    test_path  = os.path.join(data_dir, "test.csv")
    if not os.path.exists(train_path):
        return None

    out: list[dict] = []
    for path in [train_path, test_path]:
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                intent = BANKING77_MAP.get(row["category"])
                if intent is None:
                    continue
                out.append(_make_example(row["text"], intent))
    return out


def _load_from_hf() -> list[dict] | None:
    """Load from HuggingFace Hub using parquet files.

    datasets >= 3.0 removed support for legacy dataset scripts (banking77.py).
    We bypass the script by loading parquet files directly with the 'parquet'
    builder, which avoids the RuntimeError raised when a banking77.py is found.

    The label column is an integer index; we map it via features["label"].names.
    """
    try:
        from datasets import load_dataset, concatenate_datasets
    except ImportError:
        return None

    # Parquet files auto-generated by HuggingFace for all datasets
    parquet_patterns = {
        "train": "hf://datasets/PolyAI/banking77/data/train*.parquet",
        "test":  "hf://datasets/PolyAI/banking77/data/test*.parquet",
    }
    try:
        ds_dict = load_dataset("parquet", data_files=parquet_patterns)
        combined = concatenate_datasets(list(ds_dict.values()))
    except Exception as e:
        print(f"  [banking77] HF parquet load failed: {e}")
        return None

    # Parquet export uses integer labels; recover names from the original metadata
    # by loading features from the train split (fast, no script involved)
    label_names: list[str] | None = None
    try:
        meta = load_dataset("PolyAI/banking77", split="train[:1]")
        label_names = meta.features["label"].names
    except Exception:
        pass

    out: list[dict] = []
    for row in combined:
        label = row.get("label")
        # Some parquet exports store the category name directly as a string
        if isinstance(label, str):
            cat = label
        elif label_names is not None and isinstance(label, int):
            cat = label_names[label]
        else:
            continue
        intent = BANKING77_MAP.get(cat)
        if intent is None:
            continue
        out.append(_make_example(row["text"], intent))
    return out


def load_banking77() -> list[dict]:
    # 1. Local CSV (no network, always fast)
    local = _load_from_local(BANKING_DATA_DIR)
    if local is not None:
        print(f"  [banking77] loaded {len(local)} examples from local {BANKING_DATA_DIR}/")
        return local

    # 2. HuggingFace parquet (datasets >= 3.0 compatible)
    print(f"  [banking77] local {BANKING_DATA_DIR}/ not found — trying HuggingFace …")
    hf = _load_from_hf()
    if hf is not None:
        print(f"  [banking77] loaded {len(hf)} examples from HuggingFace")
        return hf

    print("  [banking77] all sources failed — skipping")
    return []


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    seeds = load_seeds()
    # Normalise the system prompt on every intent-classification seed so the
    # originals AND their paraphrases train under the exact inference prompt.
    seeds = [canonicalize_intent_system(s) for s in seeds]
    print(f"loaded {len(seeds)} hand-written seeds from {SEED_GLOB!r}")

    augmented: list[dict] = list(seeds)
    seen: set[str] = {get_user_turn(s) or "" for s in seeds}

    # Count raw seeds per label so the cap only limits PARAPHRASED copies,
    # not the originals (seeds are always kept regardless of MAX_PER_INTENT).
    paraphrase_counts: dict[str, int] = defaultdict(int)
    for s in seeds:
        paraphrase_counts[get_intent_label(s)] += 1

    # ── Step 1: paraphrase hand-written seeds ─────────────────────────────────
    for i, seed in enumerate(seeds):
        if not is_classification_seed(seed):
            continue
        user_text = get_user_turn(seed)
        if not user_text:
            continue
        label = get_intent_label(seed)
        if paraphrase_counts[label] >= MAX_PER_INTENT:
            continue  # already at cap for this intent; skip further paraphrases
        lang = LANG_MIX[i % len(LANG_MIX)]
        try:
            variants = paraphrase(user_text, PARAPHRASES_PER_SEED, lang)
        except Exception as e:
            print(f"  seed {i}: LLM error {e}; skipping")
            continue
        for v in variants:
            v = v.strip()
            if not v or v in seen:
                continue
            if paraphrase_counts[label] >= MAX_PER_INTENT:
                break  # cap reached mid-batch; discard remaining variants
            new_ex = set_user_turn(seed, v)
            if validate(new_ex):
                augmented.append(new_ex)
                seen.add(v)
                paraphrase_counts[label] += 1
        if (i + 1) % 10 == 0:
            print(f"  seeded {i+1}/{len(seeds)}, total={len(augmented)}")
        time.sleep(0.05)

    print("  per-intent counts after seed augmentation:")
    for k, v in sorted(paraphrase_counts.items(), key=lambda x: -x[1]):
        cap_marker = " [capped]" if v >= MAX_PER_INTENT else ""
        print(f"    {k:32s} {v:4d}{cap_marker}")

    # ── Step 2: banking77 with Hinglish paraphrases ───────────────────────────
    if INCLUDE_BANKING77:
        b77 = load_banking77()
        # Cap 300 examples per intent from banking77 (separate from MAX_PER_INTENT
        # which governs seed paraphrases; banking77 already has well-balanced splits).
        by_intent: dict[str, list[dict]] = defaultdict(list)
        for ex in b77:
            intent = json.loads(ex["messages"][-1]["content"])["intent"]
            by_intent[intent].append(ex)
        b77_balanced: list[dict] = []
        for intent, exs in by_intent.items():
            random.shuffle(exs)
            b77_balanced.extend(exs[:300])

        print(f"  banking77 balanced: {len(b77_balanced)} examples "
              f"({len(by_intent)} intents)")

        for i, ex in enumerate(b77_balanced):
            user_text = get_user_turn(ex) or ""
            if user_text and user_text not in seen:
                augmented.append(ex)
                seen.add(user_text)
            if BANKING77_PER_EXAMPLE > 0:
                try:
                    variants = paraphrase(
                        user_text, BANKING77_PER_EXAMPLE,
                        "Hinglish (Hindi-English code-mixed, Roman script)",
                    )
                except Exception:
                    variants = []
                for v in variants:
                    v = v.strip()
                    if v and v not in seen:
                        new_ex = set_user_turn(ex, v)
                        if validate(new_ex):
                            augmented.append(new_ex)
                            seen.add(v)
            if (i + 1) % 50 == 0:
                print(f"  banking77 {i+1}/{len(b77_balanced)}, total={len(augmented)}")
            time.sleep(0.05)

    # ── Step 3: dedup, shuffle, split ─────────────────────────────────────────
    uniq: dict[tuple, dict] = {}
    for ex in augmented:
        key = (get_user_turn(ex) or "", ex["messages"][-1]["content"])
        uniq[key] = ex
    final = list(uniq.values())
    random.shuffle(final)

    split    = int(len(final) * 0.85)
    train    = final[:split]
    eval_set = final[split:]

    with open(f"{OUT_DIR}/train.jsonl", "w", encoding="utf-8") as f:
        for ex in train:
            f.write(json.dumps(ex, ensure_ascii=False) + "\n")
    with open(f"{OUT_DIR}/eval.jsonl", "w", encoding="utf-8") as f:
        for ex in eval_set:
            f.write(json.dumps(ex, ensure_ascii=False) + "\n")

    # ── Label distribution report ─────────────────────────────────────────────
    dist: dict[str, int] = defaultdict(int)
    for ex in final:
        try:
            obj = json.loads(ex["messages"][-1]["content"])
            dist[obj.get("intent", obj.get("action", "format/rag"))] += 1
        except Exception:
            dist["format/rag"] += 1

    print(f"\nfinal: {len(final)} examples  ({len(train)} train / {len(eval_set)} eval)")
    print("label distribution:")
    for k, v in sorted(dist.items(), key=lambda x: -x[1]):
        print(f"  {k:32s} {v:5d}")


if __name__ == "__main__":
    main()
