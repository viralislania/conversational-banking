#!/usr/bin/env python3
"""
train_qlora.py — Fine-tune Qwen3-30B-A3B-Instruct on the banking dataset.

Model: Qwen/Qwen3-30B-A3B-Instruct-2507 (MoE: 30B total, ~3B active per token)
  - Active params per token ≈ 3B → inference speed similar to a 3B dense model
  - 30B total weights → richer knowledge, better instruction following than 8B dense
  - Native thinking-mode control via tokenizer (no post-processing strip needed)
  - ChatML template (<|im_start|> / <|im_end|>) — NOT Llama headers

Supports three precision modes (QUANT env var):
  none   — full bf16, no quantization (AMD MI300X 192 GB HBM3 → recommended)
  8bit   — LLM.int8() base + bf16 LoRA  (A100-80 GB)
  4bit   — NF4 QLoRA, double-quant       (A100-40 GB / RTX 4090)

VRAM budget for Qwen3-30B-A3B (all 30B weights must be loaded for MoE routing):
  Mode   | Weights  | Optimizer | Total
  none   | ~60 GB   | ~12 GB    | ~72 GB   (fits MI300X 192 GB easily)
  8bit   | ~32 GB   |  ~6 GB    | ~38 GB
  4bit   | ~18 GB   |  ~4 GB    | ~22 GB

LoRA strategy for MoE:
  Target ONLY attention projections (always-active layers), NOT expert FFN.
  Targeting gate_proj/up_proj/down_proj on a MoE model creates one LoRA adapter
  per expert (64+ adapters/layer) → enormous adapter, sparse gradient signal.
  Attention-only LoRA gives dense gradients on every token and covers the
  instruction-following behaviour that matters most for format/intent tasks.

Env vars
────────
  MODEL_ID        Qwen/Qwen3-30B-A3B-Instruct-2507
  QUANT           none | 8bit | 4bit   (default: none)
  TRAIN_FILE      data/clean_data/train.jsonl
  EVAL_FILE       data/clean_data/eval.jsonl
  OUTPUT_DIR      out/bank-qwen3-lora
  HF_TOKEN        HuggingFace access token (if model is gated)
  LORA_R          16
  LORA_ALPHA      32
  LORA_DROPOUT    0.05
  BATCH_SIZE      4   (per device)
  GRAD_ACCUM      8   (effective batch = BATCH_SIZE * GRAD_ACCUM * n_gpus)
  LR              2e-4
  EPOCHS          3
  MAX_SEQ_LEN     2048
  WARMUP_RATIO    0.05
  SAVE_STEPS      200
  LOG_STEPS       20
  ALLOW_THINKING  0   (1 = keep Qwen3 <think> tokens; 0 = enable_thinking=False)
  WANDB_PROJECT   bank-agent-qlora

Run
───
  # Recommended: full bf16 on MI300X
  QUANT=none python src/finetune/train_qlora.py

  # Multi-GPU
  QUANT=none accelerate launch --num_processes 4 src/finetune/train_qlora.py

Deployment options
──────────────────
  Option A — LoRA-native serving (best for iteration, no merge step):
    vllm serve Qwen/Qwen3-30B-A3B-Instruct-2507 \\
        --enable-lora \\
        --lora-modules banking=out/bank-qwen3-lora \\
        --max-model-len 4096 --port 8001

  Option B — Merge → quantize → serve (best for production latency):
    # 1. Merge LoRA into base weights
    python -c "
    from peft import AutoPeftModelForCausalLM
    m = AutoPeftModelForCausalLM.from_pretrained('out/bank-qwen3-lora')
    m = m.merge_and_unload()
    m.save_pretrained('out/bank-qwen3-merged')
    "
    # 2. Serve (add --quantization awq after AWQ quantization)
    vllm serve out/bank-qwen3-merged --max-model-len 4096 --port 8001

  # 3. Evaluate
  EVAL_BASE_URL=http://localhost:8001/v1 python -m src.finetune.evaluate
"""
from __future__ import annotations

import json, os, sys
from dataclasses import dataclass, field

# ── Config ────────────────────────────────────────────────────────────────────

