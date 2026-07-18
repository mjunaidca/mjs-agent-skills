# Troubleshooting: local LLM + Claude Code

Every failure mode observed, with the fix.

## Claude Code hangs / times out at ~3 minutes (HTTP 500 on `?beta=true`)
**Cause:** CPU too slow to process the ~18K-token system prompt before Claude Code's default
request timeout. **Fix:** `export API_TIMEOUT_MS=900000` (the launcher does this). If turns still
routinely time out, the box is under-powered — use a GPU / smaller prompt footprint isn't possible.

## Agent behaves erratically / ignores instructions
**Cause:** `num_ctx` too small (Ollama default 4096) → Claude Code's 18K prompt is silently
truncated. **Fix:** rebuild the model with `num_ctx ≥ 32768` (see `make-model.sh`). Confirm with
`ollama show <model>` → look for `num_ctx`.

## Model replies but the tool call is rejected: `args expected string, got object`
**Cause:** the model is too weak to emit valid structured tool calls (seen on 0.6B/1.7B).
**Fix:** use a ≥14B model. This is a **capability** limit — no config or hardware change fixes it.

## Responses are extremely slow and full of `<think>` reasoning
**Cause:** reasoning model (Qwen3, DeepSeek-R1) thinking by default. You **cannot** disable it via
the Anthropic `/v1/messages` path (no `think` field passes; no `PARAMETER think`; template edits
don't change the server-side parse — all verified). **Options:**
- Pick a non-reasoning model for Claude Code, or accept the overhead.
- For your OWN scripts (not Claude Code), call `/api/chat` with `"think": false` — that works and
  is a large speed win.

## `count_tokens` returns 404
**Not a bug** on Ollama v0.14+. Claude Code falls back to local token estimation. Only worry if it
**hangs** (no response) — that means Ollama is older than v0.14; upgrade.

## `connectors are disabled because ANTHROPIC_API_KEY ... is set`
Harmless warning. It appears because we set auth env vars; it just disables claude.ai connectors,
which aren't used with a local model.

## Disk fills up during install
The full Ollama tarball unpacks to ~3 GB (bundled GPU libs). Use `install-ollama.sh`, which strips
CUDA/ROCm/MLX → ~112 MB. On a GPU box you DO want those libs — remove the `--exclude` flags.

## First turn slow, later turns fast
Expected. Ollama's **prompt cache** reuses the static ~18K system-prompt prefix after turn 1, so
only the first turn pays full prefill. Context growth past the cached prefix re-triggers eval.

## Nothing listens on :11434
`ollama serve` isn't running. `install-ollama.sh` / `launch.sh` start it. Check
`~/.local/ollama/serve.log`. No systemd is used (user-space install).
