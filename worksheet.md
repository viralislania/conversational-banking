curl http://localhost:8001/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Qwen/Qwen3-30B-A3B-Instruct-2507",
    "messages": [
      {"role": "user", "content": "Mere account main balance kitne hai?"}
    ],
    "stream": false
  }'

curl http://localhost:8001/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "banking",
    "messages": [
    {"role": "system", "content": "You are a banking assistant. Classify the user'\''s intent into one of: account_statement, balance_inquiry, fallback, fund_transfer, help_knowledge, open_fixed_deposit, open_recurring_deposit, open_savings, raise_complaint, transaction_failure. Extract any slots present. Respond ONLY with JSON: {\"intent\": ..., \"slots\": {...}}."},
    {"role": "user", "content": "balance kitna hai"}
  ],
    "stream": false
  }'
curl -H "--api-key: amd123" https://amdhackfin.loca.lt:8001/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "deepseek-ai/DeepSeek-R1-Distill-Llama-8B",
    "messages": [
      {"role": "user", "content": "Are you there?"}
    ],
    "stream": false
  }'


curl https://amdhackfin.loca.lt:8001/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Bypass-Tunnel-Reminder: true"  \
  -H "Authorization: Bearer amd123" \
  -d '{
    "model": "deepseekr1",
    "messages": [{"role": "user", "content": "Are you there?"}],
    "max_tokens": 256
    
  }'

  curl -k https://amdhackfin.loca.lt/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Bypass-Tunnel-Reminder: true" \
  -H "Authorization: Bearer amd123" \
  -d '{
    "model": "deepseekr1",
    "messages": [{"role": "user", "content": "Are you there?"}],
    "max_tokens": 256
  }'

import zipfile

# Extract it with Python
with zipfile.ZipFile('main.zip', 'r') as zip_ref:
    zip_ref.extractall()


An experiment with vllm serve + localtunnel + curl/python inference from local laptop:

All the following things in the session - from terminal:
1) vllm serve Qwen/Qwen2-7B-Instruct --port 8000 -> port is important and the local tunnel will be on the same port
vllm serve Qwen/Qwen3-8B --port 8001
vllm serve Qwen/Qwen3-4B-Instruct-2507 --port 8001
deepseek-ai/DeepSeek-R1-Distill-Llama-8B
2) npx localtunnel --npx localtunnel --port 8000 -> on another tab - terminal - same port number as vllm
-> this gives you "url"

VLLM_USE_TRITON_FLASH_ATTN=0 vllm serve deepseek-ai/DeepSeek-R1-Distill-Llama-8B --served-model-name deepseekr1 --port --api-key amd123 8001 --enable-auto-tool-choice

VLLM_USE_TRITON_FLASH_ATTN=0 vllm serve deepseek-ai/DeepSeek-R1-Distill-Llama-8B --served-model-name deepseekr1 --api-key amd123 --port 8001
pip install --index-url https://download.pytorch.org/whl/rocm7.0.0 \
    torch torchvision

VLLM_USE_TRITON_FLASH_ATTN=0 vllm serve BAAI/bge-base-en-v1.5 --task embed --port 8002
ls /opt/rocm/  

pip install torch torchvision --index-url https://download.pytorch.org/whl/rocm7.0.0 --force-reinstall

pip install "fastapi<0.120"   # pin to the highest version inside vllm's required range
# restart vllm serve --enable-lora ...
vllm serve Qwen/Qwen3-30B-A3B-Instruct-2507 \
    --enable-lora \
    --lora-modules banking=out/bank-qwen3-lora/checkpoint-72 \
    --max-model-len 4096 --port 8001
  

pip install -r requirements.txt --use-deprecated=legacy-resolver
vllm serve Qwen/Qwen3-4B-Instruct-2507 --port 8001
vllm serve Qwen/Qwen3-30B-A3B-Instruct-2507 --enable-lora --lora-modules banking=out/bank-qwen3-lora --max-model-len 4096 --port 8001
sudo apt update
sudo apt install nodejs npm
npx localtunnel --port 8001 --subdomain amdmodel
amdmodel.loca.lt
python -m src.server
npx localtunnel  --port 10002 --subdomain ahserver
ahserver.loca.lt
uvicorn src.backend.app:app --port 8000 
npx localtunnel --port 8000 --subdomain ahmockbank

LLM_PROVIDER=vllm  VLLM_URL=https://amdmodel.loca.lt/v1 \
        VLLM_MODEL=banking python -m scripts.check_disambiguation

apt update && sudo apt install -y lsof
sudo lsof -i :10002

<!-- Merge -->
python -c "from peft import AutoPeftModelForCausalLM; \
m=AutoPeftModelForCausalLM.from_pretrained('out/bank-qwen3-lora'); \
m=m.merge_and_unload(); m.save_pretrained('/tmpdir/bank-qwen3-merged')"

TRain
pip install -r qlora.txt
PYTHONUNBUFFERED=1 python train_qlora.py 2>&1 | tee training.log
<!-- Watch -->
watch -n 5 'tail -20 training.log'  
