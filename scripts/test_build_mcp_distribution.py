#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml==6.0.3"]
# ///
"""Tests for scripts/build_mcp_distribution.py (curated SEP-2640 MCP skills)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock
from urllib.parse import unquote

import yaml

SCRIPT_PATH = Path(__file__).with_name("build_mcp_distribution.py")
REPO_ROOT = Path(__file__).resolve().parent.parent
LIVE_MANIFEST = REPO_ROOT / "mcp-skills" / "manifest.yaml"
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


def load_builder() -> ModuleType:
	spec = importlib.util.spec_from_file_location("build_mcp_distribution", SCRIPT_PATH)
	if spec is None or spec.loader is None:
		raise RuntimeError(f"could not load {SCRIPT_PATH}")
	module = importlib.util.module_from_spec(spec)
	sys.modules[spec.name] = module
	spec.loader.exec_module(module)
	return module


builder = load_builder()


def write_skill(skill_dir: Path, name: str | None = None, description: str = "Test skill", extra: str = "") -> None:
	skill_dir.mkdir(parents=True, exist_ok=True)
	(skill_dir / "SKILL.md").write_text(
		f"---\nname: {name or skill_dir.name}\ndescription: \"{description}\"\n{extra}---\n\n# Test\n",
		encoding="utf-8",
	)


def entry(
	skill_path: str,
	profiles: list[str],
	*,
	source: str | None = None,
	include: list[dict[str, str]] | None = None,
	capabilities: list[str] | None = None,
	tools: list[str] | None = None,
) -> dict[str, Any]:
	value: dict[str, Any] = {
		"skill_path": skill_path,
		"source": source or f"mcp-skills/{skill_path}",
		"mcp": {"profiles": profiles},
	}
	if include is not None:
		value["include"] = include
	if capabilities is not None:
		value["mcp"]["requiresCapabilities"] = capabilities
	if tools is not None:
		value["mcp"]["requiresTools"] = tools
	return value


class Fixture:
	"""A throwaway repository root with an mcp-skills/ manifest."""

	def __init__(self, root: Path) -> None:
		self.root = root
		self.skills_dir = root / "mcp-skills"
		self.skills_dir.mkdir()
		self.manifest = self.skills_dir / "manifest.yaml"
		self.out = root / "out"

	def skill(self, skill_path: str, **kwargs: Any) -> Path:
		skill_dir = self.skills_dir / skill_path
		write_skill(skill_dir, **kwargs)
		return skill_dir

	def write_manifest(self, entries: list[dict[str, Any]], schema_version: int = 1) -> None:
		self.manifest.write_text(
			yaml.safe_dump({"schema_version": schema_version, "skills": entries}, sort_keys=False),
			encoding="utf-8",
		)

	def build(self) -> list[dict[str, Any]]:
		return builder.build_distribution(self.manifest, self.out, "skill://", repo_root=self.root)


class FixtureTestCase(unittest.TestCase):
	def setUp(self) -> None:
		self._temp = tempfile.TemporaryDirectory()
		self.fx = Fixture(Path(self._temp.name).resolve())

	def tearDown(self) -> None:
		self._temp.cleanup()

	def assertBuildFails(self, pattern: str) -> None:
		with self.assertRaisesRegex(builder.BuildError, pattern):
			self.fx.build()


class EndToEndTest(FixtureTestCase):
	def test_builds_legacy_ptc_and_shared_skills_with_includes(self) -> None:
		fx = self.fx
		legacy = fx.skill("legacy/alpha", description="Alpha for legacy")
		(legacy / "scripts").mkdir()
		(legacy / "scripts" / "run.py").write_text("print('hi')\r\n", encoding="utf-8", newline="")
		(legacy / "node_modules").mkdir()
		(legacy / "node_modules" / "ignored.js").write_text("ignored", encoding="utf-8")
		(legacy / "__pycache__").mkdir()
		(legacy / "__pycache__" / "x.pyc").write_bytes(b"\x00")
		(legacy / ".DS_Store").write_bytes(b"ignored")
		fx.skill("ptc/alpha", description="Alpha for PTC")
		fx.skill(
			"shared/beta",
			description="Beta for everyone",
			extra='license: Apache-2.0\nmetadata:\n  owner: "hub"\n',
		)

		common = fx.skills_dir / "_common"
		(common / "refs").mkdir(parents=True)
		(common / "refs" / "guide.md").write_text("# Guide\nCafé 🤗\n", encoding="utf-8")
		(common / "bundle" / "nested").mkdir(parents=True)
		(common / "bundle" / "a.json").write_text('{"a": 1}\n', encoding="utf-8")
		binary = b"\x00\xff\r\nraw"
		(common / "bundle" / "nested" / "raw data.bin").write_bytes(binary)

		fx.write_manifest(
			[
				entry(
					"legacy/alpha",
					["legacy"],
					include=[{"from": "mcp-skills/_common/refs/guide.md", "to": "references/guide.md"}],
					capabilities=["canCreateRepos", "canWriteFiles"],
					tools=["create_repo", "hf_fs_write"],
				),
				entry(
					"ptc/alpha",
					["ptc"],
					include=[
						{"from": "mcp-skills/_common/refs/guide.md", "to": "references/guide.md"},
						{"from": "mcp-skills/_common/bundle", "to": "assets"},
					],
					capabilities=["canManageJobsAndSandboxes"],
					tools=["hf_job_run", "hf_job_logs"],
				),
				entry("shared/beta", ["ptc", "legacy"], tools=["hf_whoami"]),
			]
		)

		returned = fx.build()

		payload = json.loads((fx.out / "skills.json").read_text(encoding="utf-8"))
		self.assertEqual(payload["skills"], returned)
		uris = [skill["uri"] for skill in payload["skills"]]
		self.assertEqual(
			uris,
			["skill://legacy/alpha/SKILL.md", "skill://ptc/alpha/SKILL.md", "skill://shared/beta/SKILL.md"],
		)
		entries = {skill["uri"].split("://", 1)[1].rsplit("/", 1)[0]: skill for skill in payload["skills"]}

		expected_files = {
			"legacy/alpha": {"SKILL.md", "references/guide.md", "scripts/run.py"},
			"ptc/alpha": {"SKILL.md", "references/guide.md", "assets/a.json", "assets/nested/raw data.bin"},
			"shared/beta": {"SKILL.md"},
		}
		for skill_path, expected in expected_files.items():
			skill = entries[skill_path]
			self.assertEqual(set(skill), {"uri", "frontmatter", "resources", "mcp"})
			self.assertEqual(skill["frontmatter"]["name"], skill_path.rsplit("/", 1)[1])
			prefix = f"skill://{skill_path}/"
			paths = set()
			for resource in skill["resources"]:
				self.assertEqual(set(resource), {"uri", "digest", "size"})
				self.assertTrue(resource["uri"].startswith(prefix))
				self.assertRegex(resource["digest"], DIGEST_RE)
				self.assertIs(type(resource["size"]), int)
				relative = unquote(resource["uri"][len(prefix) :])
				paths.add(relative)
				published = fx.out / skill_path / relative
				data = published.read_bytes()
				self.assertEqual(resource["digest"], "sha256:" + hashlib.sha256(data).hexdigest())
				self.assertEqual(resource["size"], len(data))
			self.assertEqual(paths, expected)
			published_files = {
				path.relative_to(fx.out / skill_path).as_posix()
				for path in (fx.out / skill_path).rglob("*")
				if path.is_file()
			}
			self.assertEqual(published_files, expected)

		raw = next(r for r in entries["ptc/alpha"]["resources"] if r["uri"].endswith("raw%20data.bin"))
		self.assertEqual(raw["uri"], "skill://ptc/alpha/assets/nested/raw%20data.bin")
		self.assertEqual(raw["digest"], "sha256:" + hashlib.sha256(binary).hexdigest())
		self.assertEqual(
			(fx.out / "legacy/alpha/scripts/run.py").read_bytes(), b"print('hi')\r\n", "bytes copied verbatim"
		)

		self.assertEqual(
			entries["legacy/alpha"]["mcp"],
			{
				"profiles": ["legacy"],
				"requiresCapabilities": ["canCreateRepos", "canWriteFiles"],
				"requiresTools": ["create_repo", "hf_fs_write"],
			},
		)
		self.assertEqual(
			entries["shared/beta"]["mcp"],
			{"profiles": ["legacy", "ptc"], "requiresCapabilities": [], "requiresTools": ["hf_whoami"]},
		)
		self.assertEqual(
			entries["shared/beta"]["frontmatter"],
			{"name": "beta", "description": "Beta for everyone", "license": "Apache-2.0", "metadata": {"owner": "hub"}},
		)

		manifest = json.loads((fx.out / "manifest.json").read_text(encoding="utf-8"))
		self.assertEqual(manifest["schema_version"], 1)
		self.assertEqual(manifest["source_repo"], "huggingface/skills")
		self.assertEqual(manifest["skill_count"], 3)
		self.assertEqual(manifest["uri_prefix"], "skill://")
		self.assertEqual(manifest["artifacts"], {"skills_catalog": "skills.json"})
		self.assertRegex(manifest["generated_at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
		self.assertEqual((fx.out / "_SUCCESS").read_text(encoding="utf-8"), manifest["generated_at"] + "\n")

	def test_rebuild_replaces_stale_output(self) -> None:
		self.fx.skill("legacy/alpha")
		self.fx.write_manifest([entry("legacy/alpha", ["legacy"])])
		self.fx.out.mkdir()
		(self.fx.out / "stale.txt").write_text("old", encoding="utf-8")
		self.fx.build()
		self.assertFalse((self.fx.out / "stale.txt").exists())

	def test_refuses_to_replace_repo_root(self) -> None:
		self.fx.skill("legacy/alpha")
		self.fx.write_manifest([entry("legacy/alpha", ["legacy"])])
		with self.assertRaisesRegex(builder.BuildError, "refusing to replace"):
			builder.build_distribution(self.fx.manifest, self.fx.root, "skill://", repo_root=self.fx.root)
		self.assertTrue(self.fx.manifest.exists())

	def test_uri_encoding_matches_encode_uri_component(self) -> None:
		self.assertEqual(
			builder.resource_uri("skill://", "legacy/alpha", "a b/c#d!(e)*~'.md"),
			"skill://legacy/alpha/a%20b/c%23d!(e)*~'.md",
		)


class ProfileValidationTest(FixtureTestCase):
	def test_rejects_prefix_profile_mismatch(self) -> None:
		cases = [
			("legacy/foo", ["ptc"], "start with 'ptc/'"),
			("ptc/foo", ["legacy"], "start with 'legacy/'"),
			("shared/foo", ["legacy"], "start with 'legacy/'"),
			("legacy/foo", ["legacy", "ptc"], "start with 'shared/'"),
		]
		for skill_path, profiles, message in cases:
			with self.subTest(skill_path=skill_path, profiles=profiles):
				self.fx.skill(skill_path, name="foo")
				self.fx.write_manifest([entry(skill_path, profiles)])
				self.assertBuildFails(re.escape(message))

	def test_rejects_unknown_or_duplicate_profiles(self) -> None:
		self.fx.skill("legacy/foo")
		for profiles, message in ((["cli"], "unknown profiles"), ([], "must not be empty"), (["legacy", "legacy"], "duplicates")):
			with self.subTest(profiles=profiles):
				self.fx.write_manifest([entry("legacy/foo", profiles)])
				self.assertBuildFails(message)

	def test_rejects_same_name_within_a_profile(self) -> None:
		self.fx.skill("shared/foo")
		self.fx.skill("legacy/foo")
		self.fx.write_manifest([entry("shared/foo", ["legacy", "ptc"]), entry("legacy/foo", ["legacy"])])
		self.assertBuildFails("served twice to the legacy profile")

	def test_allows_same_name_in_different_profiles(self) -> None:
		self.fx.skill("legacy/foo")
		self.fx.skill("ptc/foo")
		self.fx.write_manifest([entry("legacy/foo", ["legacy"]), entry("ptc/foo", ["ptc"])])
		self.assertEqual(len(self.fx.build()), 2)

	def test_rejects_duplicate_skill_path(self) -> None:
		self.fx.skill("legacy/foo")
		self.fx.write_manifest([entry("legacy/foo", ["legacy"]), entry("legacy/foo", ["legacy"])])
		self.assertBuildFails("duplicate skill_path")

	def test_rejects_unknown_capabilities(self) -> None:
		self.fx.skill("legacy/foo")
		for capabilities, message in (
			(["canDoAnything"], "unknown requiresCapabilities"),
			(["canWriteFiles", "canWriteFiles"], "duplicates"),
		):
			with self.subTest(capabilities=capabilities):
				self.fx.write_manifest([entry("legacy/foo", ["legacy"], capabilities=capabilities)])
				self.assertBuildFails(message)

	def test_rejects_unknown_or_wrong_profile_tools(self) -> None:
		self.fx.skill("legacy/foo")
		self.fx.skill("ptc/foo")
		self.fx.skill("shared/bar")
		cases = [
			(entry("legacy/foo", ["legacy"], tools=["hf_no_such_tool"]), "not legacy tools"),
			(entry("ptc/foo", ["ptc"], tools=["hf_jobs"]), "not ptc tools"),
			(entry("legacy/foo", ["legacy"], tools=["hf_job_run"]), "not legacy tools"),
			(entry("shared/bar", ["legacy", "ptc"], tools=["hf_sandbox_exec", "hf_jobs"]), "not ptc tools"),
			(entry("legacy/foo", ["legacy"], tools=[""]), "non-empty strings"),
		]
		for value, message in cases:
			with self.subTest(value=value):
				self.fx.write_manifest([value])
				self.assertBuildFails(message)

	def test_rejects_unknown_keys(self) -> None:
		self.fx.skill("legacy/foo")
		value = entry("legacy/foo", ["legacy"])
		value["mcp"]["requiredTools"] = ["hf_jobs"]
		self.fx.write_manifest([value])
		self.assertBuildFails("unknown keys")


class PathValidationTest(FixtureTestCase):
	def test_rejects_invalid_skill_paths(self) -> None:
		cases = [
			("foo", "<prefix>/<name>"),
			("legacy/../foo", "unsafe path segment"),
			("legacy//foo", "unsafe path segment"),
			("Legacy/foo", "reg-name"),
			("legacy/Foo", "invalid skill name"),
			("legacy/foo--bar", "invalid skill name"),
			("/legacy/foo", "absolute"),
		]
		for skill_path, message in cases:
			with self.subTest(skill_path=skill_path):
				self.fx.write_manifest([entry(skill_path, ["legacy"], source="mcp-skills/legacy/foo")])
				self.assertBuildFails(message)

	def test_rejects_source_name_mismatch(self) -> None:
		self.fx.skill("legacy/other", name="foo")
		self.fx.write_manifest([entry("legacy/foo", ["legacy"], source="mcp-skills/legacy/other")])
		self.assertBuildFails("source directory must be named 'foo'")

	def test_rejects_source_escape_and_symlinks(self) -> None:
		outside = self.fx.root.parent / f"{self.fx.root.name}-outside" / "foo"
		write_skill(outside)
		self.addCleanup(shutil.rmtree, outside.parent, True)
		self.fx.write_manifest([entry("legacy/foo", ["legacy"], source=f"../{outside.parent.name}/foo")])
		self.assertBuildFails("unsafe path segment")

		(self.fx.skills_dir / "legacy").mkdir()
		os.symlink(outside, self.fx.skills_dir / "legacy" / "foo")
		self.fx.write_manifest([entry("legacy/foo", ["legacy"])])
		self.assertBuildFails("symlinks are not allowed")

	def test_rejects_symlink_inside_source(self) -> None:
		skill_dir = self.fx.skill("legacy/foo")
		(skill_dir / "real.md").write_text("x", encoding="utf-8")
		os.symlink(skill_dir / "real.md", skill_dir / "link.md")
		self.fx.write_manifest([entry("legacy/foo", ["legacy"])])
		self.assertBuildFails("symlinks are not allowed")


class IncludeValidationTest(FixtureTestCase):
	def setUp(self) -> None:
		super().setUp()
		self.skill_dir = self.fx.skill("legacy/foo")
		(self.skill_dir / "references").mkdir()
		(self.skill_dir / "references" / "own.md").write_text("own", encoding="utf-8")
		self.common = self.fx.skills_dir / "_common"
		self.common.mkdir()
		(self.common / "a.md").write_text("a", encoding="utf-8")
		(self.common / "b.md").write_text("b", encoding="utf-8")
		(self.common / "dir").mkdir()
		(self.common / "dir" / "own.md").write_text("dir", encoding="utf-8")

	def build_with(self, include: list[dict[str, str]]) -> list[dict[str, Any]]:
		self.fx.write_manifest([entry("legacy/foo", ["legacy"], include=include)])
		return self.fx.build()

	def assertIncludeFails(self, include: list[dict[str, str]], message: str) -> None:
		self.fx.write_manifest([entry("legacy/foo", ["legacy"], include=include)])
		self.assertBuildFails(message)

	def test_rejects_collision_with_source_file(self) -> None:
		self.assertIncludeFails([{"from": "mcp-skills/_common/a.md", "to": "references/own.md"}], "collides")

	def test_rejects_collision_from_directory_include(self) -> None:
		self.assertIncludeFails([{"from": "mcp-skills/_common/dir", "to": "references"}], "collides")

	def test_rejects_collision_between_includes(self) -> None:
		self.assertIncludeFails(
			[
				{"from": "mcp-skills/_common/a.md", "to": "references/x.md"},
				{"from": "mcp-skills/_common/b.md", "to": "references/x.md"},
			],
			"collides",
		)

	def test_rejects_file_directory_collision(self) -> None:
		self.assertIncludeFails([{"from": "mcp-skills/_common/a.md", "to": "references"}], "collides")

	def test_rejects_replacing_skill_md(self) -> None:
		self.assertIncludeFails([{"from": "mcp-skills/_common/a.md", "to": "SKILL.md"}], "may not replace SKILL.md")

	def test_rejects_path_escape(self) -> None:
		self.assertIncludeFails([{"from": "../etc/passwd", "to": "references/x.md"}], "unsafe path segment")
		self.assertIncludeFails([{"from": "mcp-skills/_common/a.md", "to": "../x.md"}], "unsafe path segment")
		self.assertIncludeFails([{"from": "/etc/hostname", "to": "references/x.md"}], "absolute")
		self.assertIncludeFails([{"from": "mcp-skills/_common/missing.md", "to": "x.md"}], "does not exist")

	def test_rejects_symlinks(self) -> None:
		os.symlink(self.common / "a.md", self.common / "link.md")
		self.assertIncludeFails([{"from": "mcp-skills/_common/link.md", "to": "references/x.md"}], "symlinks")
		self.assertIncludeFails([{"from": "mcp-skills/_common", "to": "common"}], "symlinks")

	def test_valid_includes(self) -> None:
		entries = self.build_with(
			[
				{"from": "mcp-skills/_common/a.md", "to": "references/a.md"},
				{"from": "mcp-skills/_common/dir", "to": "extra"},
			]
		)
		uris = [resource["uri"] for resource in entries[0]["resources"]]
		self.assertEqual(
			uris,
			[
				"skill://legacy/foo/SKILL.md",
				"skill://legacy/foo/extra/own.md",
				"skill://legacy/foo/references/a.md",
				"skill://legacy/foo/references/own.md",
			],
		)


class FrontmatterValidationTest(FixtureTestCase):
	def build_skill_md(self, text: str) -> None:
		skill_dir = self.fx.skills_dir / "legacy" / "foo"
		skill_dir.mkdir(parents=True, exist_ok=True)
		(skill_dir / "SKILL.md").write_text(text, encoding="utf-8")
		self.fx.write_manifest([entry("legacy/foo", ["legacy"])])
		self.fx.build()

	def assertSkillMdFails(self, text: str, message: str) -> None:
		with self.assertRaisesRegex(builder.BuildError, message):
			self.build_skill_md(text)

	def test_rejects_name_mismatch(self) -> None:
		self.assertSkillMdFails("---\nname: bar\ndescription: x\n---\n", "must equal skill_path name")

	def test_rejects_missing_frontmatter(self) -> None:
		self.assertSkillMdFails("# no frontmatter\n", "must begin with YAML frontmatter")

	def test_rejects_block_scalars_and_multiline_values(self) -> None:
		self.assertSkillMdFails("---\nname: foo\ndescription: >-\n  folded\n  text\n---\n", "block scalars")
		self.assertSkillMdFails("---\nname: foo\ndescription: |\n  literal\n---\n", "block scalars")
		self.assertSkillMdFails("---\nname: foo\ndescription: plain\n  continued\n---\n", "multi-line")

	def test_rejects_yaml_version_ambiguity_and_non_strings(self) -> None:
		self.assertSkillMdFails("---\nname: foo\ndescription: x\nlicense: 0o17\n---\n", "not a string in YAML 1.2")
		self.assertSkillMdFails("---\nname: foo\ndescription: x\nversion: 1.0\n---\n", "not a string")
		self.assertSkillMdFails("---\nname: foo\ndescription: yes\n---\n", "must be a string")

	def test_rejects_duplicate_keys(self) -> None:
		self.assertSkillMdFails("---\nname: foo\ndescription: x\ndescription: y\n---\n", "duplicate frontmatter key")

	def test_rejects_invalid_field_values(self) -> None:
		self.assertSkillMdFails("---\nname: foo\ndescription: \"\"\n---\n", "description")
		long = "x" * 1025
		self.assertSkillMdFails(f"---\nname: foo\ndescription: {long}\n---\n", "description")
		self.assertSkillMdFails(
			"---\nname: foo\ndescription: x\nmetadata:\n  tags:\n    - one\n---\n", "metadata must map"
		)

	def test_accepts_quoted_values_and_crlf(self) -> None:
		self.build_skill_md('---\r\nname: foo\r\ndescription: "Use when: things happen"\r\nlicense: \'0o17\'\r\n---\r\nBody\r\n')
		payload = json.loads((self.fx.out / "skills.json").read_text(encoding="utf-8"))
		self.assertEqual(
			payload["skills"][0]["frontmatter"],
			{"name": "foo", "description": "Use when: things happen", "license": "0o17"},
		)


class LimitsTest(FixtureTestCase):
	def test_rejects_too_many_resources(self) -> None:
		skill_dir = self.fx.skill("legacy/foo")
		(skill_dir / "many").mkdir()
		for index in range(builder.MAX_SKILL_RESOURCES):
			(skill_dir / "many" / f"{index}.txt").write_text("x", encoding="utf-8")
		self.fx.write_manifest([entry("legacy/foo", ["legacy"])])
		self.assertBuildFails("exceed the limit of 512")

	def test_rejects_too_many_bytes(self) -> None:
		skill_dir = self.fx.skill("legacy/foo")
		(skill_dir / "big.bin").write_bytes(b"\x00" * 64)
		self.fx.write_manifest([entry("legacy/foo", ["legacy"])])
		with mock.patch.object(builder, "MAX_SKILL_BYTES", 64):
			self.assertBuildFails("exceeds 64 bytes")


class SnapshotLimitsTest(FixtureTestCase):
	def setUp(self) -> None:
		super().setUp()
		for name in ("one", "two"):
			skill_dir = self.fx.skill(f"legacy/{name}")
			(skill_dir / "data.bin").write_bytes(b"\x00" * 40)
		self.fx.write_manifest([entry("legacy/one", ["legacy"]), entry("legacy/two", ["legacy"])])

	def assertLimitFails(self, constant: str, value: int, message: str) -> None:
		with mock.patch.object(builder, constant, value):
			self.assertBuildFails(message)
		self.assertFalse((self.fx.out / "_SUCCESS").exists())

	def test_rejects_oversized_resource(self) -> None:
		self.assertLimitFails("MAX_RESOURCE_BYTES", 39, "file exceeds 39 bytes")

	def test_rejects_oversized_snapshot(self) -> None:
		total = sum(len(p.read_bytes()) for p in self.fx.skills_dir.rglob("*") if p.is_file() and p.name != "manifest.yaml")
		self.assertLimitFails("MAX_SNAPSHOT_BYTES", total - 1, "snapshot of")

	def test_rejects_too_many_skills_resources_or_catalog_bytes(self) -> None:
		self.assertLimitFails("MAX_SKILLS", 1, "skills exceed the limit of 1")
		self.assertLimitFails("MAX_RESOURCES", 3, "resources exceed the limit of 3")
		self.assertLimitFails("MAX_MANIFEST_BYTES", 100, "skills.json exceeds 100 bytes")


class OutputSafetyTest(FixtureTestCase):
	def setUp(self) -> None:
		super().setUp()
		self.fx.skill("legacy/alpha")
		self.fx.write_manifest([entry("legacy/alpha", ["legacy"])])
		self.target = self.fx.root / "precious"
		self.target.mkdir()
		(self.target / "keep.txt").write_text("keep", encoding="utf-8")

	def test_rejects_non_skill_uri_prefix(self) -> None:
		for prefix in ("skill://subpath/", "https://example.com/", "skill:/"):
			with self.subTest(prefix=prefix), self.assertRaisesRegex(builder.BuildError, "uri_prefix must be"):
				builder.build_distribution(self.fx.manifest, self.fx.out, prefix, repo_root=self.fx.root)

	def test_rejects_symlinked_out_dir_or_parent(self) -> None:
		link = self.fx.root / "link"
		os.symlink(self.target, link)
		for out_dir in (link, link / "dist"):
			with self.subTest(out_dir=out_dir), self.assertRaisesRegex(builder.BuildError, "symlink"):
				builder.build_distribution(self.fx.manifest, out_dir, "skill://", repo_root=self.fx.root)
		self.assertEqual((self.target / "keep.txt").read_text(encoding="utf-8"), "keep")

	def test_rejects_symlinked_manifest(self) -> None:
		link = self.fx.root / "manifest-link.yaml"
		os.symlink(self.fx.manifest, link)
		with self.assertRaisesRegex(builder.BuildError, "symlink"):
			builder.build_distribution(link, self.fx.out, "skill://", repo_root=self.fx.root)


class LiveManifestTest(unittest.TestCase):
	"""The committed mcp-skills/manifest.yaml must build cleanly and self-verify."""

	def test_committed_manifest_builds(self) -> None:
		with tempfile.TemporaryDirectory() as temp_dir:
			out = Path(temp_dir).resolve() / "dist"
			entries = builder.build_distribution(LIVE_MANIFEST, out, "skill://", repo_root=REPO_ROOT)
			manifest = yaml.safe_load(LIVE_MANIFEST.read_text(encoding="utf-8"))
			self.assertEqual(len(entries), len(manifest["skills"]))
			self.assertEqual([e["uri"] for e in entries], sorted(e["uri"] for e in entries))

			by_path = {item["skill_path"]: item for item in manifest["skills"]}
			listed_files: set[Path] = set()
			for skill in entries:
				skill_path = skill["uri"][len("skill://") : -len("/SKILL.md")]
				source = by_path[skill_path]
				self.assertEqual(skill["frontmatter"]["name"], skill_path.rsplit("/", 1)[1])
				self.assertEqual(skill["mcp"]["profiles"], [p for p in ("legacy", "ptc") if p in source["mcp"]["profiles"]])
				self.assertEqual(skill["mcp"]["requiresCapabilities"], source["mcp"].get("requiresCapabilities", []))
				self.assertEqual(skill["mcp"]["requiresTools"], source["mcp"].get("requiresTools", []))
				self.assertLessEqual(len(skill["resources"]), builder.MAX_SKILL_RESOURCES)
				self.assertLessEqual(sum(r["size"] for r in skill["resources"]), builder.MAX_SKILL_BYTES)
				for resource in skill["resources"]:
					published = out / unquote(resource["uri"][len("skill://") :])
					data = published.read_bytes()
					self.assertEqual(resource["digest"], "sha256:" + hashlib.sha256(data).hexdigest(), resource["uri"])
					self.assertEqual(resource["size"], len(data), resource["uri"])
					listed_files.add(published)
				skill_md = out / skill_path / "SKILL.md"
				self.assertEqual(builder.parse_skill_md(skill_md), skill["frontmatter"])

			published_files = {
				path for path in out.rglob("*") if path.is_file() and path.parent != out
			}
			self.assertEqual(published_files, listed_files, "every published file must be in skills.json")

	def test_committed_skills_follow_mcp_rules(self) -> None:
		forbidden = [
			"hf auth login",
			"huggingface-cli login",
			"which hf",
			"~/.cache/huggingface/token",
			"curl https://huggingface.co/api",
		]
		for path in sorted((REPO_ROOT / "mcp-skills").rglob("*.md")):
			paragraphs = re.split(r"\n\s*\n", path.read_text(encoding="utf-8"))
			for paragraph in paragraphs:
				flat = " ".join(paragraph.split())
				for phrase in forbidden:
					if phrase in flat:
						# Mentions are allowed only as explicit prohibitions.
						self.assertRegex(flat.lower(), r"\bnever\b|\bdo not\b", f"{path}: {flat}")


if __name__ == "__main__":
	unittest.main()
