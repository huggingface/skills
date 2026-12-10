---
name: hf-sandbox
description: "Provision and drive stateful, interactive Linux cloud sandboxes (CPU or GPU) on Hugging Face infrastructure with hf_sandbox_create, hf_sandbox_exec, hf_sandbox_fs_read, hf_sandbox_fs_write and hf_sandbox_terminate: iterative development, running and debugging scripts, exploring mounted Hub datasets and buckets, and multi-step experiments. Use when the user needs a remote shell, a scratch machine, a GPU to try code on, or step-by-step execution with state kept between commands."
---

# Hugging Face Sandboxes (hf_sandbox_*)

A sandbox is a dedicated HF Job running a small control server: a Linux
machine you drive call by call. Files and installed packages persist between
calls until it ends. It bills the owner for every minute it is up. Nothing
runs on the MCP host; everything runs inside the sandbox. The MCP connection is
already authenticated: never ask for a token.

## Lifecycle and cost

1. **Create** with the smallest flavor that fits.
2. **Work** with `hf_sandbox_exec`, `hf_sandbox_fs_write`, `hf_sandbox_fs_read`.
3. **Terminate as soon as the interactive work is done**:
   `hf_sandbox_terminate(sandbox=sb)`. Use `try/finally` in multi-step code so
   an exception does not leave it running.

- `lifetime` is the idle lifetime (default `"1h"`): the sandbox stops itself
  after that long without activity. The hard maximum is 24 h.
- `schedulingTimeoutSeconds` bounds the queue wait for hardware (default 600),
  so an unavailable GPU fails fast instead of starting much later.
- The sandbox disk is ephemeral. Before terminating, save results to a
  mounted bucket or push them to the Hub.

## Create

```python
created = hf_sandbox_create(
    flavor="cpu-upgrade",                       # hf_hardware_flavors(scope="jobs") items[].id
    image="python:3.12",                        # default; e.g. pytorch/pytorch:latest for GPU work
    lifetime="2h",
    volumes=["hf://datasets/OWNER/DATA:/mnt/data:ro"],
    bucket="hf://buckets/OWNER/BUCKET",         # mounted read-write at /data
    name="eda",
)
sb = created["id"]                               # "hfsb2:NAMESPACE:JOB_ID"; pass as sandbox= everywhere
if not created["ready"]:
    status = hf_sandbox_status(sandbox=sb)       # stage, healthy, processes
```

- `volumes`: `hf://TYPE/OWNER/NAME[@REV][/PATH]:/MOUNT[:ro|:rw]`; repos are
  read-only, buckets read-write. The `bucket` mount at `/data` is the easiest
  place for outputs that must survive the sandbox.
- `forwardHfToken=True` exposes the caller's token as `HF_TOKEN` inside the
  sandbox (for private/gated downloads or `push_to_hub`). Only set it when needed.
- GPU: pass a GPU flavor (e.g. `t4-small`, `l4x1`, `a10g-small`) and a CUDA
  image; confirm GPU cost with the user first.

## Run commands

```python
hf_sandbox_fs_write(sandbox=sb, path="/work", op="mkdir")
hf_sandbox_fs_write(sandbox=sb, path="/work/explore.py", text=EXPLORE_PY)
out = hf_sandbox_exec(sandbox=sb, command="pip install -q polars && python explore.py",
                      workdir="/work", timeout=55)
print(out["exitCode"], out["stdout"], out["stderr"])
```

- `command` runs with `/bin/sh -lc` (pipes, `&&`, redirects work). Each call
  is a fresh shell: `cd` and exported variables do not carry over; use
  `workdir` and `env`.
- Foreground `timeout` defaults to 30 s and cannot exceed 55 s. `stdout` /
  `stderr` keep the last 40,000 characters.
- Anything longer must be detached, with output redirected to a file:

```python
p = hf_sandbox_exec(sandbox=sb, command="python train.py > /work/train.log 2>&1",
                    workdir="/work", detach=True, tag="train")
hf_sandbox_status(sandbox=sb)["processes"]["items"]       # running, exitCode
hf_sandbox_fs_read(sandbox=sb, path="/work/train.log", offset=0)  # page with nextOffset
hf_sandbox_kill(sandbox=sb, process="train")               # process id or tag
```

## Files

- `hf_sandbox_fs_write(sandbox, path, op="write"|"remove"|"mkdir", text=... | base64=..., recursive=...)`
- `hf_sandbox_fs_read(sandbox, path, op="read"|"list"|"stat", offset, maxBytes, encoding="text"|"base64")`;
  reads return at most 80,000 bytes per call, continue from `nextOffset`.
- Paths are absolute paths inside the sandbox, not `hf://` URIs. Writing a
  script with `hf_sandbox_fs_write` and running it is more reliable than
  quoting long code inside `command`.

## Sandbox or Job?

Use a sandbox to explore, install, debug and iterate interactively. Once a
script works, run the full workload unattended with `hf_job_run` (same script,
`dependencies`, `timeout`, `volumes`, `forwardHfToken`) and terminate the
sandbox: a job needs no babysitting and stops billing when the script ends.
