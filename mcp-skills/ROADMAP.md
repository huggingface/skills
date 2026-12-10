# MCP Skills Checklist & Gating Backlog

Tracked launch skills, staged review drafts, and gating decisions for `mcp-skills/`.

## Launch Set (`mcp-skills/manifest.yaml`)

- [x] **`hf-space-static`** (`legacy` + `ptc`) — Zero-build Static Spaces (`sdk: static`), free on all accounts.
- [x] **`hf-share-trace`** (`legacy` + `ptc`) — Native Hub trace formats (`claude_code`, `codex`, `pi`, `openclaw`, `droid`, `hermes`, `atif`, `openrouter`) + `STS-Format` fallback to Buckets/Datasets.

## Staged in `mcp-skills/review/` (Held Back from Launch)

- [ ] **`hf-space-artifact` -> split/narrow to `hf-space-gradio`** (`review/legacy/hf-space-artifact`, `review/ptc/hf-space-artifact`, `review/_common/spaces/references/`)
  - Narrow activation strictly to server-side Python / `@spaces.GPU` Gradio Spaces (`zero-a10g` free tier: cap 2 for verified accounts >= 30 days old; `cpu-basic` gated to PRO/Team) so static web requests stay on `hf-space-static`.
- [ ] **`hf-jobs`** (`review/legacy/hf-jobs`, `review/ptc/hf-jobs`) — Batch `uv` Python and Docker workloads on HF Jobs (`canManageJobsAndSandboxes`).
- [ ] **`hf-sandbox`** (`review/legacy/hf-sandbox`, `review/ptc/hf-sandbox`) — Interactive Linux/GPU sandboxes (`canManageJobsAndSandboxes`).

## Planned Skills

- [ ] **`hf-space-node` — Node.js SPAs & Backend Servers on Spaces**
  - **Scope**:
    1. *Built Static SPA (`sdk: static` + `app_build_command` + `app_file`)*: Runs 5-min `huggingface/space-build` job (`node:22-bullseye-slim`: Node 22, `npm`, `pnpm`, `yarn`; no `bun`; auto-installs from root `package.json`) and uploads `OUTPUT_PATH = dirname(app_file)` to `refs/convert/build` (`app_file` **must** be in a build subdir like `dist/index.html`, never root `index.html` which uploads `node_modules`). Space secrets are not passed to static builds (public variables only).
    2. *Node Server (`sdk: docker` + root `Dockerfile`)*: Default port `7860` (or integer `app_port` `1025..65535`), UID `1000` (`FROM node:22-slim`, `RUN mkdir -p /app && chown node:node /app`, `USER node`, `WORKDIR /app`, `COPY --chown=node:node . .`).
  - **Billing & plan gates (`moon-landing`)**:
    - `sdk: static` + `app_build_command` requires `owner.canPay()` (payment method or prepaid credits; free tier has `recurringCredits: []`, otherwise Space lands in `CONFIG_ERROR`).
    - `sdk: docker` on `cpu-basic` ($0/hr, 48h idle sleep) is gated to **PRO** (personal, cap 20) or **Team/Enterprise** (`FREE_CPU_DEFAULT_QUOTA = 0`); paid flavors (`cpu-upgrade` $0.03/hr, GPUs) only require `canPay()` (`HTTP 402` otherwise).
  - **Delivery / gating questions to decide**:
    - *Profile gating*: Consider `ptc`-only initially (`hf_repo_write_files` commits multi-file Node projects atomically; `legacy` `hf_fs_write` commits one file per call and `triggerSpaceBuild` does not cancel in-flight build jobs).
    - *Capability gating*: `hf-mcp-server` `AuthCapabilities` does not yet track `isPro` / paid-org plan or `canPay` (`/api/whoami-v2` exposes `isPro` and org `plan`, not `canPay`). Decide whether to gate on a new capability flag or ship ungated with runtime preflight notes.
    - *Log visibility*: Neither MCP profile currently exposes `/api/spaces/:ns/:repo/logs/build` or `/logs/run`, making bundler/Dockerfile debugging blind over MCP unless a Space logs tool is added.
- [ ] **`hf-dataset-publish` — Small Dataset & Eval Cohort Publishing**
  - Clean dataset repo creation, Parquet/JSONL upload, and `README.md` dataset-card YAML validation over MCP (`canCreateRepos` + `canWriteFiles`).
- [ ] **`hf-buckets` — Storage Bucket Staging & Sync Patterns**
  - Using `hf://buckets/...` alongside Jobs and Sandboxes for mutable checkpoints and large artifacts without git LFS history bloat.