@dataclass
class Cfg:
    model_id:       str   = os.environ.get("MODEL_ID",    "Qwen/Qwen3-30B-A3B-Instruct-2507")
    quant:          str   = os.environ.get("QUANT",       "none")    # none | 8bit | 4bit
    train_file:     str   = os.environ.get("TRAIN_FILE",  "data/clean_data/train.jsonl")
    eval_file:      str   = os.environ.get("EVAL_FILE",   "data/clean_data/eval.jsonl")
    output_dir:     str   = os.environ.get("OUTPUT_DIR",  "out/bank-qwen3-lora")
    hf_token:       str   = os.environ.get("HF_TOKEN",    "")
    # LoRA
    lora_r:         int   = int(os.environ.get("LORA_R",         "16"))
    lora_alpha:     int   = int(os.environ.get("LORA_ALPHA",     "32"))
    lora_dropout:   float = float(os.environ.get("LORA_DROPOUT", "0.05"))
    # Training
    batch_size:     int   = int(os.environ.get("BATCH_SIZE",     "4"))
    grad_accum:     int   = int(os.environ.get("GRAD_ACCUM",     "8"))
    lr:             float = float(os.environ.get("LR",           "2e-4"))
    epochs:         int   = int(os.environ.get("EPOCHS",         "2"))
    max_seq_len:    int   = int(os.environ.get("MAX_SEQ_LEN",    "2048"))
    warmup_ratio:   float = float(os.environ.get("WARMUP_RATIO", "0.05"))
    save_steps:     int   = int(os.environ.get("SAVE_STEPS",     "72"))
    log_steps:      int   = int(os.environ.get("LOG_STEPS",      "20"))
    allow_thinking: bool  = os.environ.get("ALLOW_THINKING", "0") == "1"
    wandb_project:  str   = os.environ.get("WANDB_PROJECT", "bank-agent-qlora")

    def __post_init__(self):
        if self.quant not in {"none", "8bit", "4bit"}:
            raise ValueError(f"QUANT must be none|8bit|4bit, got '{self.quant}'")


C = Cfg()

# Qwen3 uses ChatML format. DataCollatorForCompletionOnlyLM identifies the start
# of each assistant turn by this exact byte sequence in the tokenized input.
# Different from Llama's <|start_header_id|>assistant<|end_header_id|>\n\n.
_ASSISTANT_HEADER = "<|im_start|>assistant\n"

# MoE LoRA: target ONLY the 4 attention projections (always active on every token).
# Do NOT include gate_proj / up_proj / down_proj — on a MoE model those names match
# every expert layer, creating 64+ separate LoRA adapters per transformer block with
# sparse gradient updates per adapter. Attention-only gives dense signal every step.
_TARGET_MODULES = [
    "q_proj", "k_proj", "v_proj", "o_proj",
]


# ── Data helpers ──────────────────────────────────────────────────────────────

def load_jsonl(path: str) -> list[dict]:
    if not os.path.exists(path):
        print(f"  [warn] {path} not found", file=sys.stderr)
        return []
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def format_example(ex: dict, tokenizer) -> str:
    """Convert a messages-format example to a flat string via Qwen3 chat template.

    Tool role → user turn: Qwen3's ChatML template doesn't natively support a
    'tool' role; wrapping in [Tool result] preserves the content without errors.

    ALLOW_THINKING=0 (default): passes enable_thinking=False to apply_chat_template.
      Qwen3 omits the <think> block entirely — outputs bare JSON immediately.
      This is the clean path; no post-processing stripping needed.

    ALLOW_THINKING=1: passes enable_thinking=True. The model learns to emit
      <think>...</think> before the JSON answer. ~50 ms slower at inference but
      marginally better on ambiguous multi-intent inputs (~3%).
    """
    msgs = [
        {"role": m["role"], "content": m["content"]}
        for m in ex.get("messages", [])
        if m["role"] in ("system", "user", "assistant", "tool")
    ]
    if not msgs:
        return ""

    # Remap 'tool' → 'user' with a visible prefix
    normalised: list[dict] = []
    for m in msgs:
        if m["role"] == "tool":
            normalised.append({"role": "user",
                                "content": f"[Tool result]\n{m['content']}"})
        else:
            normalised.append(m)

    try:
        return tokenizer.apply_chat_template(
            normalised,
            tokenize=False,
            add_generation_prompt=False,
            enable_thinking=C.allow_thinking,  # Qwen3 native — no string manipulation needed
        )
    except TypeError:
        # Fallback for older tokenizer versions that don't accept enable_thinking
        return tokenizer.apply_chat_template(
            normalised, tokenize=False, add_generation_prompt=False,
        )
    except Exception as e:
        print(f"  [warn] template error: {e}", file=sys.stderr)
        return ""


