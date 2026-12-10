---
name: hf-space-static
description: "Publish or update a static HTML/CSS/JS website, report, or browser artifact on Hugging Face Spaces. Use only when the user asks to host, deploy, or update a static page or client-side web artifact on a Hugging Face Space."
---

# Publish a Static Hugging Face Space

MCP is already authenticated (`hf_whoami`); never ask for tokens or suggest `hf auth login`, `hf`, `git`, or local shell commands. Plain `sdk: "static"` is free on every account with no hardware or build queue—ship ready-to-serve HTML/CSS/JS (use native ES modules or CDN imports; do **not** set `app_build_command`, which requires billing and has no MCP log access).

- **Hygiene & visibility**: Strip secrets, internal URLs/names, speaker notes, and raw log/session IDs before committing—git history is permanent. Pin dataset/model revisions used to generate reports. MCP cannot change visibility after creation: set `visibility` (`"public"`, `"private"`, or PRO/Team `"protected"` = private repo + public page) on `create_repo`, and use a separate `"private"` Space for unreviewed drafts.
- **`README.md` YAML frontmatter** (Git `pre-receive` rejects invalid metadata with `HTTP 400`): `sdk: static`, `title` (`<= 255` chars), optional `short_description` (**`<= 60` chars**), `app_file` (default `index.html`), optional `emoji` (single pictographic emoji), `colorFrom` + `colorTo` (**both** required to apply; strictly `red|yellow|green|blue|indigo|purple|pink|gray`), `pinned` (`bool`), `fullWidth` (`bool`, default `true`), `header` (`default` | `mini`). No `.` or `$` in keys; `.huggingface.yaml` overrides `README.md` if present.
- **Optional frontmatter**: Lowercase `custom_headers` (`cross-origin-opener-policy`: `same-origin|same-origin-allow-popups`, `cross-origin-embedder-policy`: `credentialless|require-corp|unsafe-none`, `cross-origin-resource-policy`: `same-site|same-origin|cross-origin`—pair COOP `same-origin` + COEP `credentialless`/`require-corp` for `SharedArrayBuffer`/WASM); `hf_oauth: true` (omit `openid` and `profile` from `hf_oauth_scopes`—added automatically).
- **Serving (`https://<subdomain>.static.hf.space`)**: Use relative asset paths (`./app.js`, `./data.json`) and prefer self-contained assets. Root `/` `302`-redirects to `/${basename(app_file)}`; `/page` resolves `/page.html`; **no SPA history fallback** (unknown paths `404`—use `#/...` hash routing or `.html` files).

## Publish & Verify

1. **Owner**: Call `hf_whoami` (`{}`) and use `account.name` (or `organizations[].name`) as `OWNER`.
2. **Create**: Call `create_repo` with `{"uri": "hf://spaces/OWNER/NAME", "sdk": "static", "visibility": "public"}` (`"source_uri"` without `"sdk"` to duplicate).
3. **Write files**: Fresh `static` Spaces seed `README.md`, `index.html`, and `style.css` (immediately `RUNNING`). Each `hf_fs_write` (`put` / `rm`) is a separate commit: `put` assets first (`"--base64"` in `args` for binary), `rm` unused `hf://spaces/OWNER/NAME/style.css` (only if present), then `put` `index.html` and `README.md` last (`"--create-pr"` for external repos; `"--parent-commit"` for SHA guard). Writes never prune unlisted files—`rm` obsolete existing paths explicitly on updates.
4. **Verify**: Capture `commit.oid` and `commit.url` from the final `hf_fs_write`, and confirm `@<oid>` via `hf_fs` (`{"operations": [{"cmd": "ls", "args": ["hf://spaces/OWNER/NAME@<oid>"]}, {"cmd": "cat", "args": ["hf://spaces/OWNER/NAME@<oid>/index.html"]}]}`). Do not poll `hub_repo_details` (omits `stage`/`subdomain` and fails on private Spaces). Standard live hosts follow `https://<owner>-<name>.static.hf.space` (lowercased, `.`/`_` -> `-`, hashed past 56 chars or on collision); if the host has a URL/browser tool, verify a release-specific marker at the live URL (following `/` `302` with bounded retry). Return `https://huggingface.co/spaces/OWNER/NAME` and `commit.url`.
