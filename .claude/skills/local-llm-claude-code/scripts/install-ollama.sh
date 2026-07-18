#!/usr/bin/env bash
# Lean, user-space Ollama install (NO root, NO systemd).
# Streams the release tarball through zstd and extracts ONLY the CPU runtime,
# excluding CUDA/ROCm/MLX GPU libraries -> ~112 MB instead of ~3 GB.
#
# ON A GPU BOX: remove the --exclude lines below so the GPU runners are installed.
set -euo pipefail

DEST="$HOME/.local/ollama"
BIN="$DEST/bin/ollama"

if [ -x "$BIN" ]; then
  echo "[install] ollama already present: $("$BIN" --version 2>&1 | head -1)"
else
  mkdir -p "$DEST"
  # Resolve latest linux-amd64 asset (adjust arch if on arm64).
  ARCH="$(uname -m)"; case "$ARCH" in x86_64) A=amd64;; aarch64|arm64) A=arm64;; *) A=amd64;; esac
  URL="https://github.com/ollama/ollama/releases/latest/download/ollama-linux-${A}.tar.zst"
  echo "[install] streaming lean install from $URL ..."
  command -v zstd >/dev/null || { echo "ERROR: zstd required (apt-get install zstd)"; exit 1; }
  curl -fsSL "$URL" | zstd -d --long=27 | tar -x -C "$DEST" \
    --exclude="*cuda*" --exclude="*rocm*" --exclude="*mlx*" \
    --exclude="./lib/ollama/cuda_v11" --exclude="./lib/ollama/cuda_v12" \
    --exclude="./lib/ollama/cuda_v13" --exclude="./lib/ollama/rocm"
  echo "[install] installed: $("$BIN" --version 2>&1 | head -1)  ($(du -sh "$DEST" | cut -f1) on disk)"
fi

export PATH="$DEST/bin:$PATH"

# Start the daemon if not already responding.
if curl -s http://localhost:11434/api/version >/dev/null 2>&1; then
  echo "[install] ollama serve already running: $(curl -s http://localhost:11434/api/version)"
else
  echo "[install] starting ollama serve ..."
  nohup ollama serve > "$DEST/serve.log" 2>&1 &
  for _ in $(seq 1 20); do curl -s http://localhost:11434/api/version >/dev/null 2>&1 && break; sleep 1; done
  echo "[install] started: $(curl -s http://localhost:11434/api/version)"
fi

# Verify version >= 0.14 (native Anthropic API + count_tokens handling).
V="$(curl -s http://localhost:11434/api/version | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' || echo 0.0.0)"
MAJ="${V%%.*}"; REST="${V#*.}"; MIN="${REST%%.*}"
if [ "$MAJ" -eq 0 ] && [ "$MIN" -lt 14 ]; then
  echo "[install] WARNING: Ollama $V < 0.14 — native Anthropic API may be missing. Upgrade recommended."
else
  echo "[install] OK: Ollama $V supports the native Anthropic Messages API."
fi
echo "[install] Add to PATH for this shell:  export PATH=\"$DEST/bin:\$PATH\""
