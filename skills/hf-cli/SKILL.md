---
name: hf-cli
description: "Requires a terminal. Hugging Face Hub CLI (`hf`): download, upload and manage models, datasets, Spaces, buckets, repos, Jobs, papers, collections, discussions, webhooks and Inference Endpoints. Use whenever the user mentions hf, Hugging Face or huggingface-cli, or needs Hub storage or compute for checkpoints, data, agent traces, training or inference. Do not use without a terminal, or for Python code that only uses Hugging Face libraries without a Hub action."
compatibility: Requires a terminal where the `hf` CLI can be installed and run.
---

Generated with `huggingface_hub v2.7.0`. `hf` replaces the deprecated `huggingface-cli`. Install: `curl -LsSf https://hf.co/cli/install.sh | bash -s`.

## Commands

Only command names are listed here. Run `hf <command> --help` before using a command for the first time: it prints its arguments, flags and examples. Do not guess flags.

- `hf auth` — Manage authentication (login, logout, etc.): `list (ls)`, `login`, `logout`, `revoke`, `switch`, `token`, `whoami`
- `hf billing` — Manage billing on the Hub: `credits info`, `credits purchase-link`
- `hf buckets` — Commands to interact with buckets: `cp`, `create`, `delete`, `info`, `list (ls)`, `move`, `remove (rm)`, `settings`, `sync`
- `hf cache` — Manage local cache directory: `list (ls)`, `prune`, `rm`, `verify`
- `hf collections` — Interact with collections on the Hub: `add-item`, `create`, `delete`, `delete-item`, `info`, `list (ls)`, `update`, `update-item`
- `hf cp SRC [DST]` — Copy files between local paths, repositories, and buckets
- `hf datasets` — Interact with datasets on the Hub: `card`, `info`, `leaderboard`, `list (ls)`, `parquet`, `sql`
- `hf discussions` — Manage discussions and pull requests on the Hub: `close`, `comment`, `create`, `diff`, `edit`, `info`, `list (ls)`, `merge`, `rename`, `reopen`
- `hf download REPO_ID [FILENAMES]` — Download files from the Hub
- `hf endpoints` — Manage Hugging Face Inference Endpoints: `catalog deploy`, `catalog list (ls)`, `delete`, `deploy`, `describe`, `hardware`, `list (ls)`, `pause`, `resume`, `scale-to-zero`, `update`
- `hf env` — Print information about the environment
- `hf extensions (ext)` — Manage hf CLI extensions: `exec`, `install`, `list (ls)`, `remove (rm)`, `search`, `update`
- `hf jobs` — Run and manage Jobs on the Hub: `cancel`, `expose`, `hardware`, `inspect`, `labels`, `list (ls, ps)`, `logs`, `rerun`, `run`, `scheduled delete`, `scheduled inspect`, `scheduled labels`, `scheduled list (ls, ps)`, `scheduled reschedule`, `scheduled resume`, `scheduled run`, `scheduled suspend`, `scheduled trigger`, `scheduled uv run`, `ssh`, `stats`, `uv run`, `wait`
- `hf models` — Interact with models on the Hub: `card`, `info`, `list (ls)`
- `hf papers` — Interact with papers on the Hub: `info`, `list (ls)`, `read`, `search`
- `hf repos` — Manage repos on the Hub: `branch create`, `branch delete`, `cp`, `create`, `delete`, `delete-files`, `duplicate`, `list (ls)`, `move`, `settings`, `tag create`, `tag delete`, `tag list (ls)`
- `hf resource-groups` — Manage resource groups of an organization on the Hub: `assign`, `create`, `delete`, `info`, `list (ls)`, `unassign`, `update`
- `hf sandbox` — Run and manage experimental sandboxes on Hugging Face Jobs (list with `hf jobs ls --label hf-sandbox=1`): `cp`, `create`, `exec`, `kill`, `pool create`, `pool delete (rm)`, `pool ls (list)`, `process kill`, `process ls (list)`, `spawn`
- `hf skills` — Manage skills for AI assistants: `add`, `list (ls)`, `preview`, `update`
- `hf spaces` — Interact with spaces on the Hub: `card`, `dev-mode`, `hardware`, `hot-reload`, `info`, `list (ls)`, `logs`, `pause`, `restart`, `search`, `secrets add`, `secrets delete`, `secrets list (ls)`, `settings`, `ssh`, `templates`, `variables add`, `variables delete`, `variables list (ls)`, `volumes delete`, `volumes list (ls)`, `volumes set`, `wait`, `zero-gpu quota`
- `hf sync [SOURCE] [DEST]` — Sync files between local directory and a bucket
- `hf update` — Update the `hf` CLI to the latest version
- `hf upload REPO_ID [LOCAL_PATH] [PATH_IN_REPO]` — Upload a file or a folder to the Hub
- `hf version` — Print information about the hf version
- `hf webhooks` — Manage webhooks on the Hub: `create`, `delete`, `disable`, `enable`, `info`, `list (ls)`, `update`

## Golden paths

