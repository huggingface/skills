---
name: hf-space-artifact
description: "Create and publish a Hugging Face Space as a live, shareable artifact: dashboards, charts, interactive reports, games, browser-ML demos (static HTML/JS, Transformers.js) or Python/GPU apps (Gradio, optionally ZeroGPU). Use when the user wants to build, deploy, host or share an app, demo, visualization or web page on Hugging Face, using hf_repo_create and hf_repo_write_files."
---

# Publish a Hugging Face Space (hf_repo_create + hf_repo_write_files)

A Space is a Hub repo that Hugging Face builds and serves at
`https://huggingface.co/spaces/OWNER/NAME`. You create it with
`hf_repo_create`, commit all its files at once with `hf_repo_write_files`, and
check it with `hf_repo_info`. The MCP connection is already authenticated:
never ask the user for a token and never suggest `hf auth login`, local `git`,
`hf upload` or local commands. There is no local filesystem; file contents are
strings you build in code.

Supporting files (read them with `resources/read`):

- `references/readme-frontmatter.md`: required `README.md` frontmatter for static and Gradio Spaces.
- `references/zerogpu.md`: ZeroGPU code rules (read before writing any `@spaces.GPU` app).

## 1. Pick the owner and check the plan

```python
me = hf_whoami()
owner = me["account"]["name"]          # or an org from me["organizations"][i]["name"]
is_pro = me["account"].get("isPro")    # orgs: me["organizations"][i].get("plan")
```

| Account | Static | Gradio + ZeroGPU (`zero-a10g`) | Gradio on `cpu-basic` / paid GPU |
|---------|--------|-------------------------------|----------------------------------|
| Free personal | yes | up to 2 Spaces (verified email, account > 30 days) | no |
| PRO personal | yes | up to 10 | yes; paid GPUs bill from creation |
| Team / Enterprise org | yes | up to 50 | yes; paid GPUs bill from creation |

Confirm before choosing any paid flavor: it bills the owner by the hour as soon
as the Space exists. `hf_hardware_flavors(scope="spaces")` lists Space flavors
and prices.

## 2. Choose the SDK

- **Static (`sdk="static"`), the default for UI artifacts**: dashboards,
  charts, interactive reports, games, calculators, client-side tools, and
  in-browser ML with Transformers.js / WebGPU
  (`import { pipeline } from "https://cdn.jsdelivr.net/npm/@huggingface/transformers"`).
  Free on every account, no build queue, no compute cost. Embed data in the
  page or ship it as a JSON file next to `index.html`.
- **Gradio (`sdk="gradio"`)**: only when Python must run server-side (a
  PyTorch model, Python-only libraries). On a free account it must use
  `flavor="zero-a10g"`. Launch with `demo.launch(mcp_server=True)` and give each
  handler a docstring and type hints so the app is callable through
  `hf_space_tools` / `hf_space_invoke`.

## 3. Create the Space

```python
created = hf_repo_create(repo=f"hf://spaces/{owner}/sales-dashboard", sdk="static", visibility="public")
# ZeroGPU Gradio app instead:
# created = hf_repo_create(repo=f"hf://spaces/{owner}/captioner", sdk="gradio", flavor="zero-a10g", visibility="public")
space = created["repo"]["uri"]          # pass this uri unchanged to later calls
```

- Hardware is set ONLY by `flavor` here. `suggested_hardware` or `hardware:`
  in `README.md` is ignored by the runtime.
- `sdk` defaults to `static` (or `gradio` when `flavor="zero-a10g"`).
- `visibility`: `public`, `private`, or `protected` (app public, files private).
- If creation is refused for `zero-a10g` (plan or 2-Space cap), explain it and
  offer a Static Space; never silently switch to a paid flavor.

## 4. Commit every file in ONE call

Every commit triggers a Space rebuild, so batch `README.md` and all app files
into a single atomic `hf_repo_write_files` call (max 100 changes):

```python
readme = """---
title: Sales Dashboard
emoji: 📊
colorFrom: blue
colorTo: indigo
sdk: static
app_file: index.html
short_description: Interactive Q3 sales dashboard
---
"""
hf_repo_write_files(
    repo=space,
    message="Publish dashboard",
    changes=[
        {"op": "put", "path": "README.md", "text": readme},
        {"op": "put", "path": "index.html", "text": index_html},
        {"op": "put", "path": "data.json", "text": json.dumps(rows)},
    ],
)
```

- Gradio: put `README.md`, `app.py` and `requirements.txt` in the same call.
  A fresh Space usually has a Hub-generated `README.md`; read it first
  (`hf_repo_read_text(uri=f"{space}/README.md")`) and keep its `sdk_version`
  instead of guessing.
- Binary assets: `{"op": "put", "path": "logo.png", "base64": ...}`.
- Later edits: one call with all `put` / `delete` / `move` changes. Use
  `createPr=True` to propose a change to a Space the user does not own.
- Keep the README frontmatter `sdk` equal to the SDK the Space was created with.

## 5. Verify it runs

```python
info = hf_repo_info(repos=[space], fields=["sdk", "runtime"])["items"][0]
stage = info.get("runtime", {}).get("stage")
```

Poll until the stage settles. Static Spaces are usually live within seconds;
Gradio builds take minutes (ZeroGPU model downloads longer).

- `RUNNING`: share `created["repo"]["url"]`.
- `BUILDING` / `APP_STARTING`: wait and check again; do not rewrite files.
- `CONFIG_ERROR`: fix `README.md` frontmatter (see `references/readme-frontmatter.md`).
- `NO_APP_FILE`: `app_file` does not exist.
- `BUILD_ERROR` / `RUNTIME_ERROR`: build and container logs are not available
  through these tools; ask the user to open the Space's Logs tab, or re-check
  `requirements.txt` and `app.py` against `references/zerogpu.md`.

`RUNNING` alone does not prove a Gradio app works. When launched with
`mcp_server=True`, call `hf_space_tools(space=space)` to list its tools, then
`hf_space_invoke(space=space, tool=..., arguments={...})` with a real input
(file inputs as public URLs). ZeroGPU calls spend the caller's quota.
