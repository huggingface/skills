#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml==6.0.3"]
# ///
"""Build the curated Skills-over-MCP (SEP-2640) distribution served by hf-mcp-server.

The source of truth is ``mcp-skills/manifest.yaml``. Each manifest entry names a
``skill_path`` (``legacy/<name>``, ``ptc/<name>`` or ``shared/<name>``), the
``source`` directory holding its ``SKILL.md``, optional ``include`` entries that
compose shared reference files into the skill, and an ``mcp`` block that
hf-mcp-server uses to filter the skill per request (tool profile, required auth
capabilities and required tools).

Output layout (``--out-dir``):

* ``<skill_path>/...``: the expanded files of every skill;
* ``skills.json``: SEP-2640 skill entries (``uri``, ``frontmatter``,
  ``resources`` with raw-byte SHA-256 ``digest`` and ``size``) plus the ``mcp``
  filter block, ordered by ``uri``;
* ``manifest.json``: build metadata;
* ``_SUCCESS``: completion marker.

Validation mirrors the strict snapshot loader in hf-mcp-server
(``packages/app/src/server/skills/skill-loader.ts``) so that a successful build
always loads there.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote

import yaml

SCHEMA_VERSION = 1
SOURCE_REPO = "huggingface/skills"
SKILL_MD = "SKILL.md"

# Same frontmatter delimiters as skill-loader.ts FRONTMATTER_RE.
FRONTMATTER_RE = re.compile(r"\A---[^\S\r\n]*\r?\n(.*?)\r?\n---[^\S\r\n]*(?:\r?\n|\Z)", re.DOTALL)
SKILL_NAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")
REG_NAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$")
CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")

# Plain YAML scalars that the YAML 1.2 core schema (the Node `yaml` package used by
# hf-mcp-server) resolves to something other than a string.
YAML12_NON_STRING_RES = (
	re.compile(r"^(?:~|null|Null|NULL)?$"),
	re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"),
	re.compile(r"^[-+]?[0-9]+$"),
	re.compile(r"^0o[0-7]+$"),
	re.compile(r"^0x[0-9a-fA-F]+$"),
	re.compile(r"^[-+]?(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)(?:[eE][-+]?[0-9]+)?$"),
	re.compile(r"^[-+]?\.(?:inf|Inf|INF)$"),
	re.compile(r"^\.(?:nan|NaN|NAN)$"),
)

IGNORE_DIRS = {"node_modules", "__pycache__"}
IGNORE_FILES = {".DS_Store"}

URI_PREFIX = "skill://"

# Limits enforced by hf-mcp-server's skill-loader.ts.
MAX_SKILL_RESOURCES = 512
MAX_SKILL_BYTES = 16 * 1024 * 1024
MAX_SKILLS = 1_000
MAX_RESOURCES = 10_000
MAX_RESOURCE_BYTES = 25 * 1024 * 1024
MAX_MANIFEST_BYTES = 5 * 1024 * 1024
MAX_SNAPSHOT_BYTES = 128 * 1024 * 1024

PROFILES = ("legacy", "ptc")
# Profile set -> required first segment of skill_path.
PROFILE_PREFIXES: dict[frozenset[str], str] = {
	frozenset({"legacy"}): "legacy",
	frozenset({"ptc"}): "ptc",
	frozenset({"legacy", "ptc"}): "shared",
}

# CapabilityRequirement in hf-mcp-server packages/mcp/src/whoami/capabilities.ts.
KNOWN_CAPABILITIES = frozenset(
	{
		"anonymous",
		"authenticated",
		"verified",
		"canCreateRepos",
		"canWriteFiles",
		"canReadJobs",
		"canManageJobsAndSandboxes",
	}
)

# Legacy built-in tools: hf_whoami plus ALL_BUILTIN_TOOL_IDS in packages/mcp/src/tool-ids.ts.
LEGACY_TOOLS = frozenset(
	{
		"hf_whoami",
		"hub_repo_details",
		"hf_fs",
		"hf_fs_write",
		"create_repo",
		"hf_jobs",
		"hf_sandbox",
		"hf_sandbox_exec",
		"hf_sandbox_fs",
		"dynamic_space",
	}
)

# PTC tools: every definePtcTool name in packages/mcp/src/ptc/tools/*.ts.
PTC_TOOLS = frozenset(
	{
		# account
		"hf_whoami",
		"hf_repo_create",
		"hf_repo_write_files",
		# listing
		"hf_models_search",
		"hf_datasets_search",
		"hf_spaces_list",
		"hf_spaces_search",
		# collections
		"hf_collections_search",
		"hf_collection_get",
		# repo
		"hf_repo_info",
		"hf_repo_list_files",
		"hf_repo_paths_info",
		"hf_repo_read_text",
		"hf_repo_read_image",
		"hf_repo_history",
		# docs
		"hf_docs_search",
		"hf_docs_read",
		# people
		"hf_profile_get",
		"hf_org_members",
		"hf_follow_graph",
		"hf_user_likes",
		"hf_repo_likers",
		"hf_activity",
		"hf_discussions_list",
		"hf_discussion_get",
		# discovery
		"hf_trending",
		"hf_repo_fulltext_search",
		"hf_hub_lookup",
		"hf_filter_values",
		"hf_hardware_flavors",
		"hf_buckets_list",
		# spaces
		"hf_space_tools",
		"hf_space_invoke",
		# jobs
		"hf_job_run",
		"hf_job_schedule",
		"hf_jobs_list",
		"hf_job_get",
		"hf_job_logs",
		"hf_job_cancel",
		"hf_job_update",
		# dataset
		"hf_dataset_structure",
		"hf_dataset_rows",
		# papers
		"hf_papers_search",
		"hf_daily_papers",
		"hf_paper_get",
		"hf_paper_read",
		# sandbox
		"hf_sandbox_create",
		"hf_sandbox_status",
		"hf_sandbox_terminate",
		"hf_sandbox_exec",
		"hf_sandbox_kill",
		"hf_sandbox_fs_read",
		"hf_sandbox_fs_write",
	}
)

TOOLS_BY_PROFILE: dict[str, frozenset[str]] = {"legacy": LEGACY_TOOLS, "ptc": PTC_TOOLS}

MANIFEST_KEYS = {"schema_version", "skills"}
ENTRY_KEYS = {"skill_path", "source", "include", "mcp"}
INCLUDE_KEYS = {"from", "to"}
MCP_KEYS = {"profiles", "requiresCapabilities", "requiresTools"}


class BuildError(ValueError):
	"""Raised when the manifest or a skill fails validation."""


@dataclass(frozen=True)
class McpFilter:
	profiles: list[str]
	requires_capabilities: list[str]
	requires_tools: list[str]

	def to_json(self) -> dict[str, Any]:
		return {
			"profiles": list(self.profiles),
			"requiresCapabilities": list(self.requires_capabilities),
			"requiresTools": list(self.requires_tools),
		}


@dataclass
class McpSkill:
	skill_path: str
	name: str
	source_dir: Path
	frontmatter: dict[str, Any]
	mcp: McpFilter
	# Relative output path (POSIX) -> source file.
	files: dict[str, Path] = field(default_factory=dict)


def utc_now() -> str:
	return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


# ---------------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------------


def validate_segment(segment: str, context: str) -> None:
	if segment in {"", ".", ".."}:
		raise BuildError(f"{context}: unsafe path segment {segment!r}")
	if "\\" in segment or "/" in segment or CONTROL_CHAR_RE.search(segment):
		raise BuildError(f"{context}: unsafe path segment {segment!r}")


def split_relative_path(value: Any, context: str) -> list[str]:
	"""Validate a relative POSIX path and return its segments."""
	if not isinstance(value, str) or not value:
		raise BuildError(f"{context}: must be a non-empty relative path")
	if value.startswith("/") or PurePosixPath(value).is_absolute() or re.match(r"^[A-Za-z]:", value):
		raise BuildError(f"{context}: absolute paths are not allowed: {value!r}")
	segments = value.split("/")
	for segment in segments:
		validate_segment(segment, context)
	return segments


def resolve_in_repo(repo_root: Path, value: Any, context: str) -> Path:
	"""Resolve a repo-relative path, rejecting escapes and symlinks on the way."""
	segments = split_relative_path(value, context)
	current = repo_root
	for segment in segments:
		current = current / segment
		if current.is_symlink():
			raise BuildError(f"{context}: symlinks are not allowed: {current}")
	resolved = current.resolve()
	try:
		resolved.relative_to(repo_root)
	except ValueError as exc:
		raise BuildError(f"{context}: path escapes the repository root: {value!r}") from exc
	if not resolved.exists():
		raise BuildError(f"{context}: path does not exist: {value!r}")
	return resolved


def collect_files(root: Path, context: str) -> dict[str, Path]:
	"""Return regular files under root keyed by POSIX relative path; reject symlinks."""
	files: dict[str, Path] = {}
	for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
		current = Path(dirpath)
		kept_dirs = []
		for dirname in sorted(dirnames):
			path = current / dirname
			if path.is_symlink():
				raise BuildError(f"{context}: symlinks are not allowed: {path}")
			if dirname in IGNORE_DIRS:
				continue
			kept_dirs.append(dirname)
		dirnames[:] = kept_dirs
		for filename in sorted(filenames):
			if filename in IGNORE_FILES:
				continue
			path = current / filename
			if path.is_symlink():
				raise BuildError(f"{context}: symlinks are not allowed: {path}")
			if not path.is_file():
				raise BuildError(f"{context}: not a regular file: {path}")
			rel = path.relative_to(root).as_posix()
			split_relative_path(rel, context)
			files[rel] = path
	return dict(sorted(files.items()))


# ---------------------------------------------------------------------------
# Frontmatter (parity with skill-loader.ts)
# ---------------------------------------------------------------------------


def check_yaml_parity(node: yaml.Node, skill_md: Path) -> None:
	"""Reject YAML whose YAML 1.1 (PyYAML) and YAML 1.2 (Node yaml) readings could differ."""
	if isinstance(node, yaml.MappingNode):
		seen: set[str] = set()
		for key_node, value_node in node.value:
			if not isinstance(key_node, yaml.ScalarNode):
				raise BuildError(f"{skill_md}: frontmatter keys must be strings")
			check_yaml_parity(key_node, skill_md)
			if key_node.value in seen:
				raise BuildError(f"{skill_md}: duplicate frontmatter key {key_node.value!r}")
			seen.add(key_node.value)
			check_yaml_parity(value_node, skill_md)
	elif isinstance(node, yaml.SequenceNode):
		for item in node.value:
			check_yaml_parity(item, skill_md)
	elif isinstance(node, yaml.ScalarNode):
		if node.style in {"|", ">"}:
			raise BuildError(
				f"{skill_md}: block scalars (| or >) are not allowed in frontmatter; use a single-line string"
			)
		if node.start_mark.line != node.end_mark.line:
			raise BuildError(f"{skill_md}: multi-line frontmatter values are not allowed; use a single-line string")
		if node.style is None and any(pattern.match(node.value) for pattern in YAML12_NON_STRING_RES):
			raise BuildError(
				f"{skill_md}: plain scalar {node.value!r} is not a string in YAML 1.2; quote it"
			)
	else:  # pragma: no cover - yaml.compose only yields the node kinds above
		raise BuildError(f"{skill_md}: unsupported YAML node {type(node).__name__}")


def check_string_leaves(value: Any, skill_md: Path, location: str = "frontmatter") -> None:
	if isinstance(value, dict):
		for key, item in value.items():
			if not isinstance(key, str):
				raise BuildError(f"{skill_md}: {location} keys must be strings")
			check_string_leaves(item, skill_md, f"{location}.{key}")
	elif isinstance(value, list):
		for index, item in enumerate(value):
			check_string_leaves(item, skill_md, f"{location}[{index}]")
	elif not isinstance(value, str):
		raise BuildError(f"{skill_md}: {location} must be a string (got {type(value).__name__})")


def parse_skill_md(skill_md: Path) -> dict[str, Any]:
	try:
		text = skill_md.read_bytes().decode("utf-8")
	except UnicodeDecodeError as exc:
		raise BuildError(f"{skill_md}: not valid UTF-8") from exc
	match = FRONTMATTER_RE.match(text)
	if not match or not match.group(1):
		raise BuildError(f"{skill_md}: must begin with YAML frontmatter")
	source = match.group(1)
	try:
		node = yaml.compose(source, Loader=yaml.SafeLoader)
		meta = yaml.safe_load(source)
	except yaml.YAMLError as exc:
		raise BuildError(f"{skill_md}: invalid YAML frontmatter: {exc}") from exc
	if not isinstance(node, yaml.MappingNode) or not isinstance(meta, dict):
		raise BuildError(f"{skill_md}: frontmatter must be a mapping")
	check_yaml_parity(node, skill_md)
	check_string_leaves(meta, skill_md)
	try:
		json.dumps(meta, ensure_ascii=False)
	except (TypeError, ValueError) as exc:
		raise BuildError(f"{skill_md}: frontmatter is not JSON-compatible") from exc
	return meta


def validate_frontmatter(meta: dict[str, Any], skill_name: str, skill_md: Path) -> None:
	name = meta.get("name")
	if not isinstance(name, str) or not SKILL_NAME_RE.fullmatch(name) or "--" in name:
		raise BuildError(f"{skill_md}: invalid frontmatter name {name!r}")
	if name != skill_name:
		raise BuildError(f"{skill_md}: frontmatter name {name!r} must equal skill_path name {skill_name!r}")
	description = meta.get("description")
	if not isinstance(description, str) or not 1 <= len(description) <= 1024:
		raise BuildError(f"{skill_md}: description must contain 1-1024 characters")
	license_value = meta.get("license")
	if license_value is not None and not isinstance(license_value, str):
		raise BuildError(f"{skill_md}: license must be a string")
	compatibility = meta.get("compatibility")
	if compatibility is not None and (not isinstance(compatibility, str) or not 1 <= len(compatibility) <= 500):
		raise BuildError(f"{skill_md}: compatibility must contain 1-500 characters")
	metadata = meta.get("metadata")
	if metadata is not None and (
		not isinstance(metadata, dict)
		or any(not isinstance(key, str) or not isinstance(value, str) for key, value in metadata.items())
	):
		raise BuildError(f"{skill_md}: metadata must map string keys to string values")
	allowed_tools = meta.get("allowed-tools")
	if allowed_tools is not None and not isinstance(allowed_tools, str):
		raise BuildError(f"{skill_md}: allowed-tools must be a string")


# ---------------------------------------------------------------------------
# Manifest validation
# ---------------------------------------------------------------------------


def check_keys(value: dict[str, Any], allowed: set[str], context: str) -> None:
	unknown = sorted(set(value) - allowed)
	if unknown:
		raise BuildError(f"{context}: unknown keys {unknown}")


def validate_skill_path(value: Any, context: str) -> list[str]:
	segments = split_relative_path(value, f"{context}: skill_path")
	if len(segments) < 2:
		raise BuildError(f"{context}: skill_path must be <prefix>/<name>, got {value!r}")
	if not REG_NAME_RE.fullmatch(segments[0]):
		raise BuildError(f"{context}: skill_path prefix {segments[0]!r} is not a valid URI reg-name")
	name = segments[-1]
	if not SKILL_NAME_RE.fullmatch(name) or "--" in name:
		raise BuildError(f"{context}: invalid skill name {name!r} in skill_path")
	return segments


def unique_string_list(value: Any, context: str, *, allow_empty: bool) -> list[str]:
	if value is None:
		value = []
	if not isinstance(value, list) or any(not isinstance(item, str) or not item for item in value):
		raise BuildError(f"{context}: must be a list of non-empty strings")
	if not allow_empty and not value:
		raise BuildError(f"{context}: must not be empty")
	if len(set(value)) != len(value):
		raise BuildError(f"{context}: contains duplicates")
	return list(value)


def validate_mcp(value: Any, segments: list[str], context: str) -> McpFilter:
	if not isinstance(value, dict):
		raise BuildError(f"{context}: mcp must be a mapping")
	check_keys(value, MCP_KEYS, f"{context}: mcp")
	profiles = unique_string_list(value.get("profiles"), f"{context}: mcp.profiles", allow_empty=False)
	unknown_profiles = sorted(set(profiles) - set(PROFILES))
	if unknown_profiles:
		raise BuildError(f"{context}: unknown profiles {unknown_profiles} (known: {list(PROFILES)})")
	expected_prefix = PROFILE_PREFIXES[frozenset(profiles)]
	if segments[0] != expected_prefix:
		raise BuildError(
			f"{context}: profiles {sorted(profiles)} require skill_path to start with {expected_prefix + '/'!r}"
		)

	capabilities = unique_string_list(
		value.get("requiresCapabilities"), f"{context}: mcp.requiresCapabilities", allow_empty=True
	)
	unknown_caps = sorted(set(capabilities) - KNOWN_CAPABILITIES)
	if unknown_caps:
		raise BuildError(f"{context}: unknown requiresCapabilities {unknown_caps}")

	tools = unique_string_list(value.get("requiresTools"), f"{context}: mcp.requiresTools", allow_empty=True)
	for profile in profiles:
		unknown_tools = sorted(set(tools) - TOOLS_BY_PROFILE[profile])
		if unknown_tools:
			raise BuildError(f"{context}: requiresTools {unknown_tools} are not {profile} tools")

	return McpFilter(
		profiles=[profile for profile in PROFILES if profile in profiles],
		requires_capabilities=capabilities,
		requires_tools=tools,
	)


def add_target(files: dict[str, Path], target: str, source: Path, context: str) -> None:
	if target in files:
		raise BuildError(f"{context}: target {target!r} collides with another file in the skill")
	parts = target.split("/")
	for length in range(1, len(parts)):
		prefix = "/".join(parts[:length])
		if prefix in files:
			raise BuildError(f"{context}: target {target!r} collides with file {prefix!r}")
	prefix = target + "/"
	if any(existing.startswith(prefix) for existing in files):
		raise BuildError(f"{context}: target {target!r} collides with a directory in the skill")
	files[target] = source


def load_entry(raw: Any, index: int, repo_root: Path) -> McpSkill:
	context = f"skills[{index}]"
	if not isinstance(raw, dict):
		raise BuildError(f"{context}: must be a mapping")
	check_keys(raw, ENTRY_KEYS, context)
	segments = validate_skill_path(raw.get("skill_path"), context)
	skill_path = "/".join(segments)
	context = f"{context} ({skill_path})"
	name = segments[-1]
	mcp = validate_mcp(raw.get("mcp"), segments, context)

	source_dir = resolve_in_repo(repo_root, raw.get("source"), f"{context}: source")
	if not source_dir.is_dir():
		raise BuildError(f"{context}: source must be a directory")
	if source_dir.name != name:
		raise BuildError(f"{context}: source directory must be named {name!r}, got {source_dir.name!r}")
	skill_md = source_dir / SKILL_MD
	if skill_md.is_symlink() or not skill_md.is_file():
		raise BuildError(f"{context}: {SKILL_MD} missing in {source_dir}")
	frontmatter = parse_skill_md(skill_md)
	validate_frontmatter(frontmatter, name, skill_md)

	files: dict[str, Path] = {}
	for rel, path in collect_files(source_dir, f"{context}: source").items():
		add_target(files, rel, path, f"{context}: source")

	includes = raw.get("include") or []
	if not isinstance(includes, list):
		raise BuildError(f"{context}: include must be a list")
	for include_index, include in enumerate(includes):
		include_context = f"{context}: include[{include_index}]"
		if not isinstance(include, dict):
			raise BuildError(f"{include_context}: must be a mapping")
		check_keys(include, INCLUDE_KEYS, include_context)
		origin = resolve_in_repo(repo_root, include.get("from"), f"{include_context}: from")
		to_segments = split_relative_path(include.get("to"), f"{include_context}: to")
		to = "/".join(to_segments)
		if to == SKILL_MD:
			raise BuildError(f"{include_context}: include may not replace {SKILL_MD}")
		if origin.is_file():
			add_target(files, to, origin, include_context)
		elif origin.is_dir():
			included = collect_files(origin, include_context)
			if not included:
				raise BuildError(f"{include_context}: directory {include.get('from')!r} has no files")
			for rel, path in included.items():
				target = f"{to}/{rel}"
				if target == SKILL_MD:
					raise BuildError(f"{include_context}: include may not replace {SKILL_MD}")
				add_target(files, target, path, include_context)
		else:
			raise BuildError(f"{include_context}: from must be a regular file or directory")

	if SKILL_MD not in files:
		raise BuildError(f"{context}: {SKILL_MD} was not collected")
	if len(files) > MAX_SKILL_RESOURCES:
		raise BuildError(f"{context}: {len(files)} resources exceed the limit of {MAX_SKILL_RESOURCES}")

	return McpSkill(
		skill_path=skill_path,
		name=name,
		source_dir=source_dir,
		frontmatter=frontmatter,
		mcp=mcp,
		files=dict(sorted(files.items())),
	)


def load_manifest(manifest_path: Path, repo_root: Path) -> list[McpSkill]:
	try:
		data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
	except yaml.YAMLError as exc:
		raise BuildError(f"{manifest_path}: invalid YAML: {exc}") from exc
	if not isinstance(data, dict):
		raise BuildError(f"{manifest_path}: must be a mapping")
	check_keys(data, MANIFEST_KEYS, str(manifest_path))
	if data.get("schema_version") != SCHEMA_VERSION:
		raise BuildError(f"{manifest_path}: schema_version must be {SCHEMA_VERSION}")
	entries = data.get("skills")
	if not isinstance(entries, list) or not entries:
		raise BuildError(f"{manifest_path}: skills must be a non-empty list")

	skills: list[McpSkill] = []
	seen_paths: set[str] = set()
	names_by_profile: dict[str, dict[str, str]] = {profile: {} for profile in PROFILES}
	for index, raw in enumerate(entries):
		skill = load_entry(raw, index, repo_root)
		if skill.skill_path in seen_paths:
			raise BuildError(f"{manifest_path}: duplicate skill_path {skill.skill_path!r}")
		seen_paths.add(skill.skill_path)
		for profile in skill.mcp.profiles:
			other = names_by_profile[profile].get(skill.name)
			if other is not None:
				raise BuildError(
					f"{manifest_path}: skill name {skill.name!r} is served twice to the {profile} profile "
					f"({other!r} and {skill.skill_path!r})"
				)
			names_by_profile[profile][skill.name] = skill.skill_path
		skills.append(skill)
	return skills


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------


def encode_segment(segment: str) -> str:
	"""Percent-encode like JavaScript encodeURIComponent (skill-uri.ts)."""
	return quote(segment, safe="!'()*~")


def uri_join(prefix: str, path: str) -> str:
	if prefix.endswith("://"):
		return prefix + path
	return prefix.rstrip("/") + "/" + path


def resource_uri(uri_prefix: str, skill_path: str, relative_path: str) -> str:
	encoded_skill = "/".join(encode_segment(part) for part in skill_path.split("/"))
	encoded_path = "/".join(encode_segment(part) for part in relative_path.split("/"))
	return uri_join(uri_prefix, f"{encoded_skill}/{encoded_path}")


def copy_and_hash(source: Path, target: Path) -> tuple[str, int]:
	"""Copy source to target, then hash and count the written bytes in one pass."""
	target.parent.mkdir(parents=True, exist_ok=True)
	shutil.copyfile(source, target)
	digest = hashlib.sha256()
	size = 0
	with target.open("rb") as handle:
		for chunk in iter(lambda: handle.read(1024 * 1024), b""):
			digest.update(chunk)
			size += len(chunk)
	return digest.hexdigest(), size


def write_skill(skill: McpSkill, out_dir: Path, uri_prefix: str) -> dict[str, Any]:
	resources: list[dict[str, Any]] = []
	total = 0
	skill_root = out_dir.joinpath(*skill.skill_path.split("/"))
	for relative_path, source in skill.files.items():
		digest, size = copy_and_hash(source, skill_root.joinpath(*relative_path.split("/")))
		if size > MAX_RESOURCE_BYTES:
			raise BuildError(f"{skill.skill_path}/{relative_path}: file exceeds {MAX_RESOURCE_BYTES} bytes")
		total += size
		if total > MAX_SKILL_BYTES:
			raise BuildError(f"{skill.skill_path}: skill exceeds {MAX_SKILL_BYTES} bytes")
		resources.append(
			{
				"uri": resource_uri(uri_prefix, skill.skill_path, relative_path),
				"digest": f"sha256:{digest}",
				"size": size,
			}
		)
	return {
		"uri": resource_uri(uri_prefix, skill.skill_path, SKILL_MD),
		"frontmatter": skill.frontmatter,
		"resources": resources,
		"mcp": skill.mcp.to_json(),
	}


OS_ROOT_SYMLINKS = frozenset({Path("/tmp"), Path("/var"), Path("/etc")})


def reject_symlinks(path: Path, label: str) -> None:
	"""Reject a symlinked path or parent so resolve() and rmtree() cannot be redirected."""
	path = path.absolute()
	for candidate in (path, *path.parents):
		if candidate not in OS_ROOT_SYMLINKS and candidate.is_symlink():
			raise BuildError(f"{label} must not be or be inside a symlink: {candidate}")


def check_snapshot_limits(entries: list[dict[str, Any]]) -> None:
	if len(entries) > MAX_SKILLS:
		raise BuildError(f"{len(entries)} skills exceed the limit of {MAX_SKILLS}")
	resources = [resource for entry in entries for resource in entry["resources"]]
	if len(resources) > MAX_RESOURCES:
		raise BuildError(f"{len(resources)} resources exceed the limit of {MAX_RESOURCES}")
	total = sum(resource["size"] for resource in resources)
	if total > MAX_SNAPSHOT_BYTES:
		raise BuildError(f"snapshot of {total} bytes exceeds the limit of {MAX_SNAPSHOT_BYTES}")


def check_out_dir(out_dir: Path, repo_root: Path, manifest_path: Path) -> None:
	protected = [repo_root, manifest_path.parent]
	for path in protected:
		if out_dir == path or out_dir in path.parents:
			raise BuildError(f"refusing to replace {out_dir}: it contains {path}")


def build_distribution(
	manifest_path: Path,
	out_dir: Path,
	uri_prefix: str = "skill://",
	repo_root: Path | None = None,
) -> list[dict[str, Any]]:
	if uri_prefix != URI_PREFIX:
		raise BuildError(f"uri_prefix must be {URI_PREFIX!r} (hf-mcp-server maps it onto the output root)")
	reject_symlinks(manifest_path, "manifest")
	reject_symlinks(out_dir, "out_dir")
	manifest_path = manifest_path.resolve()
	repo_root = (repo_root or manifest_path.parent.parent).resolve()
	out_dir = out_dir.resolve()
	check_out_dir(out_dir, repo_root, manifest_path)

	skills = load_manifest(manifest_path, repo_root)
	if len(skills) > MAX_SKILLS:
		raise BuildError(f"{len(skills)} skills exceed the limit of {MAX_SKILLS}")

	if out_dir.exists():
		shutil.rmtree(out_dir)
	out_dir.mkdir(parents=True)

	generated_at = utc_now()
	entries = sorted((write_skill(skill, out_dir, uri_prefix) for skill in skills), key=lambda entry: entry["uri"])
	check_snapshot_limits(entries)
	catalog = json_text({"skills": entries})
	if len(catalog.encode("utf-8")) > MAX_MANIFEST_BYTES:
		raise BuildError(f"skills.json exceeds {MAX_MANIFEST_BYTES} bytes")
	(out_dir / "skills.json").write_text(catalog, encoding="utf-8")
	write_json(
		out_dir / "manifest.json",
		{
			"schema_version": SCHEMA_VERSION,
			"generated_at": generated_at,
			"source_repo": SOURCE_REPO,
			"skill_count": len(entries),
			"uri_prefix": uri_prefix,
			"artifacts": {"skills_catalog": "skills.json"},
		},
	)
	(out_dir / "_SUCCESS").write_text(generated_at + "\n", encoding="utf-8")
	return entries


def json_text(value: dict[str, Any]) -> str:
	return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def write_json(path: Path, value: dict[str, Any]) -> None:
	path.write_text(json_text(value), encoding="utf-8")


def parse_args() -> argparse.Namespace:
	parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	parser.add_argument("--manifest", type=Path, default=Path("mcp-skills/manifest.yaml"), help="MCP skills manifest")
	parser.add_argument("--out-dir", type=Path, required=True, help="distribution output directory (replaced)")
	parser.add_argument("--uri-prefix", default=URI_PREFIX, help="URI prefix; must be skill:// (kept for CLI parity)")
	parser.add_argument(
		"--repo-root",
		type=Path,
		default=None,
		help="root that manifest source/include paths are relative to (default: manifest's grandparent)",
	)
	return parser.parse_args()


def main() -> None:
	args = parse_args()
	try:
		entries = build_distribution(args.manifest, args.out_dir, args.uri_prefix, args.repo_root)
	except BuildError as exc:
		raise SystemExit(f"error: {exc}") from None
	resources = sum(len(entry["resources"]) for entry in entries)
	print(f"Built {len(entries)} MCP skills ({resources} resources) into {args.out_dir}")


if __name__ == "__main__":
	main()