# ── Model loading ─────────────────────────────────────────────────────────────

def _bnb_config():
    """Return the right BitsAndBytesConfig for the chosen QUANT mode.

    QUANT=none: returns None — full bf16, bitsandbytes not imported at all.
    This is the expected path for MI300X / ROCm 7.0 (no BNB ROCm 7.0 wheel).

    QUANT=4bit/8bit: requires bitsandbytes built from source against ROCm 7.0.
    See qlora.txt for the cmake build instructions.
    """
    import torch
    from transformers import BitsAndBytesConfig

    if C.quant == "4bit":
        return BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
            bnb_4bit_use_double_quant=True,
        )
    if C.quant == "8bit":
        return BitsAndBytesConfig(
            load_in_8bit=True,
            llm_int8_threshold=6.0,
            llm_int8_has_fp16_weight=False,
        )
    return None  # QUANT=none → full bf16


def load_model_and_tokenizer():
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM

    common = dict(trust_remote_code=True, padding_side="right")
    if C.hf_token:
        common["token"] = C.hf_token

    tok = AutoTokenizer.from_pretrained(C.model_id, **common)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token

    model_kwargs: dict = dict(
        device_map="auto",
        trust_remote_code=True,
        dtype=torch.bfloat16,
        # SDPA: PyTorch's built-in scaled dot-product attention.
        # ROCm-safe (no flash-attn install needed), ~3× less VRAM than eager,
        # and compatible with gradient checkpointing. flash_attention_2 requires
        # a separate AMD FA2 build — use sdpa until that's verified on ROCm 7.0.
        attn_implementation="sdpa",
    )
    if C.hf_token:
        model_kwargs["token"] = C.hf_token

    bnb = _bnb_config()
    if bnb is not None:
        model_kwargs["quantization_config"] = bnb

    model = AutoModelForCausalLM.from_pretrained(C.model_id, **model_kwargs)

    # Disable KV cache — required when gradient_checkpointing=True.
    # Without this, Trainer raises: ValueError: use_cache=True is incompatible
    # with gradient checkpointing.
    model.config.use_cache = False

    # Required so gradients flow into frozen base weights for LoRA.
    # Must be called AFTER from_pretrained and BEFORE get_peft_model.
    model.enable_input_require_grads()

    return model, tok


# ── LoRA ──────────────────────────────────────────────────────────────────────

def apply_lora(model):
    from peft import LoraConfig, get_peft_model, TaskType

    cfg = LoraConfig(
        r=C.lora_r,
        lora_alpha=C.lora_alpha,
        lora_dropout=C.lora_dropout,
        target_modules=_TARGET_MODULES,  # attention-only; see _TARGET_MODULES note above
        task_type=TaskType.CAUSAL_LM,
        bias="none",
    )
    model = get_peft_model(model, cfg)
    model.print_trainable_parameters()
    return model


# ── Main ──────────────────────────────────────────────────────────────────────

