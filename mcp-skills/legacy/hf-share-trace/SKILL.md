---
name: hf-share-trace
description: "Share or publish agent session traces to Hugging Face Hub (natively renders Claude Code, Codex, Pi, OpenClaw, Factory Droid, Hermes, Harbor ATIF, OpenRouter Broadcast, and STS-Format JSONL). Use only when the user asks to share, upload, or export a session or agent trace to Hugging Face."
---

# Share an Agent Session Trace on Hugging Face

Check authentication with `hf_whoami` first. If signed out, or if `create_repo` / `hf_fs_write` are unavailable, tell the user to create a free account at https://hf.co/join (if needed) and reconnect with Hugging Face sign-in (`?login`) granting repository write/contribute permissions (`contribute-repos` / `write-repos` scopes, or a write PAT)—never ask them to paste tokens or suggest `hf auth login`.

- **Privacy & destination**: Traces contain prompts, tool I/O, local paths, private code, and secrets. **Default to `visibility: "private"`** unless the user explicitly requests `"public"` after redacting sensitive values. Prefer a **Storage Bucket** (`hf://buckets/OWNER/BUCKET/PATH`, free on all accounts, no git commit history) for individual or rolling traces; use a **Dataset** (`hf://datasets/OWNER/REPO/PATH`, auto-tagged `format:agent-traces` in Data Studio) for curated benchmarks.

## 1. Locate a Native Trace or Build `STS-Format`

Hub sniffs the first **64 KB / 8 lines** of `.jsonl` and `.json` files:

- **Native `.jsonl` formats** (upload unmodified; every line must be valid single-line JSON, `.jsonl` extension required):
  - **Claude Code**: `~/.claude/projects/<project-slug>/<session-uuid>.jsonl` (`/` and `.` in absolute cwd become `-`; skip `<session-uuid>/subagents/` unless sharing a subagent).
  - **Codex**: `~/.codex/sessions/YYYY/MM/DD/rollout-<ts>-<uuid>.jsonl` (or `~/.codex/archived_sessions/`); shared across workspaces—match line 1 `session_meta.payload.cwd` / `payload.id`.
  - **Pi / OpenClaw**: `~/.pi/agent/sessions/**/*.jsonl` · **Factory Droid**: `~/.factory/sessions/*.jsonl` · **Hermes**: exported `.jsonl` (`hermes sessions export`).
- **Native `.json` formats** (`.json` extension required):
  - **Harbor ATIF**: `"schema_version": "ATIF-..."` **must** be the **first root key**, with `"steps": [...]`.
  - **OpenRouter Broadcast**: `{"trace":{"id":...,"input":{"messages":[...]}}}` (final file per `trace.sessionId` holds the full session).
- **Subtleties & fallback (`STS-Format`)**:
  - *In-flight & size limits*: On local CLI hosts (`claude-code`, `codex`), the active turn is still mid-write (drop any unterminated trailing line), and raw `.jsonl` logs with large file reads or base64 images will truncate if echoed through LLM tool-call tokens. Upload raw `.jsonl` over MCP only when compact enough to pass intact.
  - *Missing, oversized, or unsupported source trace*: **Warn the user explicitly** when the raw trace file is inaccessible (e.g. web/desktop chat), unsupported, or too large to pass verbatim over MCP (note that a reconstructed trace only covers visible turns and omits uncompacted tool payloads, exact timestamps, and token/cost telemetry). **When asked or confirmed, generate `STS-Format` (`.jsonl`)** from visible user/assistant/tool turns only:
    - **Line 1 (required header)**: `{"type":"session","harness":"<agent-id>","id":"<session-id>","name":"<optional-title>"}` (`"llama.app"` and `"chat-ui"` have custom Hub icons; any `<agent-id>` renders with its label).
    - **Following lines**: `{"type":"message","message":{"role":"user"|"assistant"|"system"|"tool","content":"...","toolCalls":[{"id":"c1","function":{"name":"...","arguments":"{...}"}}],"toolCallId":"c1","timestamp":1750000000000,"model":"..."}}` (`role` and `content` required; `arguments` **must** be a JSON-encoded string; `role:"tool"` stitches to `toolCalls[].id` via `toolCallId`).

## 2. Upload & Return the Viewer URL

1. **Owner & repo**: Call `hf_whoami` (`{}`) for `account.name` (or `organizations[].name`). Create destination if needed via `create_repo`: `{"uri": "hf://buckets/OWNER/BUCKET", "visibility": "private"}` (or `hf://datasets/...`; reuse if already created).
2. **Write**: Call `hf_fs_write`: `{"cmd": "put", "args": ["hf://buckets/OWNER/BUCKET/PATH.jsonl"], "content": "..."}` (buckets forbid `--branch`, `--create-pr`, `--description`, `--parent-commit`; pass `"-m"` on datasets).
3. **Verify**: Confirm the uploaded header via `hf_fs`: `{"operations": [{"cmd": "cat", "args": ["hf://buckets/OWNER/BUCKET/PATH.jsonl", "--max-bytes", "4096"]}]}`.
4. **Share the Hub Trace Viewer URL** (do **not** share `/resolve/...`—it downloads raw text):
   - **Bucket**: `https://huggingface.co/buckets/OWNER/BUCKET/tree/PATH` (`/blob/` 404s on buckets; `/tree/PATH` opens the interactive Trace Viewer).
   - **Dataset**: `https://huggingface.co/datasets/OWNER/REPO/blob/main/PATH`.
