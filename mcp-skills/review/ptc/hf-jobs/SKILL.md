---
name: hf-jobs
description: "Run batch Python (uv scripts) or Docker workloads on Hugging Face Jobs cloud CPUs and GPUs with hf_job_run and hf_job_logs: dataset processing and analysis, evaluation, fine-tuning and training, batch inference, synthetic data generation and scheduled recurring jobs. Use when work needs real compute, GPUs, installed libraries or more time than a tool call, or must run unattended."
---

# Hugging Face Jobs (hf_job_run + hf_job_logs)

A Job runs a container on Hugging Face infrastructure and bills the owner
while it runs. The workload is the `script` (or `command`) you submit; nothing
runs on the MCP host. The MCP connection is already authenticated: never ask
the user for a token or suggest `hf auth login`.

## The rules that lose work or money

1. **The container disk is ephemeral.** Everything written locally vanishes
   when the job ends. Persist results during and at the end of the run: push
   to a Hub repo (`push_to_hub`, `HfApi().upload_folder`) or write to a
   mounted writable bucket (`hf://buckets/OWNER/BUCKET:/output:rw`).
   Checkpoint long training runs periodically, not only at the end.
2. **Forward auth with `forwardHfToken=True`.** It injects the caller's token
   as the `HF_TOKEN` secret, needed for private/gated data and any upload.
   Never put a token in `script`, `env` or `command`; `"$HF_TOKEN"` in `env` is
   rejected because env values are stored in plain text.
3. **Size `timeout`.** The default is `"30m"`; the job is killed at the limit
   and unsaved work is lost. Give training and evaluation headroom (`"2h"`,
   `"6h"`).
4. **Smoke-test first.** Run on a tiny slice (`--limit 100`, `max_steps=5`) on
   `cpu-basic` or a small GPU before a multi-hour GPU run.
5. **Never resubmit because logs stopped.** Once `hf_job_run` returns a job, it
   is live and billed, even if the call reports a log or progress problem.
   Follow up with `hf_job_logs` / `hf_job_get` on `job["id"]`.

## Submit a uv script

```python
run = hf_job_run(
    script=SCRIPT,                         # inline Python, an https:// URL, or a .py path in the image/volume
    dependencies=["datasets", "polars"],  # always list third-party packages here
    scriptArgs=["--limit", "100"],
    flavor="cpu-upgrade",
    timeout="1h",
    forwardHfToken=True,
    volumes=["hf://datasets/OWNER/DATA:/data:ro"],
    labels={"name": "data-stats"},
    waitSeconds=0,                         # 0: return at once; up to 120 to stream early logs
)
job = run["job"]                           # job["id"], job["url"], job["status"]["stage"]
```

- Inline scripts are piped to `uv run -`; do not rely on a PEP 723 header
  there, put packages in `dependencies` (URLs and `.py` paths do honour PEP 723).
  `python="3.12"` pins the interpreter.
- `command=["python", "-c", "..."]` with `image=...` runs a Docker image
  instead (argv, no shell; use `["/bin/sh", "-lc", "..."]` for pipes). Pass
  exactly one of `script` or `command`.
- Use `waitSeconds=0` to launch several shards in parallel, then poll each.
- `secrets={...}` holds other credentials; values are never echoed.

## Hardware

`hf_hardware_flavors(scope="jobs")` returns live flavor IDs, VRAM, price and
queue availability; pass `items[].id` as `flavor` (default `cpu-basic`).
Pick the smallest flavor whose VRAM fits, prefer ones marked available, and
confirm GPU cost with the user before long runs. `schedulingTimeoutSeconds`
bounds the queue wait (default 24 h).

## Data in and out: volumes

- Format `hf://TYPE/OWNER/NAME[@REV][/PATH]:/MOUNT[:ro|:rw]`, TYPE in
  `models`, `datasets`, `spaces`, `buckets`. Repos mount read-only; buckets
  are read-write by default. Each volume needs a unique mount path.
- FUSE reads run at roughly 50-100 MB/s per job: read large files
  sequentially and shard big scans across parallel jobs (`waitSeconds=0`).
- A bucket mounted `:rw` is the simplest durable output for large results;
  `hf_buckets_list` finds existing buckets.

## Monitor

```python
hf_job_logs(job=job["id"], tail=200, followSeconds=60)   # lines, finished, followStopped, linesTruncated
hf_job_get(job=job["id"])                                 # status.stage, message, timing
hf_jobs_list(labels={"name": "data-stats"})
hf_job_cancel(job=job["id"])
```

- Stages: `SCHEDULING` -> `RUNNING` -> `COMPLETED` | `ERROR` | `CANCELED`.
- Logs keep only the last 80 KB (4,000 characters per line). Print a compact
  final summary (metrics, output repo URL) and write anything larger to a
  bucket or repo instead of stdout.
- `followStopped=True` means your follow window ended, not the job.

## Recurring work

`hf_job_schedule(schedule="0 9 * * 1", script=..., ...)` accepts the same spec
plus a cron expression or `@hourly` / `@daily` / `@weekly`. Pause, resume or
trigger with `hf_job_update(job=..., kind="scheduled", action="suspend" | "resume" | "run_now")`;
delete with `hf_job_cancel(job=..., kind="scheduled")`. Every run is billed.