def _trl_imports():
    """Version-adaptive TRL imports.

    DataCollatorForCompletionOnlyLM moved across TRL releases:
      0.12–0.14 : top-level trl
      0.15       : trl.trainer.utils
      0.16+      : possibly trl.data_utils or removed entirely

    Falls back to an inline implementation so training always works regardless
    of which TRL version is installed.

    SFTConfig kwarg: max_seq_length (trl < 0.13) → max_length (trl >= 0.13)
    """
    import importlib, pkgutil
    import trl as _trl
    from trl import SFTTrainer, SFTConfig

    def _find_collator():
        for mod_path in (
            "trl", "trl.trainer.utils", "trl.data_utils",
            "trl.trainer.sft_trainer", "trl.collators",
        ):
            try:
                mod = importlib.import_module(mod_path)
                cls = getattr(mod, "DataCollatorForCompletionOnlyLM", None)
                if cls is not None:
                    print(f"DataCollatorForCompletionOnlyLM: found in {mod_path}")
                    return cls
            except ImportError:
                continue
        # Walk all trl submodules as last resort
        for _, modname, _ in pkgutil.walk_packages(
            path=_trl.__path__, prefix="trl.", onerror=lambda _: None
        ):
            try:
                mod = importlib.import_module(modname)
                cls = getattr(mod, "DataCollatorForCompletionOnlyLM", None)
                if cls is not None:
                    print(f"DataCollatorForCompletionOnlyLM: found in {modname}")
                    return cls
            except Exception:
                continue
        return None

    DataCollatorForCompletionOnlyLM = _find_collator()
    if DataCollatorForCompletionOnlyLM is None:
        print("DataCollatorForCompletionOnlyLM not found in trl — using inline fallback")
        from transformers import DataCollatorForLanguageModeling

        class DataCollatorForCompletionOnlyLM:
            """Masks all tokens before the assistant response template (loss = 0)."""
            def __init__(self, response_template, tokenizer, **_):
                self._base = DataCollatorForLanguageModeling(tokenizer=tokenizer, mlm=False)
                self._tpl = (
                    list(response_template)
                    if not isinstance(response_template, str)
                    else tokenizer.encode(response_template, add_special_tokens=False)
                )
            def __call__(self, features):
                # TRL 1.6 passes 'text' string column when remove_unused_columns=False.
                # DataCollatorForLanguageModeling can't batch strings → filter them out.
                clean = [{k: v for k, v in f.items() if not isinstance(v, str)}
                         for f in features]
                batch = self._base(clean)
                tpl, n = self._tpl, len(self._tpl)
                for i in range(batch["input_ids"].shape[0]):
                    ids = batch["input_ids"][i].tolist()
                    batch["labels"][i, :] = -100
                    for j in range(len(ids) - n, -1, -1):
                        if ids[j:j + n] == tpl:
                            batch["labels"][i, j + n:] = batch["input_ids"][i, j + n:]
                            break
                return batch

    ver = tuple(int(x) for x in _trl.__version__.split(".")[:2])
    seq_len_kwarg = "max_length" if ver >= (0, 13) else "max_seq_length"
    print(f"trl         : {_trl.__version__}  (seq-len kwarg → '{seq_len_kwarg}')")
    return SFTTrainer, SFTConfig, DataCollatorForCompletionOnlyLM, seq_len_kwarg


