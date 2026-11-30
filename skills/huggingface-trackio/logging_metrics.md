# Logging Metrics with Trackio

**Trackio** is a lightweight, free experiment tracking library from Hugging Face. It provides a wandb-compatible API for logging metrics with local-first design.

- **GitHub**: [gradio-app/trackio](https://github.com/gradio-app/trackio)
- **Docs**: [huggingface.co/docs/trackio](https://huggingface.co/docs/trackio/index)

## Installation

```bash
pip install trackio
# or
uv pip install trackio
# add the MCP server for `trackio show --mcp-server`
pip install "trackio[mcp]"
```

You are reading this skill, so you don't need to install it. It also reaches agents through Hugging Face's skills (`huggingface-trackio`, also served at huggingface.co/mcp) and through Trackio's MCP server, so installing it again adds a duplicate copy. To set it up for another coding agent, or to get the `/logbook` command, run `trackio skills add --claude` (or `--codex`, `--cursor`, `--opencode`, `--pi`; add `--global` for a user-level install, `--force` to update). `--claude` also adds a `TodoWrite` hook to `.claude/settings.json` that adds each todo as a logbook page (with its status) when a logbook exists; pass `--no-hook` to skip it.

## Core API

### Basic Usage

```python
import trackio

# Initialize a run
trackio.init(
    project="my-project",
    config={"learning_rate": 0.001, "epochs": 10}
)

# Log metrics during training
for epoch in range(10):
    loss = train_epoch()
    trackio.log({"loss": loss, "epoch": epoch})

# Finalize the run
trackio.finish()
```

### Running Scripts With A Logbook

If the working directory has a Trackio logbook, run ML scripts through `trackio logbook run -- ...` instead of invoking `python ...` directly:

```bash
trackio logbook page "Baseline"
trackio logbook run -- python train.py --lr 1e-4
```

The script should still call `trackio.init()`, `trackio.log()`, and `trackio.finish()` normally. The wrapper captures provenance around the run: exact command, detected script/config files, live output, stored truncated output, exit code, and duration. `trackio.init()` does not touch the logbook; add `trackio logbook cell dashboard <project>` to embed live metrics.

### Key Functions

| Function | Purpose |
|----------|---------|
| `trackio.init(...)` | Start a new tracking run |
| `trackio.log(dict, step=None)` | Log metrics (called repeatedly during training) |
| `trackio.alert(title, text, level)` | Flag an event (see [alerts.md](alerts.md)) |
| `trackio.log_artifact(path_or_artifact, ...)` | Version a model, dataset, or other files |
| `trackio.finish()` | Finalize run and ensure all metrics are saved |
| `trackio.show()` | Launch the local dashboard |
| `trackio.sync(...)` | Sync local project to HF Space |

## trackio.init() Parameters

```python
trackio.init(
    project="my-project",           # Project name (groups runs together)
    name="run-name",                # Optional: name for this specific run
    config={...},                   # Hyperparameters and config to log (keys must not start with "_")
    space_id="username/trackio",    # Optional: sync to HF Space for remote dashboard
    private=True,                   # Optional: make an auto-created Space private.
                                    #   Default: PUBLIC (unless your org defaults to private)
    bucket_id="username/my-bucket", # Optional: pin the HF Bucket used for metric storage.
                                    #   Default: auto-derived from space_id
    group="experiment-group",       # Optional: group related runs
    resume="allow",                 # Optional: "never" (default), "allow", or "must" resume run `name`
    capture_console=True,           # Optional: store stdout/stderr with the run (default: off)
    server_url="http://host:7860?write_token=...",  # Optional: self-hosted server instead of a Space
)
```

GPU and CPU metrics are logged automatically when `nvidia-ml-py` / Apple Silicon or `psutil` is detected (`auto_log_gpu`, `auto_log_cpu`). Alert webhooks are set with `webhook_url` / `webhook_min_level` (see [alerts.md](alerts.md)).

## Local vs Remote Dashboard

### Local (Default)

By default, trackio stores metrics in a local SQLite database and runs the dashboard locally:

```python
trackio.init(project="my-project")
# ... training ...
trackio.finish()

# Launch local dashboard
trackio.show()
```

Or from terminal:
```bash
trackio show --project my-project
```

### Remote (HF Space)

Pass `space_id` to sync metrics to a Hugging Face Space for persistent, shareable dashboards:

```python
trackio.init(
    project="my-project",
    space_id="username/trackio",  # Auto-creates Space if it doesn't exist
    private=True,                 # Spaces are PUBLIC by default; omit for a shareable dashboard
)
```

⚠️ **For remote training** (cloud GPUs, HF Jobs, etc.): Always use `space_id` since local storage is lost when the instance terminates. If the metrics should not be public, also pass `private=True` — an auto-created Space is public by default (unless your org's default is private); the flag is ignored if the Space already exists.

### On Hugging Face Jobs (and other ephemeral machines)

- **Pass your token as a Job secret**: `hf jobs uv run --secrets HF_TOKEN train.py` (or `secrets={"HF_TOKEN": "$HF_TOKEN"}` with the Python or MCP Jobs API). Without a token, a short `space_id` raises `LocalTokenNotFoundError`. A full `username/space` only warns `could not prepare Space ... local fallback mode`, and the metrics are lost when the container exits.
- **A Space that is still building is fine**: logs that can't reach the Space go to its Bucket inbox (`<space_id>-bucket` by default) and are imported once it is running.
- **Flush before exit**: call `trackio.finish()` at the end of the script, and set `TRACKIO_HANDLE_SIGTERM=1` if the Job may be cancelled or time out, so the last batch is saved.
- **Provenance**: each run records the Job ID in `_Job`, and `trackio verify` compares the code the Job ran against your local files.

`space_id` can also come from the `TRACKIO_SPACE_ID` environment variable. Spaces deployed by Trackio also serve an MCP server at `https://<space-subdomain>.hf.space/mcp/` (see [retrieving_metrics.md](retrieving_metrics.md#mcp-server)).

### Self-hosted Server

Run `trackio show --host 0.0.0.0` on a reachable machine, then pass `server_url` (the write-access URL it prints, with `?write_token=...`) to `trackio.init()`, or set `TRACKIO_SERVER_URL` plus `TRACKIO_WRITE_TOKEN`. `space_id` wins if both are set.

### Sync Local to Remote

Sync existing local projects to a Space:

```python
trackio.sync(project="my-project", space_id="username/my-experiments")
```

`sdk="static"` deploys a read-only static Space instead (it must be public, and you cannot log to it afterwards). `trackio freeze` snapshots a live Space into a static one, and `trackio bump <space_id>` upgrades a Space to your local Trackio version (see [retrieving_metrics.md](retrieving_metrics.md#space-commands)).

## Long-Running and Preemptible Jobs

- **SIGTERM**: set `TRACKIO_HANDLE_SIGTERM=1` so a Slurm time limit, `docker stop`, or Kubernetes eviction still finishes the run and saves buffered metrics and console output (exit code stays 143). Off by default; it is skipped if another `SIGTERM` handler is already installed.
- **Restarts**: pass a fixed `name` with `resume="allow"` to continue the same run after a crash; steps continue from the last logged step.
- **Console output**: `capture_console=True` (or `TRACKIO_CAPTURE_CONSOLE=1`) stores stdout/stderr, including `print`, `logging`, and tracebacks, on the run's dashboard page. On a public Space it is visible to anyone, so don't print secrets.
- **Provenance**: every run records its launch command (`_Command`, secret-looking arguments redacted) and code hashes, environment, and HF Job (`_Code`, `_Environment`, `_Job`) in its config. `trackio verify --project <name>` checks them; set `TRACKIO_RECORD_PROVENANCE=0` to skip recording.
- **Unreachable Space**: logging continues and the data is buffered; `trackio status` lists projects with unsynced data and `trackio sync --all` pushes them.
- **Network filesystems** (NFS, Lustre, GPFS, ...): when `TRACKIO_DIR` is on one, Trackio writes JSONL fragments to `TRACKIO_DIR/inbox/` instead of SQLite (`TRACKIO_STORAGE_MODE=auto`, the default; force with `jsonl` or `sqlite`). A running `trackio show` imports them every 15 seconds; until then the CLI does not see them.

## wandb Compatibility

Trackio is API-compatible with wandb. Drop-in replacement:

```python
import trackio as wandb

wandb.init(project="my-project")
wandb.log({"loss": 0.5})
wandb.finish()
```

W&B classes Trackio does not implement (`Plotly`, `Graph`, `Molecule`, `Classes`, `EvalTable`, `JoinedTable`, `ArtifactTTL`, `Config`, `Settings`) exist but raise `NotImplementedError` when constructed. For Plotly or Matplotlib figures, log `trackio.Html(fig)` instead.

## TRL Integration

When using TRL trainers, set `report_to="trackio"` for automatic metric logging. Set the project and Space on the config; the trainer manages the Trackio run, so you don't call `trackio.init()` yourself:

```python
from trl import SFTConfig, SFTTrainer

config = SFTConfig(
    output_dir="./output",
    report_to="trackio",                  # Automatic metric logging
    run_name="qwen-sft-baseline",
    project="sft-training",
    trackio_space_id="username/trackio",  # Optional: sync to a Space
    # ... other config
)

trainer = SFTTrainer(model=model, args=config, ...)
trainer.train()
```

The same `report_to`, `project`, and `trackio_space_id` arguments work on `transformers.TrainingArguments`. Space privacy is fixed when the Space is created, so if the metrics should be private, create the Space first with `trackio.init(project="sft-training", space_id="username/trackio", private=True)` followed by `trackio.finish()`.

## What Gets Logged

With TRL/Transformers integration, trackio automatically captures:
- Training loss
- Learning rate
- Eval metrics
- Training throughput

For manual logging, log any numeric metrics:

```python
trackio.log({
    "train_loss": 0.5,
    "train_accuracy": 0.85,
    "val_loss": 0.4,
    "val_accuracy": 0.88,
    "epoch": 1
})
```

## Logging Traces, Media, and Tables

Values in `trackio.log()` can also be rich objects:

| Object | Use |
|--------|-----|
| `trackio.Image(array_or_path, caption=...)`, `trackio.Video(...)`, `trackio.Audio(...)`, `trackio.Object3D(...)` | Media, shown on the dashboard's Media page |
| `trackio.Html(html_or_figure)` | Raw HTML, an `.html` file, or a Plotly/Matplotlib figure |
| `trackio.Table(dataframe=df)` or `Table(columns=[...], data=[[...]])` | Tables (cells can hold images) |
| `trackio.Histogram(values)` | Distributions over steps |
| `trackio.Markdown(text)` | Markdown reports (`trackio list reports` / `get report`) |
| `trackio.Trace(messages, metadata=None, spans=None)` | Agent/LLM sessions (analyze with [traces.md](traces.md)) |

```python
trackio.log({
    "trace": trackio.Trace(
        messages=[{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}],
        metadata={"session_id": "s-123"},
        spans=[  # optional: enables latency, token, cost, and tool-failure analysis
            {"id": "g1", "name": "provider-request", "kind": "generation", "model": "my-model",
             "start_time": "2026-08-19T12:00:00Z", "end_time": "2026-08-19T12:00:01.2Z",
             "usage": {"input_tokens": 8439, "output_tokens": 188}, "cost_usd": 0.0042,
             "status": "success"},
            {"id": "t1", "name": "run-bash-command", "kind": "tool",
             "input": {"command": "ls"}, "status": "error", "error": "exit 2"},
        ],
    )
})
```

Span keys: `id`, `name`, `kind` (`span`/`generation`/`tool`), and optionally `parent_id`, `start_time`, `end_time`, `duration_ms`, `status`, `error`, `input`, `output`, `model`, `usage`, `cost_usd`, `metadata`.

## Artifacts

Version models, datasets, and other outputs, with lineage to the runs that produced and used them:

```python
trackio.log_artifact("checkpoints/", name="my-model", type="model", aliases=["best"])
model = trackio.use_artifact("my-model:best", type="model")  # records this run as a consumer
path = model.download()
```

Inspect with `trackio list artifacts --project <name>` and `trackio get artifact --project <name> --name my-model [--version v2|best]`. Registries (`trackio registry ...`) link versions from many projects into typed collections.

## Grouping Runs

Use `group` to organize related experiments in the dashboard sidebar:

```python
# Group by experiment type
trackio.init(project="my-project", name="baseline-v1", group="baseline")
trackio.init(project="my-project", name="augmented-v1", group="augmented")

# Group by hyperparameter
trackio.init(project="hyperparam-sweep", name="lr-0.001", group="lr_0.001")
trackio.init(project="hyperparam-sweep", name="lr-0.01", group="lr_0.01")
```

## Configuration Best Practices

Keep config minimal — only log what's useful for comparing runs. The dashboard can filter runs by config values, and `trackio query` can compare them:

```python
trackio.init(
    project="qwen-sft-capybara",
    name="baseline-lr2e5",
    config={
        "model": "Qwen/Qwen2.5-0.5B",
        "dataset": "trl-lib/Capybara",
        "learning_rate": 2e-5,
        "num_epochs": 3,
        "batch_size": 8,
    }
)
```

## Embedding Dashboards

Embed Space dashboards in websites with query parameters:

```html
<iframe 
  src="https://username-trackio.hf.space/?project=my-project&metrics=train_loss,val_loss&sidebar=hidden" 
  style="width:1600px; height:500px; border:0;">
</iframe>
```

Query parameters:
- `project`: Filter to specific project
- `metrics`: Comma-separated metric names to show
- `sidebar`: `auto` (default), `visible`, `collapsed`, or `hidden`
- `smoothing`: 0-100 (smoothing slider value)
- `xmin`, `xmax`: X-axis limits
- `plots_per_row`: `auto` or 1-6
