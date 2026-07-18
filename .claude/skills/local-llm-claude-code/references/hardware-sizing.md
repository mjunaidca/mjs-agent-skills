# Hardware sizing & the two-threshold model

## The two thresholds (both must be cleared)

| Threshold | What it demands | Fixed by | NOT fixed by |
|-----------|-----------------|----------|--------------|
| **Capability** | Emit valid structured tool calls, every turn | Bigger model (≥14B) | Faster hardware |
| **Throughput** | Process Claude Code's ~18K-token prompt in seconds | A GPU | A smaller/smarter model |

A brilliant model on a CPU is unusably slow; a fast GPU running a 0.6B still malforms tool calls.
Cheap boxes miss **both**, which is why they're "learning rigs," not agents.

## Memory fit (rough Q4/GGUF rule)

Needed memory ≈ `params_in_B × ~0.7 GB` (weights) + KV cache (grows with `num_ctx`).
For a 1.7B at 32K ctx, budget ~1.4 GB weights + ~1 GB KV. MoE models load **all** experts into
memory (e.g. 30B-A3B needs ~30B worth of RAM/VRAM) but only compute ~3B/token — so MoE saves
compute, **not** memory.

## Model-by-memory table

| Model | Params | ~Q4 size | Min RAM/VRAM | Agent-capable? |
|-------|--------|----------|--------------|----------------|
| qwen3:0.6b | 0.6B | 0.5 GB | ~1 GB | ❌ malforms tool calls |
| qwen3:1.7b | 1.7B | 1.4 GB | ~2.5 GB | ❌ unreliable (skips/malforms tools) |
| qwen3:4b | 4B | 2.5 GB | ~5 GB | ⚠️ marginal |
| qwen3:8b | 8B | 4.9 GB | ~7 GB | ⚠️ okay for simple loops |
| **qwen3:14b** | 14B | ~9 GB | ~12 GB | ✅ **floor for reliable tool calls** |
| **qwen3:30b-a3b** | 30B MoE | ~18 GB | ~20–24 GB | ✅ **sweet spot** (30B quality, ~3B active) |
| qwen3:32b | 32B | ~20 GB | ~24 GB | ✅ strong, slower than the MoE |

## Verdict rules of thumb

- **No GPU** → label it a **learning rig** regardless of RAM. The 18K prefill on CPU is minutes/turn.
  (Measured on a 4-core EPYC: ~50–85 tok/s prefill, decaying with context → ~5–6 min/turn.)
- **GPU with <12 GB VRAM** → 8B-class; okay for light agent use.
- **GPU with 16–24 GB VRAM** → 14B or 30B-A3B → genuinely usable Claude Code.
- **GPU with ≥24 GB VRAM** → 30B-A3B / 32B comfortably.

## If the box can't do it
Recommend a **14B–30B model on a GPU** — even a modest rented cloud GPU. The Ollama install and
the three env vars are identical; only the model tag and hardware change. Nothing about the wiring
needs to be redone.

## Empirical data point (the session that produced this skill)
4-core AMD EPYC-Rome, 7.6 GB RAM, no GPU:
- qwen3:1.7b driving Claude Code: 31-min run, ~4/12 turns timed out, **1 malformed tool call ended it**.
- qwen3:0.6b: killed at a 10-min cap, never fired a loop.
- Conclusion: wiring + agent-loop mechanics all provably work; the box clears neither threshold.
