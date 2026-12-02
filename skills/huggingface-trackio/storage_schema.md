# Trackio Storage Schema and Direct SQL

Use this reference when you need to inspect Trackio data directly instead of going through higher-level `trackio list` or `trackio get` commands.

## Where Data Is Stored

- Local project databases live in `TRACKIO_DIR`, which defaults to `~/.cache/huggingface/trackio`.
- Each project is stored in its own SQLite file, `{project}.db`, named after the project with every character other than `[A-Za-z0-9_-]` removed.
- Media files live under `TRACKIO_DIR/media/`, artifact blobs under `TRACKIO_DIR/artifacts/`.
- Parquet files are derived exports written from SQLite for syncing and static Spaces.

## SQLite Tables

Trackio defines its live schema in `trackio/sqlite_storage.py` inside `SQLiteStorage.init_db()`. The database's schema version is in `PRAGMA user_version`.

**`run_id` vs `run_name`**: every run-scoped table carries both. `run_id` identifies a run; `run_name` is its display name. Two runs can share a name (re-using a name without `resume`), and the CLI's `--run <name>` resolves to the most recently created one, so group by `run_id` when names may repeat.

### `metrics`

- `id`: integer primary key
- `run_id`: run identifier
- `timestamp`: ISO timestamp (UTC)
- `run_name`: run display name
- `step`: integer step
- `metrics`: JSON text payload
- `log_id`: optional deduplication key
- `space_id`: optional pending-sync marker

Indexes:

- `(run_id, step)`
- `(run_id, timestamp)`
- `(run_id, run_name, timestamp)`
- unique partial index on `log_id`
- partial index on `space_id`

### `configs`

- `id`: integer primary key
- `run_id`: run identifier
- `run_name`: run display name
- `config`: JSON text payload, including Trackio's reserved `_`-prefixed keys (`_Command`, `_Code`, `_Environment`, `_Job`, `_Username`, `_Created`, `_Group`)
- `created_at`: ISO timestamp

Constraints:

- unique `run_id`
- index on `run_name`

### `system_metrics`

- `id`: integer primary key
- `run_id`: run identifier
- `timestamp`: ISO timestamp (UTC)
- `run_name`: run display name
- `metrics`: JSON text payload
- `log_id`: optional deduplication key
- `space_id`: optional pending-sync marker

Indexes:

- `(run_id, timestamp)`
- unique partial index on `log_id`
- partial index on `space_id`

### `project_metadata`

- `key`: primary key
- `value`: metadata value

### `pending_uploads`

- `id`
- `space_id`
- `run_id`
- `run_name`
- `step`
- `file_path`
- `relative_path`
- `created_at`
- `kind`
- `digest`

### `alerts`

- `id`
- `run_id`
- `timestamp`
- `run_name`
- `title`
- `text`
- `level` (`info`, `warn`, `error`)
- `step`
- `alert_id`

Indexes:

- `run_id`
- `timestamp`
- unique partial index on `alert_id`

### `traces`

- `id` (primary key, `run_id:log_id:key[:index]`)
- `run_id`
- `run_name`
- `timestamp`
- `step`
- `key` — the key used in the `trackio.log()` payload
- `trace_index` — position when traces were logged as a list, else NULL
- `messages` — JSON, OpenAI-style messages
- `metadata` — JSON, trace-level metadata
- `spans` — JSON array of execution spans, defaults to `[]`
- `search_text` — flattened text backing `--search`
- `log_id`, `space_id`

Indexes:

- `(run_id, step)`
- `(run_id, timestamp)`
- `search_text`

`spans` is a JSON array, so use `json_each` to analyze it. Each span may carry
`id`, `parent_id`, `name`, `kind` (`span`/`generation`/`tool`), `start_time`,
`end_time`, `duration_ms`, `status`, `error`, `input`, `output`, `model`,
`usage.input_tokens`, `usage.output_tokens`, `cost_usd`, and `metadata`:

```bash
trackio query project --project <name> --sql "
SELECT json_extract(s.value,'\$.name') AS operation, COUNT(*) AS calls
FROM traces, json_each(traces.spans) AS s
GROUP BY operation ORDER BY calls DESC"
```

Prefer the dedicated commands (`trackio get trace-summary`, `trackio list
traces`) over hand-written SQL where they cover the question — see
[traces.md](traces.md).

### Artifact tables

- `artifacts`: `id`, `name` (unique), `type`, `description`, `created_at`
- `artifact_versions`: `id`, `artifact_id`, `version` (0, 1, ...), `manifest_digest`, `manifest` (JSON file list), `metadata`, `size_bytes`, `producer_run_id`, `producer_run_name`, `created_at`
- `artifact_aliases`: `artifact_id`, `alias`, `artifact_version_id`
- `run_artifact_links`: `run_id`, `run_name`, `run_project`, `artifact_version_id`, `direction` (`input`/`output`), `created_at`
- `external_run_artifact_links`: links from a run to an artifact version that lives in another project (`source_project`, `source_artifact`, `source_version`, `direction`, ...)

Prefer `trackio list artifacts` / `trackio get artifact` for common lookups.

## Parquet Layout

Trackio flattens JSON blobs when exporting parquet:

- `{project}.parquet` comes from `metrics`
- `{project}_system.parquet` comes from `system_metrics`
- `{project}_configs.parquet` comes from `configs`
- `{project}_traces.parquet` comes from `traces`
- `{project}_{table}.parquet` for each artifact table

Static export layout:

- `metrics.parquet`
- `aux/system_metrics.parquet`
- `aux/configs.parquet`
- `aux/traces.parquet`
- `aux/{artifact table}.parquet`
- `runs.json`
- `settings.json`

The flattened parquet files keep structural columns such as `timestamp`, `run_name`, and `step`, then add one column per JSON key found in the source payload.

## Direct SQL With The CLI

Use `trackio query` for read-only SQL:

```bash
trackio query project --project my-project --sql "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name" --json
trackio query project --project my-project --sql "PRAGMA table_info(metrics)"
trackio query project --project my-project --sql "SELECT run_name, MAX(step) AS last_step FROM metrics GROUP BY run_name ORDER BY last_step DESC"
```

Remote query works too:

```bash
trackio query project --project my-project --sql "SELECT COUNT(*) AS num_alerts FROM alerts" --space username/my-space --json
```

`trackio query` accepts read-only `SELECT`, `WITH`, and safe schema `PRAGMA` queries. A query that returns more than 10,000 rows fails; add a `LIMIT` or aggregate.

## Common Query Patterns

Recent alerts:

```bash
trackio query project --project my-project --sql "SELECT timestamp, run_name, level, title, step FROM alerts ORDER BY timestamp DESC LIMIT 20"
```

Latest step per run:

```bash
trackio query project --project my-project --sql "SELECT run_id, run_name, MAX(step) AS last_step FROM metrics GROUP BY run_id ORDER BY last_step DESC"
```

Recent configs:

```bash
trackio query project --project my-project --sql "SELECT run_name, created_at, config FROM configs ORDER BY created_at DESC"
```

Compare a hyperparameter across runs:

```bash
trackio query project --project my-project --sql "SELECT run_name, json_extract(config,'\$.lr') AS lr, json_extract(config,'\$._Command') AS command FROM configs"
```

Schema inspection:

```bash
trackio query project --project my-project --sql "PRAGMA index_list(metrics)"
```

## Agent Guidance

- Start with `trackio list projects --json` if you do not know the project name yet.
- Use `trackio get` for common summaries and metric retrieval.
- Fall back to `trackio query` when you need one-off aggregates, joins, or schema introspection.
- Prefer `--json` when another agent or script needs to consume the result.
