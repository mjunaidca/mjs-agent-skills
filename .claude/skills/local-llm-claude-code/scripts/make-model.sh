#!/usr/bin/env bash
# Pull a base model and build a Claude-Code-tuned derived model.
# Usage: make-model.sh <base-model> <derived-name> [num_ctx]
#   e.g. make-model.sh qwen3:14b qwen3-cc 32768
set -euo pipefail

BASE="${1:?usage: make-model.sh <base-model> <derived-name> [num_ctx]}"
NAME="${2:?usage: make-model.sh <base-model> <derived-name> [num_ctx]}"
CTX="${3:-32768}"   # MUST exceed Claude Code's ~18K-token system prompt. Do not drop below 24576.

export PATH="$HOME/.local/ollama/bin:$PATH"
WORK="$HOME/.local/ollama/modelfiles"; mkdir -p "$WORK"
MF="$WORK/$NAME.Modelfile"

echo "[model] pulling $BASE ..."
ollama pull "$BASE"

# Sampling defaults suited to agentic/tool use. Qwen authors' recommended values;
# harmless for most models. Adjust per model card if needed.
cat > "$MF" <<EOF
FROM $BASE
PARAMETER num_ctx $CTX
PARAMETER temperature 0.6
PARAMETER top_p 0.95
PARAMETER top_k 20
PARAMETER repeat_penalty 1.1
EOF

echo "[model] building $NAME (num_ctx=$CTX) ..."
ollama create "$NAME" -f "$MF"
echo "[model] done:"; ollama list | grep -E "NAME|$NAME"
echo "[model] NOTE: num_ctx=$CTX. If RAM is tight, a smaller ctx saves KV-cache memory but"
echo "        must stay > ~20000 or Claude Code's prompt truncates and the agent misbehaves."
