# Space `README.md` frontmatter

Every Space needs a `README.md` whose YAML frontmatter configures the build. A
bad value surfaces as `CONFIG_ERROR` and the Space does not start. Full option
list: https://huggingface.co/docs/hub/spaces-config-reference

## Static Space

```yaml
---
title: Sales Dashboard
emoji: 📊
colorFrom: blue
colorTo: indigo
sdk: static
app_file: index.html
short_description: Interactive Q3 sales dashboard
pinned: false
---
```

- `app_file` defaults to `index.html`; set it when the entry page lives elsewhere.
- Everything under the repo root is served as-is. Reference assets with
  relative paths (`./app.js`, `./data.json`), never absolute `/` paths.
- A built SPA can set `app_build_command: npm run build` and
  `app_file: dist/index.html`; plain HTML + ES modules from a CDN need no build.

## Gradio Space

```yaml
---
title: Image Captioner
emoji: 🖼️
colorFrom: purple
colorTo: pink
sdk: gradio
sdk_version: 6.0.0        # placeholder: use the current stable Gradio
app_file: app.py
python_version: "3.12"
short_description: Caption images with a vision-language model
startup_duration_timeout: 30m
---
```

- `sdk_version` is required for Gradio and pins the Gradio release; it is the
  ONLY place Gradio is versioned (never list `gradio` in `requirements.txt`).
  Do not copy the placeholder above. A newly created Space usually already has
  a Hub-generated `README.md` with the current `sdk_version`: read it and keep
  that value.
- `python_version` must be quoted (`"3.12"`); unquoted `3.10` is parsed as the
  number `3.1`. Pin it for ZeroGPU (`"3.12"` is a safe choice).
- `startup_duration_timeout` (default `30m`) bounds model download + load at
  boot; raise it (e.g. `1h`) for very large checkpoints.

## Field rules that commonly break builds

| Field | Rule |
|-------|------|
| `colorFrom` / `colorTo` | Only `red`, `yellow`, `green`, `blue`, `indigo`, `purple`, `pink`, `gray`. |
| `short_description` | At most 60 characters; longer values are rejected. |
| `emoji` | A single emoji. |
| `sdk` | `static`, `gradio` or `docker`; must match the SDK the Space was created with unless you are deliberately switching it. |
| `app_file` | Must exist in the repo (`NO_APP_FILE` otherwise). |
| `models` / `datasets` | Optional lists of Hub IDs; they only add links on the Space page. |
| `license`, `tags` | Optional metadata. |

## Hardware is NOT configured here

`suggested_hardware` (and any `hardware:` key) in the README is informational
and ignored by the runtime. Hardware is chosen only when the Space is created
(legacy `create_repo` `hardware`, PTC `hf_repo_create` `flavor`). A Gradio
Space created without ZeroGPU or a paid flavor lands on `cpu-basic`, which
needs a paid plan.

## `requirements.txt` (Gradio)

- Do not list `gradio`, `spaces` or `huggingface_hub`: they are preinstalled
  and platform-managed; pinning them breaks resolution or the ZeroGPU runtime.
- List everything else you import (`transformers`, `diffusers`, `accelerate`,
  `sentencepiece`, `torchvision`, `pillow`, ...).
- Leave `torch` unpinned unless a dependency forces it (ZeroGPU accepts only
  the torch versions listed in `zerogpu.md`).
