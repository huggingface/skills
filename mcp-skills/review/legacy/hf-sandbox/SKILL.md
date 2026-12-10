---
name: hf-sandbox
description: "Provision and drive stateful, interactive Linux cloud sandboxes (CPU or GPU) on Hugging Face infrastructure with hf_sandbox, hf_sandbox_exec and hf_sandbox_fs: iterative development, running and debugging scripts, exploring mounted Hub datasets and buckets, and multi-step experiments. Use when the user needs a remote shell, a scratch machine, a GPU to try code on, or step-by-step execution with state kept between commands."
---

# Hugging Face Sandboxes (hf_sandbox, hf_sandbox_exec, hf_sandbox_fs)

A sandbox is a dedicated HF Job running a small control server: a Linux
machine you drive command by command. Files and installed packages persist
between calls until it ends. It bills the owner for every minute it is up.
There is no local shell on the MCP host; everything runs inside the sandbox.
The MCP connection is already authenticated: never ask for a token.

## Lifecycle and cost

1. **Create** with the smallest flavor that fits.
2. **Work** with `hf_sandbox_exec` and `hf_sandbox_fs`.
3. **Terminate as soon as the interactive work is done**:
   `{"cmd": "terminate", "args": ["HANDLE"]}`. Do not leave it idling.

- `--timeout` is the idle lifetime (default `1h`): the sandbox stops itself
  after that long without activity. The hard maximum is `24h`.
- `--scheduling-timeout` bounds the queue wait for hardware (default `10m`),
  so an unavailable GPU fails fast instead of starting hours later.
- The sandbox disk is ephemeral. Before terminating, save results to a
  mounted bucket or push them to the Hub.

## Create

```json
{"cmd": "create", "args": ["--name", "eda", "--flavor", "cpu-upgrade", "--timeout", "2h",
  "--volume", "hf://datasets/OWNER/DATA:/mnt/data:ro",
  "--bucket", "OWNER/BUCKET"]}
```

- Returns `handle` (`hfsb2:NAMESPACE:JOB_ID`); pass it as the first arg of
  every later call.
- `--image` defaults to `python:3.12`; use a CUDA image (e.g.
  `pytorch/pytorch:latest`) with a GPU `--flavor` such as `t4-small`,
  `l4x1` or `a10g-small`.
- `--volume hf://TYPE/OWNER/NAME[/PATH]:/MOUNT[:ro|:rw]` mounts repos
  (read-only) or buckets; repeatable.
- `--bucket OWNER/NAME` mounts a bucket read-write at `/data`
  (`--bucket-mode`, `--bucket-mount-path` change that). This is the easiest
  place for outputs that must survive the sandbox.
- `--forward-hf-token` exposes the caller's token as `HF_TOKEN` inside the
  sandbox (for private/gated downloads or `push_to_hub`). Only add it when needed.
- If `create` reports it is not healthy yet, check `{"cmd": "status", "args": ["HANDLE"]}`.

## Run commands

Create a working directory first (`hf_sandbox_fs`
`{"cmd": "mkdir", "args": ["HANDLE", "/work"]}`), then:

```json
{"cmd": "exec", "args": ["HANDLE", "pip install -q polars && python /work/explore.py", "--workdir", "/work", "--timeout", "55"]}
```

- The command is ONE args element, run with `/bin/sh -lc` (pipes, `&&`,
  redirects work). Each call is a fresh shell: `cd` and exported variables do
  not carry over; use `--workdir` and `--env NAME=VALUE`.
- Foreground `--timeout` defaults to 30 s and cannot exceed 55 s.
- Anything longer must be detached, with output redirected to a file:

```json
{"cmd": "exec", "args": ["HANDLE", "python train.py > /work/train.log 2>&1", "--workdir", "/work", "--detach", "--tag", "train"]}
```

  Then check it with `{"cmd": "ps", "args": ["HANDLE"]}`, read progress with
  `hf_sandbox_fs` `cat` on the log, and stop it with
  `{"cmd": "kill", "args": ["HANDLE", "PROCESS_ID"]}`.

## Files

```json
{"cmd": "write", "args": ["HANDLE", "/work/explore.py", "--text", "import polars as pl\nprint(pl.read_parquet('/mnt/data/train.parquet').describe())"]}
{"cmd": "cat", "args": ["HANDLE", "/work/train.log", "--offset", "0", "--max-bytes", "20000"]}
{"cmd": "ls", "args": ["HANDLE", "/mnt/data"]}
```

Operations: `ls`, `cat` (default 20,000 bytes, max 100,000; page with
`--offset`), `stat`, `write` (`--text` or `--base64`), `rm` (`-r` for
directories), `mkdir`. Paths are absolute paths inside the sandbox, not
`hf://` URIs. Writing a script with `write` and running it is more reliable
than quoting long code inside an `exec` command.

## Sandbox or Job?

Use a sandbox to explore, install, debug and iterate interactively. Once a
script works, run the full workload unattended as an `hf_jobs` `uv` job (same
script, `with_deps`, `timeout`, volumes) and terminate the sandbox: a job
needs no babysitting and stops billing when the script ends.
