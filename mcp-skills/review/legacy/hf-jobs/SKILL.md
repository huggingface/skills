---
name: hf-jobs
description: "Run batch Python (uv scripts) or Docker workloads on Hugging Face Jobs cloud CPUs and GPUs with the hf_jobs tool: dataset processing and analysis, evaluation, fine-tuning and training, batch inference, synthetic data generation and scheduled recurring jobs. Use when work needs real compute, GPUs, installed libraries or more time than a chat turn, or must run unattended."
---

# Hugging Face Jobs (hf_jobs)

A Job runs a container on Hugging Face infrastructure and bills the owner
while it runs. There is no local shell or Python: the whole workload is the
`script` (or `command`) you submit. The MCP connection is already
authenticated: never ask the user for a token or suggest `hf auth login`.
Call `hf_jobs` with `{}` for full usage, or `{"operation": "uv", "args": {"help": true}}`.

## The rules that lose work or money

1. **The container disk is ephemeral.** Everything written locally vanishes
   when the job ends. Persist results during and at the end of the run: push
   to a Hub repo (`push_to_hub`, `HfApi().upload_folder`) or write to a
   mounted writable bucket (`hf://buckets/OWNER/BUCKET:/output:rw`).
   Checkpoint long training runs periodically, not only at the end.
2. **Forward auth, never embed it.** Jobs do not inherit the MCP token. For
   private/gated data or any upload, pass `"secrets": {"HF_TOKEN": "$HF_TOKEN"}`;
   the server substitutes the caller's token. Never put a token in `script`,
   `env` or `command`.
3. **Size `timeout`.** The default is `30m`; the job is killed at the limit
   and unsaved work is lost. Give training and evaluation headroom (`"2h"`,
   `"6h"`).
4. **Smoke-test first.** Run on a tiny slice (`--limit 100`, `max_steps=5`) on
   `cpu-basic` or a small GPU before a multi-hour GPU run.
5. **Never resubmit because logs stopped.** A submitted job is live and
   billed. If log tailing ends or times out, follow up with `logs` / `inspect`
   on the returned job ID; only resubmit after `inspect` shows `ERROR`.

## Submit a uv script

```json
{
  "operation": "uv",
  "args": {
    "script": "import os\nfrom datasets import load_dataset\nds = load_dataset('OWNER/DATA', split='train[:100]')\nds = ds.map(lambda r: {'n': len(r['text'])})\nds.push_to_hub('OWNER/DATA-stats', token=os.environ['HF_TOKEN'])\nprint('done', len(ds))",
    "with_deps": ["datasets"],
    "flavor": "cpu-upgrade",
    "timeout": "1h",
    "secrets": {"HF_TOKEN": "$HF_TOKEN"},
    "name": "data-stats",
    "detach": true
  }
}
```

- `script`: inline Python, an `https://` URL, or a `.py` path inside the image
  or a mounted volume. List every third-party package in `with_deps`; inline
  scripts are piped to `uv run -`, so do not rely on a PEP 723 header there
  (URLs and `.py` paths do honour it). `python` pins the interpreter, e.g. `"3.12"`.
- `script_args`: argv for the script, e.g. `["--limit", "100"]`.
- `detach: true` returns the job ID at once; `false` (default) also tails
  about 10 s of logs, which is rarely the end of the job.
- `operation: "run"` runs a Docker image with a literal argv `command`
  (`["python", "-c", "..."]`; use `["/bin/sh", "-lc", "..."]` for pipes).

## Hardware

`flavor` defaults to `cpu-basic`. CPU: `cpu-basic`, `cpu-upgrade`,
`cpu-performance`, `cpu-xl`. GPU examples: `t4-small`, `l4x1`, `a10g-small`,
`a10g-large`, `l40sx1`, `a100-large`, `h200` (multi-GPU variants such as
`l4x4`, `a100x4`). Pick the smallest flavor whose VRAM fits the model; confirm
GPU cost with the user before long runs.

## Data in and out: volumes

```json
"volumes": ["hf://datasets/OWNER/DATA:/data:ro", "hf://buckets/OWNER/BUCKET:/output:rw"]
```

- Format `hf://TYPE/OWNER/NAME[/PATH]:/MOUNT[:ro|:rw]`, TYPE in `models`,
  `datasets`, `spaces`, `buckets`. Repos mount read-only; buckets can be
  read-write. Reads stream over FUSE (tens of MB/s): read large files
  sequentially, and shard big scans across parallel detached jobs.
- A bucket mounted `:rw` is the simplest durable output; files written there
  survive the job. Each volume needs a unique mount path.
- `hub_repo_details` gives dataset structure and parquet URLs, which are
  often faster to read than `load_dataset` for analysis jobs.

## Monitor

```json
{"operation": "logs", "args": {"job_id": "JOB_ID", "tail": 200}}
{"operation": "inspect", "args": {"job_id": "JOB_ID"}}
{"operation": "ps", "args": {"all": true, "labels": {"name": "data-stats"}}}
{"operation": "cancel", "args": {"job_id": "JOB_ID"}}
```

Stages: `RUNNING` -> `COMPLETED` | `ERROR` | `CANCELED`. Print a short final
summary from the script (metrics, output repo URL) so the end of the logs is
self-explanatory; `tail` is capped at 2000 lines. Share the job URL from the
submit result with the user.

## Recurring work

`"operation": "scheduled uv"` takes the same args plus `"schedule"` (cron such
as `"0 9 * * 1"` or `@hourly`, `@daily`, `@weekly`). Manage with
`scheduled ps`, `scheduled suspend`, `scheduled resume`, `scheduled delete`.
Every run is billed.
