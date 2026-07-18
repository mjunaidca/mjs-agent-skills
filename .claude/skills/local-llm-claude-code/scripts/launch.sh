#!/usr/bin/env bash
# Launch Claude Code against a local Ollama-served model.
# Usage: launch.sh <model> [extra claude args...]
#   e.g. launch.sh qwen3-cc
set -euo pipefail

export PATH="$HOME/.local/ollama/bin:$PATH"
MODEL="${1:?usage: launch.sh <model> [claude args...]}"; shift || true
URL="http://localhost:11434"

# Ensure the daemon is up.
if ! curl -s "$URL/api/version" >/dev/null 2>&1; then
  echo "[launch] starting ollama serve ..."
  nohup ollama serve > "$HOME/.local/ollama/serve.log" 2>&1 &
  for _ in $(seq 1 20); do curl -s "$URL/api/version" >/dev/null 2>&1 && break; sleep 1; done
fi
echo "[launch] ollama: $(curl -s $URL/api/version)  model: $MODEL"

# --- The three env vars that redirect Claude Code to the local endpoint ---
export ANTHROPIC_BASE_URL="$URL"
export ANTHROPIC_AUTH_TOKEN="ollama"   # required, ignored locally
export ANTHROPIC_API_KEY=""            # MUST be empty so the token is used
# Use the same local model for the background "small/fast" role (no hosted Haiku).
export ANTHROPIC_MODEL="$MODEL"
export ANTHROPIC_SMALL_FAST_MODEL="$MODEL"
export CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
# On slow CPU boxes, Claude Code's default ~3-min request timeout kills turns
# mid-prefill of the 18K prompt. Raise it. (Harmless on fast boxes.)
export API_TIMEOUT_MS="${API_TIMEOUT_MS:-900000}"

exec claude --model "$MODEL" "$@"
