# Retrieving Metrics with Trackio CLI

The `trackio` CLI provides direct terminal access to query Trackio experiment tracking data. Commands work against local data by default, or against a remote HF Space when `--space` is provided. If you are connected to a running dashboard's MCP server instead, see [MCP Server](#mcp-server).

If recent local runs seem missing and `TRACKIO_DIR` is on a network filesystem, Trackio is writing them to `TRACKIO_DIR/inbox/` as JSONL; start `trackio show`, which imports the inbox every 15 seconds.

## Quick Command Reference

| Task | Command |
|------|---------|
| List projects | `trackio list projects` |
| List runs | `trackio list runs --project <name>` |
| List metrics | `trackio list metrics --project <name> --run <name>` |
| List system metrics | `trackio list system-metrics --project <name> --run <name>` |
| List alerts | `trackio list alerts --project <name> [--run <name>] [--level <level>] [--since <timestamp>]` |
| List traces | `trackio list traces --project <name> [--run <name>] [--search <text>] [--step <N>]` |
| List Markdown reports | `trackio list reports --project <name> [--run <name>]` |
| List artifacts | `trackio list artifacts --project <name>` |
| List your Trackio Spaces | `trackio list spaces [--author <user_or_org>] [--limit <N>]` |
| Get project summary | `trackio get project --project <name>` |
| Get run summary | `trackio get run --project <name> --run <name>` |
| Get metric values | `trackio get metric --project <name> --run <name> --metric <name>` |
| Get metric at step | `trackio get metric ... --metric <name> --step <N>` |
| Get metric around step | `trackio get metric ... --metric <name> --around <N> --window <W>` |
| Get all metrics snapshot | `trackio get snapshot --project <name> --run <name> --step <N>` |
| Get system metrics | `trackio get system-metric --project <name> --run <name>` |
| Get one report's entries | `trackio get report --project <name> --run <name> --report <key>` |
| Get an artifact version | `trackio get artifact --project <name> --name <artifact> [--version vN\|alias]` |
| Get one trace + span tree | `trackio get trace --project <name> --trace-id <id>` |
| Roll up trace operations | `trackio get trace-summary --project <name> [--run <name>]` |
| Run direct SQL | `trackio query project --project <name> --sql "SELECT ..."` |
| Verify runs' recorded code | `trackio verify --project <name> [--run <name>] [--file train.py]` |
| Query remote Space | `trackio list projects --space <space_id_or_url>` |
| Show dashboard | `trackio show [--project <name>] [--mcp-server]` |
| Local projects' sync status | `trackio status` |
| Sync to Space | `trackio sync --project <name> --space-id <space_id>` |
| Upgrade a Space's Trackio | `trackio bump <space_id>` |

## Core Commands

### List Commands

```bash
trackio list projects                                    # List all projects
trackio list projects --json                            # JSON output

trackio list runs --project <name>                      # List runs in project
trackio list runs --project <name> --json               # JSON output

trackio list metrics --project <name> --run <name>      # List metrics for run
trackio list metrics --project <name> --run <name> --json

trackio list system-metrics --project <name> --run <name>  # List system metrics
trackio list system-metrics --project <name> --run <name> --json

trackio list alerts --project <name>                       # List alerts
trackio list alerts --project <name> --run <name> --json   # Filter by run
trackio list alerts --project <name> --level error --json  # Filter by level
trackio list alerts --project <name> --json --since <ts>   # Poll since timestamp

trackio list reports --project <name> --run <name> --json  # trackio.Markdown reports
trackio list artifacts --project <name> --json             # Logged artifacts
trackio list spaces --json                                 # Trackio Spaces you or your orgs own (no --space)
```

Alerts come back newest first. Timestamps are UTC ISO strings and `--since` keeps alerts strictly after the value, so pass the newest `timestamp` you have already seen.

### Get Commands

