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

# Download the file
!wget https://github.com/viralislania/IR-Copilot-AMD-Hackathon/archive/refs/heads/main.zip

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

Local computer where your UI integrates inference server (same model as vllm + URL from step 2) - inference is requested from local computer and runs on your pod/session - it should print 200 OK status code and inference statistics on tokens per seconds and etc upon success:

Windows:
curl.exe --% -H "Content-Type: application/json" -H "Bypass-Tunnel-Reminder: true" -d "{"model":"Qwen/Qwen2-7B-Instruct","messages":[{"role":"user","content":"What is the formula for square a+b?"}]}" <URL from step 2>/v1/chat/completions

Linux:
curl -H "Content-Type: application/json"        -H "Bypass-Tunnel-Reminder: true"        -d '{"model":"Qwen/Qwen2-7B-Instruct","messages":[{"role":"user","content":"What is the formula for s just equation no explanation"}]}'   <URL from step 2>/v1/chat/completions    

vllm serve deepseek-ai/DeepSeek-R1-Distill-Llama-8B --port 8001

VLLM_USE_TRITON_FLASH_ATTN=0 vllm serve deepseek-ai/DeepSeek-R1-Distill-Llama-8B --served-model-name deepseekr1 --port --api-key amd123 8001 --enable-auto-tool-choice

VLLM_USE_TRITON_FLASH_ATTN=0 vllm serve deepseek-ai/DeepSeek-R1-Distill-Llama-8B --served-model-name deepseekr1 --api-key amd123 --port 8001
pip install --index-url https://download.pytorch.org/whl/rocm7.0.0 \
    torch torchvision

VLLM_USE_TRITON_FLASH_ATTN=0 vllm serve BAAI/bge-base-en-v1.5 --task embed --port 8002
ls /opt/rocm/  

pip install torch torchvision \
  --index-url https://download.pytorch.org/whl/nightly/rocm7.0 \
  --force-reinstall

pip install torch torchvision --index-url https://download.pytorch.org/whl/rocm7.0.0 --force-reinstall


pip install torch torchvision --index-url https://repo.radeon.com/rocm/manylinux/rocm-rel-7.0/ --force-reinstall

pip install torch torchvision --index-url https://download.pytorch.org/whl/nightly/rocm7.0.0 --force-reinstall

pip install "fastapi<0.120"   # pin to the highest version inside vllm's required range
# restart vllm serve --enable-lora ...
vllm serve Qwen/Qwen3-30B-A3B-Instruct-2507 \
    --enable-lora \
    --lora-modules banking=out/bank-qwen3-lora/checkpoint-72 \
    --max-model-len 4096 --port 8001
    --disable-log-stats

vllm serve /tmpdir/bank-qwen3-merged \
    --max-model-len 4096 \
    --port 8001 \
    --disable-log-stats


    vllm serve /tmpdir/bank-qwen3-merged \
    --quantization awq \
    --max-model-len 4096 \
    --port 8001 \
    --disable-log-stats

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


sudo apt update
sudo apt install nodejs npm

TRain
pip install -r qlora.txt
PYTHONUNBUFFERED=1 python train_qlora.py 2>&1 | tee training.log
<!-- Watch -->
watch -n 5 'tail -20 training.log'  



https://ahmockbank.loca.lt
https://ahmockbank.loca.lt

torchvision -y
Found existing installation: torch 2.12.0
Uninstalling torch-2.12.0:
  Successfully uninstalled torch-2.12.0
Found existing installation: torchvision 0.23.0a0+824e8c8
Uninstalling torchvision-0.23.0a0+824e8c8:
  Successfully uninstalled torchvision-0.23.0a0+824e8c8

  pip install torch torchvision  --index-url https://download.pytorch.org/whl/test/rocm7.0
pip install torch==2.11.0 torchvision x-url https://download.pytorch.org/whl/test/rocm7.0
pip install torch==2.12.0 torchvision==0.23.0a0+824e8c8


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