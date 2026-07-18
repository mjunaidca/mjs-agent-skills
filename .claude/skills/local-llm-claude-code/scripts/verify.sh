#!/usr/bin/env bash
# Verify a local model works with Claude Code's wire protocol, and benchmark
# prompt-eval speed so you can predict per-turn latency BEFORE launching Claude Code.
# Usage: verify.sh <model>   e.g. verify.sh qwen3-cc
set -euo pipefail
MODEL="${1:?usage: verify.sh <model>}"
URL="http://localhost:11434"

echo "=== 1. native Anthropic /v1/messages — simple chat ==="
python3 - "$MODEL" <<'PY'
import sys,json,urllib.request,time
m=sys.argv[1]
body=json.dumps({"model":m,"max_tokens":32,"messages":[{"role":"user","content":"Reply with exactly: LOCAL_OK /no_think"}]}).encode()
r=urllib.request.Request("http://localhost:11434/v1/messages",data=body,headers={"content-type":"application/json"})
t=time.time(); d=json.load(urllib.request.urlopen(r,timeout=300))
print(f"  ({time.time()-t:.1f}s) content:", json.dumps(d.get("content",d))[:200])
PY

echo "=== 2. TOOL CALL through the Anthropic endpoint (the real gate) ==="
python3 - "$MODEL" <<'PY'
import sys,json,urllib.request,time
m=sys.argv[1]
body=json.dumps({"model":m,"max_tokens":512,
 "tools":[{"name":"get_weather","description":"Get weather for a city",
   "input_schema":{"type":"object","properties":{"city":{"type":"string"}},"required":["city"]}}],
 "messages":[{"role":"user","content":"Use the get_weather tool for Paris."}]}).encode()
r=urllib.request.Request("http://localhost:11434/v1/messages",data=body,headers={"content-type":"application/json"})
t=time.time(); d=json.load(urllib.request.urlopen(r,timeout=300))
tu=[b for b in d.get("content",[]) if b.get("type")=="tool_use"]
print(f"  ({time.time()-t:.1f}s) stop={d.get('stop_reason')}")
if tu: print("  PASS -> tool_use:", tu[0]["name"], tu[0]["input"])
else: print("  WARN -> no tool_use (model may be too weak for agentic use):", json.dumps(d.get('content',[]))[:200])
PY

echo "=== 3. count_tokens (404 = FINE on v0.14+, a HANG = too old) ==="
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 \
  "$URL/v1/messages/count_tokens" -H 'content-type: application/json' \
  -d "{\"model\":\"$MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"hi\"}]}" || echo TIMEOUT)
echo "  count_tokens -> $code  (404/200 ok; TIMEOUT means upgrade Ollama)"

echo "=== 4. prompt-eval benchmark (predicts per-turn latency vs Claude Code's ~18K prompt) ==="
python3 - "$MODEL" <<'PY'
import sys,json,urllib.request,time
m=sys.argv[1]
filler=("The quick brown fox jumps over the lazy dog. "*220)  # ~2000 tokens
body=json.dumps({"model":m,"max_tokens":4,"messages":[{"role":"user","content":filler+" Reply: OK /no_think"}]}).encode()
r=urllib.request.Request("http://localhost:11434/v1/messages",data=body,headers={"content-type":"application/json"})
t=time.time(); urllib.request.urlopen(r,timeout=300).read(); dt=time.time()-t
tps=2000/dt if dt else 0
print(f"  ~2000-token prompt in {dt:.1f}s  (~{tps:.0f} tok/s prefill)")
est=18000/tps if tps else 9999
print(f"  => Claude Code's ~18K prompt will take ~{est/60:.1f} min on turn 1 (cached after).")
if est>150: print("  VERDICT: too slow for comfortable interactive use — learning rig only. Consider a GPU.")
else:       print("  VERDICT: fast enough for interactive use.")
PY