def main() -> None:
    import torch
    from datasets import Dataset
    SFTTrainer, SFTConfig, DataCollatorForCompletionOnlyLM, _seq_len_kwarg = _trl_imports()

    # ── GPU sanity check ──────────────────────────────────────────────────────
    if not torch.cuda.is_available():
        sys.exit("No GPU found. On ROCm, torch.cuda.is_available() returns True "
                 "via the HIP shim. Check your ROCm installation.")
    gpu = torch.cuda.get_device_properties(0)
    vram_gb = gpu.total_memory / 1024**3
    print(f"GPU         : {gpu.name}  ({vram_gb:.1f} GB)")
    if hasattr(torch.version, "hip"):
        print(f"ROCm/HIP    : {torch.version.hip}")
    print(f"torch       : {torch.__version__}")

    print(f"model       : {C.model_id}")
    print(f"quant mode  : {C.quant}")
    print(f"attention   : sdpa (ROCm-safe)")
    print(f"LoRA        : r={C.lora_r} α={C.lora_alpha} dropout={C.lora_dropout}")
    print(f"LoRA target : {_TARGET_MODULES} (attention-only MoE strategy)")
    print(f"batch       : {C.batch_size} × {C.grad_accum} accum = "
          f"{C.batch_size * C.grad_accum} effective")
    print(f"lr          : {C.lr}  epochs={C.epochs}  max_seq={C.max_seq_len}")
    print(f"thinking    : {'enabled' if C.allow_thinking else 'disabled (enable_thinking=False)'}")

    model, tok = load_model_and_tokenizer()
    model = apply_lora(model)

    def _to_ds(rows: list[dict]) -> Dataset | None:
        texts = [t for r in rows if (t := format_example(r, tok))]
        return Dataset.from_dict({"text": texts}) if texts else None

    train_ds = _to_ds(load_jsonl(C.train_file))
    eval_ds  = _to_ds(load_jsonl(C.eval_file))
    if train_ds is None:
        sys.exit("train dataset is empty — run augment.py first")

    print(f"train: {len(train_ds)}"
          + (f"  eval: {len(eval_ds)}" if eval_ds else ""))

    # Identify assistant turns in the token stream using the ChatML header.
    # Everything before this sequence is masked (loss = 0); only the assistant
    # content contributes to the training objective.
    response_ids = tok.encode(_ASSISTANT_HEADER, add_special_tokens=False)
    print(f"response template tokens: {response_ids}  "
          f"({tok.convert_ids_to_tokens(response_ids)})")
    if not response_ids:
        sys.exit("response template encoded to empty — check _ASSISTANT_HEADER "
                 "matches the tokenizer's special token vocabulary")
    collator = DataCollatorForCompletionOnlyLM(
        response_template=response_ids, tokenizer=tok,
    )

    use_wandb = bool(os.environ.get("WANDB_API_KEY"))
    if use_wandb:
        os.environ.setdefault("WANDB_PROJECT", C.wandb_project)

    sft_cfg = SFTConfig(
        output_dir=C.output_dir,
        # ── Epochs / steps ──────────────────────────────────────────────────
        num_train_epochs=C.epochs,
        save_strategy="steps",
        save_steps=C.save_steps,
        # ── Batch / memory ──────────────────────────────────────────────────
        per_device_train_batch_size=C.batch_size,
        per_device_eval_batch_size=max(1, C.batch_size // 2),
        gradient_accumulation_steps=C.grad_accum,
        gradient_checkpointing=True,
        # use_reentrant=True (the PyTorch default) conflicts with PEFT hooks and
        # can silently zero out LoRA gradients. False uses the non-reentrant
        # implementation which is safe with arbitrary hook-based modules.
        gradient_checkpointing_kwargs={"use_reentrant": False},
        # ── Precision ───────────────────────────────────────────────────────
        fp16=False,
        bf16=True,
        # ── Optimizer ───────────────────────────────────────────────────────
        # Fused AdamW: single-kernel weight update — ~15% faster than unfused.
        # Available on ROCm via torch.optim._multi_tensor (torch 2.8+).
        optim="adamw_torch_fused",
        max_grad_norm=1.0,           # clip exploding gradients; safe default for LLMs
        # ── Learning rate ───────────────────────────────────────────────────
        learning_rate=C.lr,
        lr_scheduler_type="cosine",
        warmup_ratio=C.warmup_ratio,
        # ── Regularisation ──────────────────────────────────────────────────
        neftune_noise_alpha=5,
        # ── Evaluation ──────────────────────────────────────────────────────
        eval_strategy="steps" if eval_ds else "no",
        eval_steps=C.save_steps if eval_ds else None,
        load_best_model_at_end=bool(eval_ds),
        metric_for_best_model="eval_loss",
        greater_is_better=False,
        # ── Logging ─────────────────────────────────────────────────────────
        logging_steps=C.log_steps,
        report_to=["wandb"] if use_wandb else ["none"],
        run_name=f"bank-qwen3-30b-a3b-{C.quant}-r{C.lora_r}",
        # ── Multi-GPU / DDP ─────────────────────────────────────────────────
        # MoE models have conditionally inactive expert layers; DDP's unused-param
        # check would raise errors on every step without this flag.
        ddp_find_unused_parameters=False,
        # ── I/O ─────────────────────────────────────────────────────────────
        save_safetensors=True,       # safer checkpoint format; required for vLLM LoRA load
        dataloader_pin_memory=False, # pinned memory can deadlock on some ROCm configs
        remove_unused_columns=True,  # TRL 1.6: must drop 'text' col before collation
        # ── SFT-specific ────────────────────────────────────────────────────
        dataset_text_field="text",
        packing=False,
        **{_seq_len_kwarg: C.max_seq_len},  # max_seq_length (trl<0.13) → max_length (trl>=0.13)
    )

    trainer = SFTTrainer(
        model=model,
        args=sft_cfg,
        train_dataset=train_ds,
        eval_dataset=eval_ds,
        data_collator=collator,
    )

    print("\ntraining …")
    trainer.train()
    trainer.save_model()
    tok.save_pretrained(C.output_dir)

    print(f"\nadapter saved → {C.output_dir}")
    print("\nnext steps:")
    print("  Option A (LoRA-native, no merge):")
    print(f"    vllm serve {C.model_id} --enable-lora "
          f"--lora-modules banking={C.output_dir} --max-model-len 4096 --port 8001")
    print("\n  Option B (merge → serve):")
    print(f"    python -c \"from peft import AutoPeftModelForCausalLM; "
          f"m=AutoPeftModelForCausalLM.from_pretrained('{C.output_dir}'); "
          "m=m.merge_and_unload(); m.save_pretrained('out/bank-qwen3-merged')\"")
    print("    vllm serve out/bank-qwen3-merged --max-model-len 4096 --port 8001")
    print("\n  Evaluate:")
    print("    EVAL_BASE_URL=http://localhost:8001/v1 python -m src.finetune.evaluate")


if __name__ == "__main__":
    main()