```bash
trackio get project --project <name>                    # Project summary
trackio get project --project <name> --json             # JSON output

trackio get run --project <name> --run <name>           # Run summary (includes config)
trackio get run --project <name> --run <name> --json

trackio get metric --project <name> --run <name> --metric <name>  # Metric values
trackio get metric --project <name> --run <name> --metric <name> --json
trackio get metric ... --metric <name> --step 200                 # At exact step
trackio get metric ... --metric <name> --around 200 --window 10   # ±10 steps
trackio get metric ... --metric <name> --at-time <ts> --window 60 # ±60 seconds

trackio get snapshot --project <name> --run <name> --step 200 --json       # All metrics at step
trackio get snapshot --project <name> --run <name> --around 200 --window 5 --json  # Window
trackio get snapshot --project <name> --run <name> --at-time <ts> --window 60 --json

trackio get system-metric --project <name> --run <name>           # All system metrics
trackio get system-metric --project <name> --run <name> --metric <name>  # Specific metric
trackio get system-metric --project <name> --run <name> --json

trackio get report --project <name> --run <name> --report <key> --json  # Markdown report entries
trackio get artifact --project <name> --name my-model --version best --json  # Manifest, aliases, metadata
```

Alerts carry `step`, so look around one with `--around <step>`. Use `--at-time` for wall-clock questions; if it comes back empty for a window you know has rows, the installed trackio predates the `--at-time` fix, so fall back to `--around`.

`--run` takes a run name. Runs are identified internally by `run_id`; if two runs share a name (re-using a name without `resume`), the CLI picks the most recently created one. Use `trackio query` with `run_id` to tell them apart.

### Trace Commands

Traces are agent/LLM sessions carrying execution spans (model generations, tool
calls) with latency, status, token usage, and cost.

```bash
trackio list traces --project <name>                          # Newest traces across all runs
trackio list traces --project <name> --run <name>             # One run
trackio list traces --project <name> --search "rate limit"    # Match messages, metadata, span names/models/errors
trackio list traces --project <name> --step 12                # Traces logged at one step
trackio list traces --project <name> --sort step_desc --limit 100 --offset 50
trackio list traces --project <name> --json                   # Adds a per-trace `summary` rollup

trackio get trace --project <name> --trace-id <id>            # Full span tree, per-span cost/tokens/errors
trackio get trace-summary --project <name> [--run <name>]     # Per-operation rollup
```

`list traces` prints the short trace id (the `log_id` segment); `get trace`
accepts either that or the full stored id. `--sort` accepts
`request_time_desc` (default), `request_time_asc`, `step_asc`, `step_desc`.

**To analyze traces** — "what can we improve", "why is the agent slow or
expensive", "what's failing" — follow the funnel in
[traces.md](traces.md): orient, roll up, quantify each anomaly with SQL, then
verify against one full trace. That reference also has the `json_each` recipes
for tool failures, cost attribution, bimodal latency, and context growth.

### Query Command

```bash
trackio query project --project <name> --sql "SELECT name FROM sqlite_master WHERE type = 'table'"
trackio query project --project <name> --sql "PRAGMA table_info(metrics)" --json
trackio query project --project <name> --sql "SELECT run_name, MAX(step) AS last_step FROM metrics GROUP BY run_name"
```

Read-only `SELECT`, `WITH`, and safe `PRAGMA` only. A query that returns more than 10,000 rows fails, so add a `LIMIT` or aggregate. See [storage_schema.md](storage_schema.md) for tables and columns.

### Remote Space Queries

All `list`, `get`, and `query` commands support querying a remote HF Space with `--space`:

```bash
trackio list projects --space user/my-space              # Space ID
trackio list projects --space https://user-my-space.hf.space  # Space URL
trackio get metric --project <name> --run <name> --metric loss --space user/my-space
trackio query project --project <name> --sql "SELECT COUNT(*) AS num_alerts FROM alerts" --space user/my-space
trackio list projects --space user/private-space --hf-token hf_xxx  # Private Space
```

`list spaces`, `show`, `status`, `sync`, `freeze`, `skills`, `registry`, `export`, and `verify` reject `--space`. Use `trackio list spaces` to find Space IDs to pass to the others.

### Dashboard Commands