Check the login first:
```bash
hf auth whoami
```
If logged out, ask the user to run `hf auth login` or set `HF_TOKEN`. If they need to create a scoped token for you, send a prefilled link instead of steps, e.g. `https://huggingface.co/settings/tokens/new?displayName=my-sync&repos=bucket:user/my-bucket&repoPermissions=repo.write` (all params: https://huggingface.co/docs/hub/security-tokens#prefill-the-new-token-form-with-a-link).

Deploy a static Space and check it:
```bash
hf repos create myuser/my-space --type space --sdk static
hf upload myuser/my-space ./site --type space
hf spaces wait myuser/my-space || hf spaces logs myuser/my-space --build
```

Run a GPU Job and check it (`--secrets HF_TOKEN` passes your local token):
```bash
hf jobs hardware   # pick an `available` flavor
hf jobs uv run --flavor a10g-small --timeout 2h --scheduling-timeout 10m --secrets HF_TOKEN -d --label project=my-exp train.py
hf jobs wait JOB_ID || hf jobs logs JOB_ID
```

Push a container image to the Hub registry (`cr.hf.co`) and use it in a Job (needs the `hf-containers` extension):
```bash
hf extensions install hf-containers
hf containers create myuser/my-app --private
hf containers build -t cr.hf.co/myuser/my-app:v1 .   # or copy an existing image: hf containers copy python:3.12 cr.hf.co/myuser/my-app:v1
hf jobs run cr.hf.co/myuser/my-app:v1 python train.py
```

Share an agent session trace (the Hub's trace viewer renders raw `.jsonl` / `.json`, no conversion needed):
```bash
hf upload myuser/agent-sessions ./session.jsonl --type dataset --private
hf datasets ls myuser/agent-sessions
```

Or keep a sessions folder synced to a bucket as you work:
```bash
hf buckets create myuser/agent-sessions --private
hf sync ./sessions hf://buckets/myuser/agent-sessions
```

Always default to `--private` unless asked otherwise: session traces can contain secrets, tokens, local paths, or private code, so review or redact before making them public.

## Choosing the right resource

- Dataset repo vs bucket: use a repo for data to publish, share or version (git-based, keeps history); use a bucket (`hf buckets`, `hf sync`) for mutable S3-like storage without history, e.g. checkpoints, logs and intermediate artifacts. For session traces, a bucket suits quick sharing or syncing as you work, a dataset suits publishing many traces (e.g. for fine-tuning, RL post-training or analysis).
- Job vs sandbox: use `hf jobs` to run one command to completion (training, batch inference, evals, scheduled tasks); use `hf sandbox` for a machine to iterate on with repeated `exec` and `cp` calls, and kill it when done.
- `hf jobs uv run script.py` installs the script's dependencies (inline metadata or `--with`); `hf jobs run IMAGE COMMAND...` runs any Docker image.
- Group related Jobs (a sweep, retries, runs of one experiment or app) under a shared label with a unique `--name` each, e.g. `--label project=my-exp-123` or `--label app=my-app`: they are grouped in the UI and `hf jobs ls --label project=my-exp-123` lists them. Tag an existing Job with `hf jobs labels JOB_ID --name NAME --label project=my-exp-123` (`--label` replaces all its labels).

## Finding and moving files

- Search with `hf models ls` / `hf datasets ls` (`--search`, `--filter`, `--author`, `--sort`, `--limit`), `hf spaces search QUERY` and `hf papers search QUERY`; `hf datasets sql "SELECT ..."` queries a dataset's parquet files with DuckDB without downloading it.
- Remote files are addressed as `hf://[datasets/|spaces/|buckets/]namespace/name[@revision]/path` (no prefix means a model repo; buckets have no revision).
- `hf models ls REPO_ID` (same for datasets, Spaces and `hf buckets ls`) lists remote files and `hf models card REPO_ID` prints the README, without downloading anything.
- `hf download` stores files in the local cache and prints their path: pass filenames or `--include` / `--exclude` globs to fetch only what is needed, `--dry-run` to check sizes first, and `--local-dir` to get plain files in a folder.
- `hf upload` creates the repo if needed and resumes an interrupted upload when re-run. `hf cp` copies single files between local paths, repos and buckets (`-` for stdin/stdout); `hf sync` syncs folders with buckets.
- To read a repo or bucket as a local folder without downloading it, mount it with `hf-mount` (https://github.com/huggingface/hf-mount).

## Output and scripting

- Output is compact when an AI agent is detected; force a format with `--format [agent|auto|human|json|quiet]`, and pass `--no-truncate` for full values in human tables.
- Use `--json` and pipe into `jq` to extract only the fields you need (e.g. `hf models info openai-community/gpt2 --json | jq -r '.siblings[].rfilename'`); use `-q` to print one ID per line (e.g. `hf jobs ls -q | xargs hf jobs wait`).
- Lines starting with `Hint:` go to stderr, so stdout stays parseable; read them, they often name the next command to run.

## Staying up to date

`hf update` updates the CLI and this skill, and `hf extensions update` updates all installed extensions; `hf --skills` prints the skill.
