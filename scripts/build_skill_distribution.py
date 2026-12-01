#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml==6.0.3"]
# ///
"""Build static skills distribution artifacts.

Single-file skills are emitted as ``<out>/<name>/SKILL.md`` for easy audit.
Multi-file skills are emitted as ``<out>/<name>.tar.gz`` archives to keep the
skill package atomic for legacy consumers. ``index.json`` retains the legacy
archive-oriented format.

``skills.json`` contains the current SEP-2640 skill-entry shape. Each entry has
the URI of its ``SKILL.md``, its complete parsed frontmatter, and a ``resources``
manifest containing the URI, raw-byte SHA-256 digest, and byte size of every file
in the published skill directory. All selected skill files are emitted under
``<out>/<name>/``; the bucket sync workflow publishes that expanded tree and its
manifest together.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import shutil
import tarfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import yaml

FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", re.DOTALL)
SKILL_NAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")
IGNORE_DIRS = {"node_modules"}
IGNORE_FILES = {".DS_Store"}
SOURCE_REPO = "huggingface/skills"
ARCHIVE_MEDIA_TYPE = "application/gzip"
SKILL_MD_MEDIA_TYPE = "application/agent-skills+md"
SKILL_ARCHIVE_MEDIA_TYPE = "application/agent-skills+gzip"
DEFAULT_CATALOG_BASE_URL = "https://huggingface.co/buckets/huggingface/skills/resolve/distribution/latest"
ARD_CONTEXT_URL = "https://agenticresourcediscovery.org/context/v1"
HOST_DID = "did:web:huggingface.co"


@dataclass(frozen=True)
class Skill:
	name: str
	description: str
	frontmatter: dict[str, Any]
	dir: Path
	files: list[Path]


def utc_now() -> str:
	return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_skill_md(path: Path) -> dict[str, Any]:
	text = path.read_text(encoding="utf-8")
	match = FRONTMATTER_RE.match(text)
	if not match:
		raise ValueError(f"{path} must start with YAML frontmatter")
	meta = yaml.safe_load(match.group(1)) or {}
	if not isinstance(meta, dict):
		raise ValueError(f"{path} frontmatter must be a mapping")
	return meta


def validate_skill_name(name: str, skill_dir: Path) -> None:
	if not SKILL_NAME_RE.fullmatch(name) or "--" in name:
		raise ValueError(f"{skill_dir}: invalid skill name {name!r}")
	if name != skill_dir.name:
		raise ValueError(f"{skill_dir}: SKILL.md name {name!r} must match directory name")


def validate_frontmatter(meta: dict[str, Any], skill_md: Path) -> None:
	description = meta.get("description")
	if not isinstance(description, str) or not 1 <= len(description) <= 1024:
		raise ValueError(f"{skill_md}: description must contain 1-1024 characters")
	license_value = meta.get("license")
	if license_value is not None and not isinstance(license_value, str):
		raise ValueError(f"{skill_md}: license must be a string")
	compatibility = meta.get("compatibility")
	if compatibility is not None and (
		not isinstance(compatibility, str) or not 1 <= len(compatibility) <= 500
	):
		raise ValueError(f"{skill_md}: compatibility must contain 1-500 characters")
	metadata = meta.get("metadata")
	if metadata is not None and (
		not isinstance(metadata, dict)
		or any(not isinstance(key, str) or not isinstance(value, str) for key, value in metadata.items())
	):
		raise ValueError(f"{skill_md}: metadata must map string keys to string values")
	allowed_tools = meta.get("allowed-tools")
	if allowed_tools is not None and not isinstance(allowed_tools, str):
		raise ValueError(f"{skill_md}: allowed-tools must be a string")


def rel_archive_path(skill_dir: Path, path: Path) -> str:
	rel = path.relative_to(skill_dir).as_posix()
	if rel.startswith("/") or ".." in rel.split("/"):
		raise ValueError(f"{path}: unsafe archive path {rel!r}")
	return rel


def discover_files(skill_dir: Path) -> list[Path]:
	files: list[Path] = []
	for path in sorted(skill_dir.rglob("*")):
		rel_parts = path.relative_to(skill_dir).parts
		if any(part in IGNORE_DIRS for part in rel_parts):
			continue
		if path.name in IGNORE_FILES:
			continue
		if path.is_symlink():
			continue
		if path.is_file():
			rel_archive_path(skill_dir, path)
			files.append(path)
	return files


def load_skills(skills_dir: Path) -> list[Skill]:
	skills: list[Skill] = []
	for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
		meta = parse_skill_md(skill_md)
		name = meta.get("name")
		description = meta.get("description")
		if not isinstance(name, str) or not name:
			raise ValueError(f"{skill_md}: missing required name")
		if not isinstance(description, str) or not description.strip():
			raise ValueError(f"{skill_md}: missing required description")
		validate_skill_name(name, skill_md.parent)
		validate_frontmatter(meta, skill_md)
		files = discover_files(skill_md.parent)
		if skill_md not in files:
			raise ValueError(f"{skill_md}: SKILL.md was not included in discovered files")
		skills.append(
			Skill(
				name=name,
				description=description.strip(),
				frontmatter=meta,
				dir=skill_md.parent,
				files=files,
			)
		)
	return skills


def sha256_and_size(path: Path) -> tuple[str, int]:
	"""Hash and count the same raw bytes in a single streaming pass."""
	h = hashlib.sha256()
	size = 0
	with path.open("rb") as handle:
		for chunk in iter(lambda: handle.read(1024 * 1024), b""):
			h.update(chunk)
			size += len(chunk)
	return h.hexdigest(), size


def sha256_hex(path: Path) -> str:
	return sha256_and_size(path)[0]


def write_skill_md(skill: Skill, out_dir: Path) -> Path:
	target_dir = out_dir / skill.name
	target_dir.mkdir(parents=True, exist_ok=True)
	target = target_dir / "SKILL.md"
	shutil.copyfile(skill.dir / "SKILL.md", target)
	return target


def tar_info(name: str, data: bytes, mode: int) -> tarfile.TarInfo:
	info = tarfile.TarInfo(name)
	info.size = len(data)
	info.mtime = 0
	info.mode = mode
	info.uid = 0
	info.gid = 0
	info.uname = ""
	info.gname = ""
	return info


def write_archive(skill: Skill, out_dir: Path) -> Path:
	target = out_dir / f"{skill.name}.tar.gz"
	with target.open("wb") as raw:
		with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
			with tarfile.open(fileobj=gz, mode="w") as tar:
				for path in skill.files:
					rel = rel_archive_path(skill.dir, path)
					data = path.read_bytes()
					tar.addfile(
						tar_info(rel, data, path.stat().st_mode & 0o777),
						fileobj=io.BytesIO(data),
					)
	return target


def uri_join(prefix: str, path: str) -> str:
	if prefix.endswith("://"):
		return prefix + path
	return prefix.rstrip("/") + "/" + path


def resource_uri(uri_prefix: str, skill_name: str, relative_path: str) -> str:
	encoded_path = "/".join(quote(part, safe="") for part in relative_path.split("/"))
	return uri_join(uri_prefix, f"{quote(skill_name, safe='')}/{encoded_path}")


def write_skill_files(skill: Skill, out_dir: Path, uri_prefix: str) -> dict[str, Any]:
	resources = []
	for path in skill.files:
		relative_path = rel_archive_path(skill.dir, path)
		target = out_dir / skill.name / relative_path
		target.parent.mkdir(parents=True, exist_ok=True)
		shutil.copy2(path, target)
		digest, size = sha256_and_size(target)
		resources.append(
			{
				"uri": resource_uri(uri_prefix, skill.name, relative_path),
				"digest": f"sha256:{digest}",
				"size": size,
			}
		)

	skill_uri = resource_uri(uri_prefix, skill.name, "SKILL.md")
	if not any(resource["uri"] == skill_uri for resource in resources):
		raise ValueError(f"{skill.dir}: resource manifest does not include SKILL.md")

	return {
		"uri": skill_uri,
		"frontmatter": skill.frontmatter,
		"resources": resources,
	}


def build_representative_queries(skill: Skill) -> list[str]:
	human_name = skill.name.replace("-", " ")
	first_sentence = skill.description.split(". ")[0].strip().rstrip(".")
	queries = [f"Use the {skill.name} skill"]
	if first_sentence and len(first_sentence) <= 140:
		queries.append(first_sentence)
	else:
		queries.append(f"Help with {human_name}")
	return queries


def resolve_catalog_base_url(uri_prefix: str, catalog_base_url: str | None) -> str:
	if catalog_base_url:
		return catalog_base_url
	if uri_prefix.startswith(("http://", "https://")):
		return uri_prefix
	return DEFAULT_CATALOG_BASE_URL


def build_distribution(
	skills_dir: Path,
	out_dir: Path,
	uri_prefix: str,
	catalog_base_url: str | None = None,
) -> None:
	if out_dir.exists():
		shutil.rmtree(out_dir)
	out_dir.mkdir(parents=True)

	skills = load_skills(skills_dir)
	generated_at = utc_now()
	effective_catalog_base = resolve_catalog_base_url(uri_prefix, catalog_base_url)
	index_entries: list[dict[str, Any]] = []
	skill_entries: list[dict[str, Any]] = []
	catalog_entries: list[dict[str, Any]] = []
	ard_entries: list[dict[str, Any]] = []

	for skill in skills:
		skill_entries.append(write_skill_files(skill, out_dir, uri_prefix))
		if len(skill.files) == 1 and skill.files[0].name == "SKILL.md":
			skill_md_path = write_skill_md(skill, out_dir)
			rel_artifact = f"{skill.name}/SKILL.md"
			skill_md_url = uri_join(uri_prefix, rel_artifact)
			skill_md_digest = f"sha256:{sha256_hex(skill_md_path)}"

			index_entries.append(
				{
					"url": skill_md_url,
					"digest": skill_md_digest,
					"frontmatter": skill.frontmatter,
				}
			)
			catalog_url = uri_join(effective_catalog_base, rel_artifact)
			catalog_media_type = SKILL_MD_MEDIA_TYPE
			catalog_digest = skill_md_digest
			catalog_path = f"skills/{skill.name}/SKILL.md"
		else:
			archive_path = write_archive(skill, out_dir)
			rel_artifact = f"{skill.name}.tar.gz"
			archive_url = uri_join(uri_prefix, rel_artifact)
			archive_digest = f"sha256:{sha256_hex(archive_path)}"

			index_entries.append(
				{
					"frontmatter": skill.frontmatter,
					"archives": [
						{
							"url": archive_url,
							"mimeType": ARCHIVE_MEDIA_TYPE,
							"digest": archive_digest,
						}
					],
				}
			)
			catalog_url = uri_join(effective_catalog_base, rel_artifact)
			catalog_media_type = SKILL_ARCHIVE_MEDIA_TYPE
			catalog_digest = archive_digest
			catalog_path = f"skills/{skill.name}.tar.gz"

		base_entry: dict[str, Any] = {
			"identifier": f"urn:air:huggingface.co:skills/{skill.name}:skill",
			"displayName": skill.name,
			"type": catalog_media_type,
			"url": catalog_url,
			"digest": catalog_digest,
			"description": skill.description,
			"tags": ["huggingface", "skill"],
			"capabilities": [skill.name],
			"updatedAt": generated_at,
			"metadata": {
				"source": SOURCE_REPO,
				"path": catalog_path,
			},
		}
		catalog_entries.append(dict(base_entry))
		ard_entries.append(
			{
				**base_entry,
				"representativeQueries": build_representative_queries(skill),
			}
		)

	write_json(out_dir / "index.json", {"skills": index_entries})
	write_json(out_dir / "skills.json", {"skills": skill_entries})
	write_json(
		out_dir / "ai-catalog.json",
		{
			"specVersion": "1.0",
			"host": {
				"displayName": "Hugging Face Skills",
				"identifier": HOST_DID,
				"documentationUrl": f"https://github.com/{SOURCE_REPO}",
				"logoUrl": "https://huggingface.co/favicon.ico",
			},
			"entries": catalog_entries,
		},
	)
	write_json(
		out_dir / "ard.json",
		{
			"@context": ARD_CONTEXT_URL,
			"entries": ard_entries,
		},
	)
	write_json(
		out_dir / "manifest.json",
		{
			"schema_version": 1,
			"generated_at": generated_at,
			"source_repo": SOURCE_REPO,
			"skill_count": len(skills),
			"uri_prefix": uri_prefix,
			"artifacts": {
				"skills_index": "index.json",
				"skills_catalog": "skills.json",
				"ai_catalog": "ai-catalog.json",
				"ard": "ard.json",
			},
		},
	)
	(out_dir / "_SUCCESS").write_text(generated_at + "\n", encoding="utf-8")


def write_json(path: Path, value: dict[str, Any]) -> None:
	path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_args() -> argparse.Namespace:
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--skills-dir", type=Path, default=Path("skills"), help="directory containing skill subdirectories")
	parser.add_argument("--out-dir", type=Path, required=True, help="distribution output directory")
	parser.add_argument("--uri-prefix", default="skill://", help="URI prefix used in generated indexes")
	parser.add_argument(
		"--catalog-base-url",
		default=None,
		help="HTTPS base URL used for ai-catalog.json and ard.json entries (defaults to --uri-prefix if http(s), else HF bucket URL)",
	)
	return parser.parse_args()


def main() -> None:
	args = parse_args()
	build_distribution(
		args.skills_dir.resolve(),
		args.out_dir.resolve(),
		args.uri_prefix,
		catalog_base_url=args.catalog_base_url,
	)


if __name__ == "__main__":
	main()