```bash
trackio show                                              # Launch dashboard
trackio show --project <name>                           # Load specific project
trackio show --mcp-server                                # Also serve MCP at /mcp/ (needs trackio[mcp])
trackio show --host 0.0.0.0                              # Listen beyond localhost (self-hosted server)
trackio show --color-palette "#FF0000,#00FF00"         # Custom colors
trackio show registry                                    # Artifact registry dashboard
```

`trackio show` prints the dashboard URL and a write-access URL containing `?write_token=...`. Anyone with that token can log to the server, rename or delete runs, and call MCP mutation tools.

### Space Commands

```bash
trackio status                                           # Which local projects have unsynced data
trackio sync --project <name> --space-id <space_id>     # Sync to HF Space (creates it if needed)
trackio sync --project <name> --space-id <space_id> --private  # Private space (only when creating)
trackio sync --project <name> --space-id <space_id> --force   # Overwrite without prompting
trackio sync --all                                       # Push every project with unsynced data
trackio sync --project <name> --space-id <space_id> --sdk static  # Read-only static Space (must be public)
trackio freeze --space-id <space_id> --project <name>    # One-time static snapshot of a Gradio Space
trackio bump <space_id>                                  # Upgrade a Space to the local Trackio version
trackio bump <space_id> --new-space <new_id>             # Copy into a new upgraded Space, leave the old one
```

`bump` pauses the Space (clients keep logging to its bucket inbox), backs up its databases in the bucket, upgrades and restarts it, and restores the backup if the upgrade fails. It needs a Gradio Space on Trackio 0.21.0 or newer with a bucket at `/data`.

### Provenance and Export

`trackio.init()` records the entry script's SHA-256 and the hashes of local modules it imports (`_Code`), the Python and package versions (`_Environment`), and the HF Job when running on one (`_Job`). Check them later:

```bash
trackio verify --project <name>                          # Every run; compares against the HF Job's executed files
trackio verify --project <name> --run <name> --file train.py --file model.py --json
trackio verify --project <name> --no-jobs                # Skip fetching from HF Jobs
```

