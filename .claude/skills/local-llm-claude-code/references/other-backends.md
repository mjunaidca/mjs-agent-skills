# Other backends (vLLM, LM Studio, llama.cpp)

Three backends now serve the **Anthropic Messages API natively** (no proxy): **Ollama** (≥0.14),
**LM Studio** (≥0.4.1), and **llama.cpp** (`llama-server`, added late 2025/early 2026). The rest
speak OpenAI format and need a translation layer. NOTE: the native list changes fast — verify
against current docs before asserting.

## LM Studio (≥ 0.4.1)
Native Anthropic-compatible endpoint — no proxy. Point Claude Code at its local server URL
(default `http://localhost:1234`) with the same three env vars. Otherwise identical.

## llama.cpp / llama-server (native, new)
`llama-server` now implements the Anthropic Messages API — no proxy needed. Good when you want
low-level GGUF/quant control. Wire it with the same three env vars pointed at its port.

## vLLM
High-throughput, GPU-focused, **OpenAI-compatible only**. To use with Claude Code you need a proxy
that converts Anthropic ↔ OpenAI:
- **LiteLLM** (`litellm --model ...`) exposes an Anthropic `/v1/messages` passthrough.
- Point `ANTHROPIC_BASE_URL` at the LiteLLM proxy, not at vLLM directly.
Use vLLM when serving many concurrent users on a GPU server; overkill for single-user local coding.

## Decision
- Single user, want it simplest → **Ollama** (this skill's default), **LM Studio**, or
  **llama.cpp** — all native, no proxy.
- GPU server, many users / max throughput → **vLLM + LiteLLM**.
- Want low-level control / exotic quant → **llama.cpp** (native now) or **TabbyAPI + LiteLLM**.

The three env vars (`ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_API_KEY=""`) are the
same for every backend — only the URL (and whether a proxy sits in front) changes.
