---
name: huggingface-trackio
description: Track, visualize, query, and share ML training experiments and agent traces with Trackio. Use when logging metrics from training code (PyTorch, TRL/Transformers trainers, or Hugging Face Jobs), setting up a real-time training dashboard on a Hugging Face Space, firing alerts on training problems (optionally to Slack/Discord webhooks), retrieving runs, metrics, alerts, or traces as JSON with the trackio CLI or Trackio's MCP server, analyzing agent latency, cost, and tool failures, running SQL over logged data, or keeping and publishing an experiment logbook.
---

# Trackio - Experiment Tracking for ML Training

Trackio is an experiment tracking library for logging and visualizing ML training metrics. It can be used locally or optionally syncs to Hugging Face Spaces for real-time monitoring dashboards.

## Tasks

| Task | Interface | Reference |
|------|-----------|-----------|
| **Logging metrics** (and traces, media, artifacts) during training | Python API | [logging_metrics.md](logging_metrics.md) |
| **Firing alerts** for training diagnostics | Python API | [alerts.md](alerts.md) |
| **Retrieving metrics & alerts** after/during training | CLI or MCP | [retrieving_metrics.md](retrieving_metrics.md) |
| **Analyzing agent traces** (latency, cost, tool failures) | CLI | [traces.md](traces.md) |
| **Inspecting storage schema and running direct SQL** | CLI | [storage_schema.md](storage_schema.md) |
| **Sharing an experiment campaign as a logbook** | CLI | [logbook.md](logbook.md) |

## When to Use Each

### Python API → Logging

Use `import trackio` in your training scripts to log metrics:

- Initialize tracking with `trackio.init()`
- Log metrics with `trackio.log()` or use TRL's `report_to="trackio"`
- Finalize with `trackio.finish()`

**Key concept**: For remote/cloud training, pass `space_id` — metrics sync to a Space dashboard so they persist after the instance terminates. Auto-created Spaces are **public by default** — pass `private=True` if the metrics should not be public. On preemptible jobs (Slurm, Kubernetes, `docker stop`), set `TRACKIO_HANDLE_SIGTERM=1` so a `SIGTERM` still finishes the run and saves buffered logs.

Each run also records its launch command and code provenance in its config (`_Command`, `_Code`, `_Environment`, `_Job`).

→ See [logging_metrics.md](logging_metrics.md) for setup, TRL integration, and configuration options.

**When a logbook exists**: run ML scripts through `trackio logbook run -- ...` instead of invoking `python ...` directly. Keep `trackio.init()` / `trackio.log()` / `trackio.finish()` inside the script, but launch it like:

```bash
trackio logbook page "Baseline"
trackio logbook run -- python train.py --lr 1e-4
trackio logbook cell dashboard my-project   # once per page: live metrics for the project
```

`logbook run` tees output live and records the exact command, detected script/config files, exit code, duration, captured output, and any model/data files it wrote. `trackio.init()` never edits the logbook, so add the dashboard cell yourself if readers should see training metrics live.

### Python API → Alerts

Insert `trackio.alert()` calls in training code to flag important events — like inserting print statements for debugging, but structured and queryable:

- `trackio.alert(title="...", level=trackio.AlertLevel.WARN)` — fire an alert
- Three severity levels: `INFO`, `WARN`, `ERROR`
- Alerts are printed to terminal, stored in the database, shown in the dashboard, and optionally sent to webhooks (Slack/Discord)

**Key concept for LLM agents**: Alerts are the primary mechanism for autonomous experiment iteration. An agent should insert alerts into training code for diagnostic conditions (loss spikes, NaN gradients, low accuracy, training stalls). Since alerts are printed to the terminal, an agent that is watching the training script's output will see them automatically. For background or detached runs, the agent can poll via CLI instead.

→ See [alerts.md](alerts.md) for the full alerts API, webhook setup, and autonomous agent workflows.

### CLI → Retrieving

Use the `trackio` command to query logged metrics and alerts:

- `trackio list projects/runs/metrics` — discover what's available
- `trackio get project/run/metric/snapshot` — retrieve summaries and values
- `trackio list alerts --project <name> --json --since <timestamp>` — poll alerts
- `trackio query project --project <name> --sql "SELECT ..."` — run catch-all read-only SQL
- `trackio list traces` / `get trace` / `get trace-summary` — inspect agent traces and spans
- `trackio verify --project <name>` — check each run's recorded code against local files and the HF Job that ran it
- `trackio list spaces` — find your Trackio dashboards on the Hub
- `trackio show` — launch the dashboard; `trackio sync` / `freeze` / `bump` — create, snapshot, or upgrade a Space

