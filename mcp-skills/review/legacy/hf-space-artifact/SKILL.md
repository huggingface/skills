---
name: hf-space-artifact
description: "Create and publish a Hugging Face Space as a live, shareable artifact: dashboards, charts, interactive reports, games, browser-ML demos (static HTML/JS, Transformers.js) or Python/GPU apps (Gradio, optionally ZeroGPU). Use when the user wants to build, deploy, host or share an app, demo, visualization or web page on Hugging Face, using create_repo and hf_fs_write."
---

# Publish a Hugging Face Space (create_repo + hf_fs_write)

A Space is a Hub repo that Hugging Face builds and serves at
`https://huggingface.co/spaces/OWNER/NAME`. You create it with `create_repo`,
write its files with `hf_fs_write`, and check it with `hub_repo_details`. The
MCP connection is already authenticated: never ask the user for a token and
never suggest `hf auth login`, local `git`, `hf upload` or local commands. There
is no local filesystem or shell; all file contents go in tool arguments.

Supporting files (read them with `resources/read`):

- `references/readme-frontmatter.md`: required `README.md` frontmatter for static and Gradio Spaces.
- `references/zerogpu.md`: ZeroGPU code rules (read before writing any `@spaces.GPU` app).

## 1. Pick the owner and check the plan

Call `hf_whoami` (no arguments). Use `account.name` as `OWNER` unless the user
names an organization from `organizations[].name`. `account.is_pro` and
`organizations[].plan` decide what hardware is possible:

| Account | Static | Gradio + ZeroGPU (`zero-a10g`) | Gradio on `cpu-basic` / paid GPU |
|---------|--------|-------------------------------|----------------------------------|
| Free personal | yes | up to 2 Spaces (verified email, account > 30 days) | no |
| PRO personal | yes | up to 10 | yes; paid GPUs bill from creation |
| Team / Enterprise org | yes | up to 50 | yes; paid GPUs bill from creation |

Confirm before choosing any paid flavor (`t4-small`, `l4x1`, `a10g-small`,
`a100-large`, ...): it bills the owner by the hour as soon as the Space exists.

## 2. Choose the SDK

- **Static (`sdk: "static"`), the default for UI artifacts**: dashboards,
  charts, interactive reports, games, calculators, client-side tools, and
  in-browser ML with Transformers.js / WebGPU
  (`import { pipeline } from "https://cdn.jsdelivr.net/npm/@huggingface/transformers"`).
  Free on every account, no build queue, no compute cost. Embed data directly
  in the page or ship it as a JSON file next to `index.html`.
- **Gradio (`sdk: "gradio"`)**: only when Python must run server-side (a model
  in PyTorch, Python-only libraries). On a free account it must use
  `hardware: "zero-a10g"`. Launch with `demo.launch(mcp_server=True)` and give
  each handler a docstring and type hints so the app is callable as an MCP tool.

## 3. Create the Space

```json
{"uri": "hf://spaces/OWNER/NAME", "sdk": "static", "visibility": "public"}
```

ZeroGPU Gradio app:

```json
{"uri": "hf://spaces/OWNER/NAME", "sdk": "gradio", "hardware": "zero-a10g", "visibility": "public"}
```

- Hardware is set ONLY by the `hardware` argument here. `suggested_hardware`
  or `hardware:` in `README.md` is ignored by the runtime.
- `visibility`: `public`, `private`, or `protected` (app public, files private).
- If the result reports a plan or quota refusal for `zero-a10g`, explain it and
  offer a Static Space; do not silently fall back to a paid flavor.
- Pick a new `NAME`; check the result `url` and use it in later steps.

## 4. Write the files

Each `hf_fs_write` `put` is a separate commit, and every commit triggers a
Space rebuild. Write dependencies and code first and `README.md` last, so the
final build uses the complete file set:

```json
{"cmd": "put", "args": ["hf://spaces/OWNER/NAME/index.html", "-m", "Add dashboard"], "content": "<!doctype html>..."}
```

```json
{"cmd": "put", "args": ["hf://spaces/OWNER/NAME/README.md", "-m", "Configure Space"], "content": "---\ntitle: Sales Dashboard\nemoji: 📊\ncolorFrom: blue\ncolorTo: indigo\nsdk: static\napp_file: index.html\nshort_description: Interactive Q3 sales dashboard\n---\n"}
```

- Static: `index.html` (plus any `.js`, `.css`, `.json` assets with relative
  paths), then `README.md`.
- Gradio: `requirements.txt`, then `app.py`, then `README.md`. A fresh Space
  usually has a Hub-generated `README.md`; read it first with `hf_fs`
  (`{"operations": [{"cmd": "cat", "args": ["hf://spaces/OWNER/NAME/README.md"]}]}`) and keep its
  `sdk_version` instead of guessing a Gradio version.
- Binary assets: add `--base64` to `args` and pass base64 in `content`.
- Keep the README frontmatter `sdk` equal to the SDK the Space was created with.

## 5. Verify it runs

The legacy tools do not expose the Space runtime stage (`RUNNING`,
`BUILDING`, `CONFIG_ERROR`, ...) or build/container logs, so do not poll for
them:

- `create_repo` returns the initial `hardware` (requested, current, stage)
  only when `hardware` was passed.
- `hub_repo_details` (`{"repo_ids": ["OWNER/NAME"], "repo_type": "space"}`)
  confirms the Space exists, its SDK and its link; it does not report the stage.

Then:

- **Static**: share `https://huggingface.co/spaces/OWNER/NAME` right away;
  static Spaces are live within seconds.
- **Gradio launched with `mcp_server=True`**: builds take minutes (ZeroGPU
  model downloads longer). Test readiness and execution with `dynamic_space`:
  `{"operation": "view_parameters", "space_name": "OWNER/NAME"}`, then
  `{"operation": "invoke", "space_name": "OWNER/NAME", "parameters": {...}}`
  with a real input. If it is not reachable yet, wait and retry rather than
  rewriting files.
- **Build or startup failure**: send the user to the Space URL and its Logs
  tab, and re-check `README.md` against `references/readme-frontmatter.md`
  (config errors, missing `app_file`) and `requirements.txt` / `app.py`
  against `references/zerogpu.md` (ZeroGPU pitfalls).

## Updating an existing Space

Overwrite files with the same `put` call; delete with
`{"cmd": "rm", "args": ["hf://spaces/OWNER/NAME/old.js", "-m", "Remove old asset"]}`.
Use `--create-pr` when you should propose rather than push a change to a Space
the user does not own.
