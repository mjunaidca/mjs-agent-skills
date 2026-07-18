#!/usr/bin/env bash
# Reality-check the box and recommend a model tier for Claude Code use.
# Prints an honest verdict: usable agent vs learning-rig-only.
set -euo pipefail

# --- Detection ---
CORES=$(nproc 2>/dev/null || echo 1)
RAM_GB=$(awk '/MemTotal/{printf "%.0f",$2/1024/1024}' /proc/meminfo 2>/dev/null || echo 0)
RAM_FREE_GB=$(awk '/MemAvailable/{printf "%.0f",$2/1024/1024}' /proc/meminfo 2>/dev/null || echo 0)
DISK_FREE_GB=$(df -BG / 2>/dev/null | awk 'NR==2{gsub("G","",$4);print $4}' || echo 0)
if command -v nvidia-smi >/dev/null 2>&1; then
  HAS_GPU=1
  VRAM_GB=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | head -1 | awk '{printf "%.0f",$1/1024}')
else
  HAS_GPU=0; VRAM_GB=0
fi

echo "=== Hardware ==="
echo "  CPU cores : $CORES"
echo "  RAM       : ${RAM_GB} GB total, ${RAM_FREE_GB} GB available"
echo "  GPU       : $([ "$HAS_GPU" = 1 ] && echo "yes, ${VRAM_GB} GB VRAM" || echo "none (CPU-only inference)")"
echo "  Disk free : ${DISK_FREE_GB} GB"
echo

# recommend_model: map detected hardware -> a model recommendation + honest verdict.
# Echo two lines: "MODEL: <ollama tag or 'none'>" and "VERDICT: <one honest sentence>".
#
# Design guidance (the two-threshold model, learned the hard way):
#   - CAPABILITY: models <=1.7B malform tool calls -> not usable as agents, only "learning rig".
#     ~14B is the floor for reliable tool calls; 30B-class MoE (e.g. qwen3:30b-a3b) is the sweet spot.
#   - THROUGHPUT: without a GPU, Claude Code's ~18K prompt takes minutes/turn regardless of model.
#     So CPU-only should be labelled a learning rig even if RAM could hold a big model.
#   - MEMORY FIT: a Q4 model needs roughly (params_in_B * 0.7) GB + KV cache. Don't recommend a
#     model that won't fit RAM (CPU) or VRAM (GPU).
recommend_model() {
  if [ "$HAS_GPU" != "1" ]; then
    # No GPU: it's a learning rig regardless of RAM — the ~18K prefill is minutes/turn on CPU.
    if   [ "$RAM_FREE_GB" -ge 6 ]; then echo "MODEL: qwen3:1.7b"
    else echo "MODEL: qwen3:0.6b"; fi
    echo "VERDICT: CPU-only — learning rig, NOT a usable Claude Code agent (minutes/turn). Wiring + agent-loop mechanics work; for real use get a GPU."
    return
  fi
  # GPU: tier on VRAM, but never recommend a model that won't fit VRAM (Q4 ~ params*0.7 GB) or disk.
  if   [ "$VRAM_GB" -ge 24 ]; then echo "MODEL: qwen3:30b-a3b";  echo "VERDICT: Plenty of VRAM — 30B-A3B (30B quality, ~3B active) is the sweet spot for Claude Code."
  elif [ "$VRAM_GB" -ge 16 ]; then echo "MODEL: qwen3:14b";      echo "VERDICT: 14B is the floor for reliable tool calls and fits comfortably — genuinely usable Claude Code."
  elif [ "$VRAM_GB" -ge 8  ]; then echo "MODEL: qwen3:8b";       echo "VERDICT: 8B-class fits; okay for light agent use, may falter on complex multi-tool loops."
  else                             echo "MODEL: qwen3:4b";       echo "VERDICT: Small VRAM — 4B is marginal for agentic use; expect some malformed tool calls."
  fi
  # Disk guard.
  if [ "${DISK_FREE_GB:-0}" -lt 10 ]; then
    echo "VERDICT: WARNING: only ${DISK_FREE_GB} GB disk free — free space before pulling a large model."
  fi
}

echo "=== Recommendation ==="
recommend_model
echo
echo "See references/hardware-sizing.md for the full model-by-memory table and GPU guidance."
