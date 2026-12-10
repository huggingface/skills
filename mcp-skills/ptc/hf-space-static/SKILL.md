---
name: hf-space-static
description: "Publish or update a static HTML/CSS/JS website, report, or browser artifact on Hugging Face Spaces. Use only when the user asks to host, deploy, or update a static page or client-side web artifact on a Hugging Face Space."
---

# Publish a Static Hugging Face Space (PTC)

MCP is already authenticated (`hf_whoami`); never ask for tokens or suggest `hf auth login`, `hf`, `git`, or local shell commands. Plain `sdk="static"` is free on every account with no hardware or build queue—ship ready-to-serve HTML/CSS/JS (use native ES modules or CDN imports; do **not** set `app_build_command`, which requires billing and has no MCP log access).

- **Hygiene & visibility**: Strip secrets, internal URLs/names, speaker notes, and raw log/session IDs before committing—git history is permanent. Pin dataset/model revisions used to generate reports. MCP cannot change visibility after creation: set `visibility` (`"public"`, `"private"`, or PRO/Team `"protected"` = private repo + public page) on `hf_repo_create`, and use a separate `"private"` Space for unreviewed drafts.
- **`README.md` YAML frontmatter** (Git `pre-receive` rejects invalid metadata with `HTTP 400`): `sdk: static`, `title` (`<= 255` chars), optional `short_description` (**`<= 60` chars**), `app_file` (default `index.html`), optional `emoji` (single pictographic emoji), `colorFrom` + `colorTo` (**both** required to apply; strictly `red|yellow|green|blue|indigo|purple|pink|gray`), `pinned` (`bool`), `fullWidth` (`bool`, default `true`), `header` (`default` | `mini`). No `.` or `$` in keys; `.huggingface.yaml` overrides `README.md` if present.
- **Optional frontmatter**: Lowercase `custom_headers` (`cross-origin-opener-policy`: `same-origin|same-origin-allow-popups`, `cross-origin-embedder-policy`: `credentialless|require-corp|unsafe-none`, `cross-origin-resource-policy`: `same-site|same-origin|cross-origin`—pair COOP `same-origin` + COEP `credentialless`/`require-corp` for `SharedArrayBuffer`/WASM); `hf_oauth: true` (omit `openid` and `profile` from `hf_oauth_scopes`—added automatically).
- **Serving (`https://<subdomain>.static.hf.space`)**: Use relative asset paths (`./app.js`, `./data.json`) and prefer self-contained assets. Root `/` `302`-redirects to `/${basename(app_file)}`; `/page` resolves `/page.html`; **no SPA history fallback** (unknown paths `404`—use `#/...` hash routing or `.html` files).

## Publish & Verify

1. **Owner**: `owner = hf_whoami()["account"]["name"]` (or `organizations[i]["name"]`).
2. **Create**: `space = hf_repo_create(repo=f"hf://spaces/{owner}/{name}", sdk="static", visibility="public")["repo"]["uri"]` (`source=...` without `sdk` to duplicate).
3. **Commit atomically**: Fresh `static` Spaces seed `README.md`, `index.html`, and `style.css` (immediately `RUNNING`). Batch `README.md`, `index.html`, assets (`text=...` or standard `base64=...`), and `{"op": "delete", "path": "style.css"}` (only when present) into **one** `hf_repo_write_files(repo=space, message=..., changes=[...])` call (`createPr=True` for external repos; `parentCommit` for concurrency). Writes never prune unlisted files—delete obsolete existing paths explicitly on updates.
4. **Verify**: Save `oid = write["commit"]["oid"]` and `commit_url = write["commit"]["url"]`. Poll `hf_repo_info(repos=[space], fields=["sha", "visibility", "subdomain", "runtime"])["items"][0]` until `sha == oid` and `runtime["stage"] == "RUNNING"` (diagnose `CONFIG_ERROR` / `NO_APP_FILE`), and confirm the committed revision via `hf_repo_read_text(uri=f"{space}@{oid}/index.html")` or `hf_repo_list_files(repo=space, revision=oid)` (`RUNNING` alone can reflect the seed/prior commit). If the host has a URL/browser tool, verify a release-specific marker at `https://{subdomain}.static.hf.space` (following `/` `302` with bounded retry). Return the Space URL, live `.static.hf.space` URL, and `commit_url`.