**Key concept**: Add `--json` for programmatic output suitable for automation and LLM agents.

**Remote Spaces**: Add `--space <space_id_or_url>` to any `list`/`get`/`query` command to query a remote HF Space instead of local data. Use `--hf-token` for private Spaces.

**What's on screen**: if a Trackio dashboard is embedded in an iframe, you can get what the user is looking at (project, selected runs, run and config filters, `x_axis`, zoomed `x_range`, `metrics_on_screen`, `view_url`) via `window.trackio.getViewState()` in the page, or to a framing/opener page that posts `{protocol: "trackio-view", type: "getState", id}` and reads the `{type: "state", id, state}` reply; use it to scope `get`/`query` calls to that view.

→ See [retrieving_metrics.md](retrieving_metrics.md) for all commands, workflows, and JSON output formats.

### MCP → Querying a running dashboard

A Trackio dashboard can also serve MCP. Its tools read projects, runs, metrics, system metrics, snapshots, logs, and alerts (`get_all_projects`, `get_runs_for_project`, `get_metric_values`, `get_snapshot`, `get_alerts`, ...) and can `delete_run`, `rename_run`, and `trigger_sync`.

- **Local**: `pip install "trackio[mcp]"`, then `trackio show --mcp-server` (or `trackio.show(mcp_server=True)`) → `http://127.0.0.1:7860/mcp/`
- **Space**: Spaces created by Trackio have it on → `https://<space-subdomain>.hf.space/mcp/`
- **Mutations** need `write_token` locally (from the write-access URL `trackio show` prints) or an `hf_token` with write access on a Space. Read tools need no token.

**MCP or CLI?** Use the MCP tools when you are connected to the server (for example, you loaded this skill from it) and have no shell with `trackio` installed. Use the CLI for what the MCP tools don't cover: traces, SQL, reports, artifacts, logbooks, `verify`, and Space management. Both read the same data.

→ See [retrieving_metrics.md](retrieving_metrics.md#mcp-server) for the tool list and arguments.

### CLI → Analyzing agent traces

Traces are agent/LLM sessions: messages plus execution spans (model generations,
tool calls) carrying latency, status, token usage, and cost. Use these to answer
questions about **agent behaviour** rather than training progress:
*"look at the traces and tell me what we can improve"*, *"why is the agent slow
or expensive"*, *"what's failing"*.

- `trackio get trace-summary --project <name>` — per-operation rollup (calls, errors, latency, tokens, cost)
- `trackio list traces --project <name> [--search <text>]` — the trace index
- `trackio get trace --project <name> --trace-id <id>` — one session's full span tree
- `trackio query project --sql "... json_each(traces.spans) ..."` — arbitrary span analysis

Often you might need to run multiple commands to answer a question that a user has about the traces.

## Minimal Logging Setup

```python
import trackio

# Spaces are PUBLIC by default (good for shareable dashboards);
# pass private=True if the metrics should not be public
trackio.init(project="my-project", space_id="username/trackio", private=True)
trackio.log({"loss": 0.1, "accuracy": 0.9})
trackio.log({"loss": 0.09, "accuracy": 0.91})
trackio.finish()
```

### Minimal Retrieval

```bash
trackio list projects --json
trackio get metric --project my-project --run my-run --metric loss --json
trackio query project --project my-project --sql "SELECT name FROM sqlite_master WHERE type = 'table'" --json

# Query a remote Space
trackio list projects --space username/my-space --json
```

## Autonomous ML Experiment Workflow

When running experiments autonomously as an LLM agent, the recommended workflow is:

1. **Set up training with alerts** — insert `trackio.alert()` calls for diagnostic conditions
2. **Launch training** — if a logbook exists, use `trackio logbook run -- ...`; otherwise run the script normally
3. **Poll for alerts** — use `trackio list alerts --project <name> --json --since <timestamp>` to check for new alerts
4. **Read metrics** — use `trackio get metric ...` or `trackio get snapshot ... --around <step>` to inspect values
5. **Iterate** — based on alerts and metrics, stop the run, adjust hyperparameters, and launch a new run

```python
import trackio

trackio.init(project="my-project", config={"lr": 1e-4})

for step in range(num_steps):
    loss = train_step()
    trackio.log({"loss": loss, "step": step})

    if step > 100 and loss > 5.0:
        trackio.alert(
            title="Loss divergence",
            text=f"Loss {loss:.4f} still high after {step} steps",
            level=trackio.AlertLevel.ERROR,
        )

trackio.finish()
```

Then poll from a separate terminal/process:

```bash
trackio list alerts --project my-project --json --since "2025-01-01T00:00:00"
```
