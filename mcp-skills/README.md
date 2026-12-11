# MCP skills (SEP-2640)

Curated skills served to MCP clients by
[hf-mcp-server](https://github.com/huggingface/hf-mcp-server) through the
Skills-over-MCP extension (SEP-2640: `skills/list` and `skill://` resources).

This directory is separate from `skills/`, which feeds the CLI/agent plugins
(`distribution/latest`). Skills here are written for an MCP host: the
connection is already authenticated, there may be no local filesystem or
shell, and all compute runs remotely through MCP tools.

## Layout

```
mcp-skills/
  manifest.yaml          # single source of truth: what is served and to whom
  ROADMAP.md             # checklist of planned skills and capability/billing gates
  legacy/<name>/         # published skills for the default (legacy) tool profile
  ptc/<name>/            # published skills for the PTC tool profile
  shared/<name>/         # published skills identical for both profiles
  _common/               # optional shared files composed into skills via `include`
  review/                # draft/staged skills held back from manifest.yaml
```

## Manifest

```yaml
schema_version: 1
skills:
  - skill_path: legacy/hf-space-static        # -> skill://legacy/hf-space-static/SKILL.md
    source: mcp-skills/legacy/hf-space-static
    mcp:
      profiles: [legacy]                      # legacy, ptc, or both
      requiresCapabilities: [canCreateRepos, canWriteFiles]
      requiresTools: [create_repo, hf_fs_write]
```

- `skill_path` is `<prefix>/<name>`; `<name>` must equal the `SKILL.md`
  frontmatter `name` and the `source` directory name.
- The prefix must match `profiles`: `legacy/` for `[legacy]`, `ptc/` for
  `[ptc]`, `shared/` for `[legacy, ptc]`. A name may appear only once per
  profile (so `shared/foo` and `legacy/foo` cannot coexist).
- `requiresCapabilities` uses hf-mcp-server's `CapabilityRequirement` values
  (`anonymous`, `authenticated`, `verified`, `canCreateRepos`, `canWriteFiles`,
  `canReadJobs`, `canManageJobsAndSandboxes`).
- `requiresTools` must name tools that exist in every listed profile. The
  `mcp` block is the filtering contract for hf-mcp-server: a skill should be
  listed only when the caller's profile, capabilities and enabled tools
  satisfy it.
- Optional `include` entries (`from` -> `to`) compose shared files from
  `mcp-skills/_common/` into a skill root; targets may not overwrite `SKILL.md`
  or collide with other files, and symlinks or paths outside the repository are
  rejected.

## Authoring rules

- Frontmatter: `name`, `description` (1-1024 chars), optional `license`,
  `compatibility`, `metadata` (string values), `allowed-tools`. Use plain or
  double-quoted single-line strings only; block scalars and multi-line values
  are rejected so the published JSON matches what the server's YAML 1.2 parser
  reads.
- Keep activation descriptions terse and focused so skills do not fire by
  mistake, and keep `SKILL.md` condensed.
- Never ask the user for a token or tell them to run `hf auth login`; use
  `hf_whoami` for identity and plan.
- Do not assume a local shell, filesystem, `uv` or `git` on the MCP host.
- Every tool name and argument must match the current tool schemas in
  hf-mcp-server (`packages/mcp/src`, `packages/mcp/src/ptc/tools`).

## Build and test

```bash
uv run scripts/test_build_mcp_distribution.py
uv run scripts/build_mcp_distribution.py \
  --manifest mcp-skills/manifest.yaml \
  --out-dir out/mcp-distribution/latest \
  --uri-prefix skill://
```

The output holds the expanded skills, `skills.json` (SEP-2640 entries plus the
`mcp` filter block, with SHA-256 digest and size per resource),
`manifest.json` and `_SUCCESS`. CI publishes it to
`hf://buckets/huggingface/skills/mcp/latest` on pushes to `main`.