`verify` exits non-zero if any run fails (no provenance recorded, a local file's hash differs, or the Job ran different code).

`trackio export --project <name> --format lean --output out/ [--metrics "eval/*"] [--exact]` writes the project's numeric series and config as a Lean 4 module (plus the `Trackio.lean` prelude) for proving claims about results.

## Output Formats

All `list`, `get`, and `query` commands support two output formats:

- **Human-readable** (default): Formatted text for terminal viewing
- **JSON** (with `--json` flag): Structured JSON for programmatic use

## Common Patterns

### Discover Projects and Runs

```bash
# List all available projects
trackio list projects

# List runs in a project
trackio list runs --project my-project

# Get project overview
trackio get project --project my-project --json
```

### Inspect Run Details

```bash
# Get run summary with all metrics
trackio get run --project my-project --run my-run --json

# List available metrics
trackio list metrics --project my-project --run my-run

# Get specific metric values
trackio get metric --project my-project --run my-run --metric loss --json
```

### Query System Metrics

```bash
# List system metrics (GPU, etc.)
trackio list system-metrics --project my-project --run my-run

# Get all system metric data
trackio get system-metric --project my-project --run my-run --json

# Get specific system metric
trackio get system-metric --project my-project --run my-run --metric gpu_utilization --json
```

### Automation Scripts

```bash
# Extract latest metric value
LATEST_LOSS=$(trackio get metric --project my-project --run my-run --metric loss --json | jq -r '.values[-1].value')

# Export run summary to file
trackio get run --project my-project --run my-run --json > run_summary.json

# Filter runs with jq
trackio list runs --project my-project --json | jq '.runs[] | select(startswith("train"))'

# Run a direct SQL aggregate
trackio query project --project my-project --sql "SELECT run_name, MAX(step) AS last_step FROM metrics GROUP BY run_name" --json
```

### LLM Agent Workflow

```bash
# 1. Discover available projects
trackio list projects --json

# 2. Explore project structure
trackio get project --project my-project --json

# 3. Inspect specific run
trackio get run --project my-project --run my-run --json

# 4. Query metric values
trackio get metric --project my-project --run my-run --metric accuracy --json

# 5. Poll for alerts (use --since for efficient incremental polling)
trackio list alerts --project my-project --json --since "2025-06-01T00:00:00"

# 6. When an alert fires at step N, get all metrics around that point
trackio get snapshot --project my-project --run my-run --around 200 --window 5 --json

# 7. Review production agent behaviour (see traces.md for the full funnel)
trackio get trace-summary --project <name> --json
trackio list traces --project <name> --search "error" --json
trackio get trace --project <name> --trace-id <id> --json

# 8. Fall back to direct SQL for one-off inspection
trackio query project --project my-project --sql "SELECT timestamp, run_name, level, title FROM alerts ORDER BY timestamp DESC LIMIT 20" --json
```

## Error Handling

Commands validate inputs and return clear errors:

- Missing project: `Error: Project '<name>' not found.`
- Missing run: `Error: Run '<name>' not found in project '<project>'.`
- Missing metric: `Error: Metric '<name>' not found in run '<run>' of project '<project>'.`

All errors exit with non-zero status code and write to stderr.

## Key Options

- `--project`: Project name (required for most commands)
- `--run`: Run name (required for run-specific commands)
- `--metric`: Metric name (required for metric-specific commands)
- `--sql`: Read-only SQL query (for `trackio query`)
- `--json`: Output in JSON format instead of human-readable
- `--space`: HF Space ID (e.g. `user/space`) or Space URL to query remotely (for `list`/`get`/`query` commands)
- `--hf-token`: HF token for accessing private Spaces (for `list`/`get`/`query` commands with `--space`)
- `--step`: Exact step filter (for `get metric`, `get snapshot`)
- `--around`: Center step for window filter (for `get metric`, `get snapshot`)
- `--at-time`: Center ISO timestamp for window filter (for `get metric`, `get snapshot`)
- `--window`: Window size: ±steps for `--around`, ±seconds for `--at-time` (default: 10)
- `--level`: Alert level filter (`info`, `warn`, `error`) (for `list alerts`)
- `--since`: ISO timestamp to filter alerts after (for `list alerts`)
- `--mcp-server`: Also serve an MCP server (for `show` command)
- `--color-palette`: Comma-separated hex colors (for `show` command)
- `--private`: Create private Space (for `sync` command)
- `--force`: Overwrite existing database (for `sync` command)

## JSON Output Structure

### List Projects
```json
{"projects": ["project1", "project2"]}
```

### List Runs
```json
{"project": "my-project", "runs": ["run1", "run2"]}
```

### Project Summary
```json
{
  "project": "my-project",
  "num_runs": 2,
  "runs": [
    {"id": "3f2a...", "name": "run1", "created_at": "2025-06-01T12:00:00.123456+00:00"},
    {"id": "9b1c...", "name": "run2", "created_at": "2025-06-01T13:00:00.654321+00:00"}
  ],
  "last_activity": 100
}
```

`last_activity` is the highest step logged in any run.

### Run Summary
```json
{
  "project": "my-project",
  "run": "my-run",
  "run_id": null,
  "num_logs": 50,
  "metrics": ["loss", "accuracy"],
  "config": {"learning_rate": 0.001, "_Command": "python train.py --lr 1e-3", "...": "..."},
  "last_step": 49
}
```

`config` includes reserved `_`-prefixed keys Trackio adds: `_Username`, `_Created`, `_Group`, `_Command` (launch command, secrets redacted), and the provenance records `_Code`, `_Environment`, `_Job`.

### Metric Values
```json
{
  "project": "my-project",
  "run": "my-run",
  "metric": "loss",
  "values": [
    {"timestamp": "2024-01-01T00:00:00.512345+00:00", "step": 0, "value": 0.5},
    {"timestamp": "2024-01-01T00:01:00.204871+00:00", "step": 1, "value": 0.4}
  ]
}
```

### Query Result
```json
{
  "project": "my-project",
  "query": "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name",
  "columns": ["name"],
  "rows": [
    {"name": "alerts"},
    {"name": "configs"},
    {"name": "metrics"}
  ],
  "row_count": 3
}
```

## MCP Server

A running Trackio dashboard can serve a streamable-HTTP MCP server, so an MCP client can query it without the CLI.

**Enable it**

- Local: `pip install "trackio[mcp]"`, then `trackio show --mcp-server` (or `trackio.show(mcp_server=True)`, or `GRADIO_MCP_SERVER=True trackio show`). The endpoint is `http://127.0.0.1:7860/mcp/`; use the port `trackio show` printed if 7860 was taken.
- Space: Gradio Spaces created by `trackio.init(space_id=...)` or `trackio sync` install `trackio[mcp]` and set `GRADIO_MCP_SERVER=True`, so the endpoint is `https://<space-subdomain>.hf.space/mcp/` (e.g. `https://username-trackio.hf.space/mcp/`). Static Spaces have no server and no MCP. A private Space also needs your HF token in the client's `Authorization: Bearer` header.

Client config:

```json
{"mcpServers": {"trackio": {"url": "http://127.0.0.1:7860/mcp/"}}}
```

**Tools** (from `trackio/mcp_setup.py`; list the server's tools for the authoritative set). Run-scoped tools take `run` (a name) or `run_id`.

| Tool | Key arguments | CLI equivalent |
|------|---------------|----------------|
| `get_all_projects` | — | `list projects` |
| `get_runs_for_project` | `project` | `list runs` (returns `{id, name, created_at}` records) |
| `get_project_summary` | `project` | `get project` |
| `get_run_summary` | `project`, `run` | `get run` |
| `get_metrics_for_run` | `project`, `run` | `list metrics` |
| `get_metric_values` | `project`, `run`, `metric_name`, then `step`, or `around_step` / `at_time` with `window`; `max_points` | `get metric` |
| `get_snapshot` | `project`, `run`, then `step`, or `around_step` / `at_time` with `window` | `get snapshot` |
| `get_system_metrics_for_run` | `project`, `run` | `list system-metrics` |
| `get_system_logs` | `project`, `run` | `get system-metric` |
| `get_logs` | `project`, `run`, `scalar_only` | every logged row (subsampled to ~3000) |
| `get_alerts` | `project`, optional `run`, `level`, `since` | `list alerts` |
| `get_settings` | — | dashboard settings |
| `delete_run` | `project`, `run`, token | — |
| `rename_run` | `project`, `old_name`, `new_name`, token | — |
| `trigger_sync` | token | — |

Argument names differ from CLI flags (`metric_name`, `around_step`), and `around_step` / `at_time` filter only when `window` is also passed (the CLI defaults `--window` to 10). As with the CLI, `around_step` is the direct way to look around an alert's `step`.

**Mutation tools** (`delete_run`, `rename_run`, `trigger_sync`) need a token; read tools never do:

- Local server: pass `write_token`, the value in the `?write_token=...` URL that `trackio show` prints (or `TRACKIO_WRITE_TOKEN` if it was set before launch). It is the same token the dashboard's Settings page accepts.
- Space: pass `hf_token`, an HF token with write access to the Space.

**MCP or CLI?**

- Use MCP when you are connected to the server (for example, you loaded this skill from it) and have no shell with `trackio` installed. Results come back as structured data, like the CLI's `--json`.
- Use the CLI for anything the MCP tools don't cover: traces (`list traces`, `get trace`, `get trace-summary`), SQL (`query project`), reports, artifacts, logbooks, `verify`, `export`, and Space management. With a shell, `--space` reaches the same Space data.
- The dashboard also serves its functions over plain HTTP as `POST <dashboard>/api/<name>` with a JSON body of arguments, returning `{"data": ...}`. This includes functions that are not MCP tools, such as `query_project` (`{"project", "query"}`), `get_traces`, and `get_console_output` (a run's captured stdout/stderr).

## References

- **Storage schema and direct SQL**: See [storage_schema.md](storage_schema.md)
- **Complete CLI documentation**: https://huggingface.co/docs/trackio/cli_commands
- **API and MCP server**: https://huggingface.co/docs/trackio/api_mcp_server
