#!/usr/bin/env python3
"""Metadata path & role checker for exercises/practice/spiral-matrix (R63-T008).

Parses `.meta/config.json` directly (`files.solution`, `files.test`, `files.example`,
and optional `files.editor`) rather than searching filenames heuristically. Resolves
every declared relative path strictly inside the exercise directory, rejects parent
traversal (`..`), absolute paths, and symlink escapes, and verifies that each target
file exists on disk.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import sys
from typing import Any

REQUIRED_ROLES = ("solution", "test", "example")
OPTIONAL_ROLES = ("editor",)
ALL_CHECKED_ROLES = REQUIRED_ROLES + OPTIONAL_ROLES


class MetadataValidationError(ValueError):
    """Structured error raised when exercise metadata fails validation."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        role: str | None = None,
        declared_path: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.role = role
        self.declared_path = declared_path

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "role": self.role,
            "declared_path": self.declared_path,
            "message": self.message,
        }


def default_repo_root() -> Path:
    """Locate repository root relative to tools/course_checks/r63-t008.py."""
    return Path(__file__).resolve().parents[2]


def _resolve_within_exercise(
    exercise_root: Path,
    role: str,
    entry: Any,
) -> Path:
    """Resolve one declared file entry inside `exercise_root` safely."""
    if not isinstance(entry, str) or not entry.strip():
        raise MetadataValidationError(
            "invalid_path_entry",
            f"files.{role} contains an empty or non-string entry: {entry!r}",
            role=role,
            declared_path=repr(entry),
        )
    if "\x00" in entry or "\\" in entry:
        raise MetadataValidationError(
            "invalid_path_entry",
            f"files.{role} entry contains disallowed characters: {entry!r}",
            role=role,
            declared_path=entry,
        )

    posix = PurePosixPath(entry)
    if posix.is_absolute() or os.path.isabs(entry):
        raise MetadataValidationError(
            "outside_exercise_dir",
            f"files.{role} entry {entry!r} must be relative to the exercise directory",
            role=role,
            declared_path=entry,
        )

    if ".." in posix.parts:
        raise MetadataValidationError(
            "parent_traversal",
            f"files.{role} entry {entry!r} uses disallowed parent traversal ('..')",
            role=role,
            declared_path=entry,
        )

    candidate = exercise_root / entry
    resolved = candidate.resolve(strict=False)
    try:
        resolved.relative_to(exercise_root)
    except ValueError as exc:
        raise MetadataValidationError(
            "outside_exercise_dir",
            f"files.{role} entry {entry!r} resolves outside exercise directory ({resolved})",
            role=role,
            declared_path=entry,
        ) from exc

    if resolved == exercise_root:
        raise MetadataValidationError(
            "not_a_regular_file",
            f"files.{role} entry {entry!r} resolves to the exercise root directory itself",
            role=role,
            declared_path=entry,
        )

    if not resolved.exists():
        raise MetadataValidationError(
            "missing_declared_file",
            f"files.{role} entry {entry!r} does not exist at {resolved}",
            role=role,
            declared_path=entry,
        )

    if not resolved.is_file():
        raise MetadataValidationError(
            "not_a_regular_file",
            f"files.{role} entry {entry!r} is not a regular file: {resolved}",
            role=role,
            declared_path=entry,
        )

    return resolved


def validate_exercise_metadata(
    exercise_dir: Path,
    config_path: Path | None = None,
) -> dict[str, Any]:
    """Validate `.meta/config.json` `files` mappings for `exercise_dir`.

    Never falls back to heuristic globbing or filename guessing.
    """
    exercise_root = exercise_dir.resolve()
    if not exercise_root.is_dir():
        raise MetadataValidationError(
            "exercise_dir_missing",
            f"Exercise directory does not exist: {exercise_root}",
        )

    cfg_path = (config_path or (exercise_root / ".meta" / "config.json")).resolve(
        strict=False
    )
    try:
        cfg_path.relative_to(exercise_root)
    except ValueError as exc:
        raise MetadataValidationError(
            "outside_exercise_dir",
            f"Config path {cfg_path} must reside inside {exercise_root}",
            declared_path=str(cfg_path),
        ) from exc

    if not cfg_path.is_file():
        raise MetadataValidationError(
            "config_not_found",
            f"Metadata file not found: {cfg_path}",
            declared_path=str(cfg_path),
        )

    try:
        raw_text = cfg_path.read_text(encoding="utf-8")
        config_data = json.loads(raw_text)
    except (OSError, json.JSONDecodeError) as exc:
        raise MetadataValidationError(
            "invalid_json",
            f"Failed to parse JSON in {cfg_path}: {exc}",
            declared_path=str(cfg_path),
        ) from exc

    if not isinstance(config_data, dict):
        raise MetadataValidationError(
            "invalid_config_schema",
            f"{cfg_path} root must be a JSON object",
        )

    files_obj = config_data.get("files")
    if not isinstance(files_obj, dict):
        raise MetadataValidationError(
            "invalid_config_schema",
            f"{cfg_path} must contain a 'files' JSON object",
        )

    declared: dict[str, list[str]] = {}
    resolved_rel: dict[str, list[str]] = {}
    resolved_abs: dict[str, list[str]] = {}

    for role in ALL_CHECKED_ROLES:
        if role not in files_obj:
            if role in REQUIRED_ROLES:
                raise MetadataValidationError(
                    "missing_role",
                    f"files.{role} is required in {cfg_path}",
                    role=role,
                )
            declared[role] = []
            resolved_rel[role] = []
            resolved_abs[role] = []
            continue

        entries = files_obj[role]
        if not isinstance(entries, list):
            raise MetadataValidationError(
                "invalid_config_schema",
                f"files.{role} must be a list of relative paths",
                role=role,
            )
        if role in REQUIRED_ROLES and len(entries) == 0:
            raise MetadataValidationError(
                "empty_role",
                f"files.{role} must declare at least one file",
                role=role,
            )

        role_rel: list[str] = []
        role_abs: list[str] = []
        role_raw: list[str] = []
        for entry in entries:
            resolved_path = _resolve_within_exercise(exercise_root, role, entry)
            role_raw.append(entry)
            role_rel.append(resolved_path.relative_to(exercise_root).as_posix())
            role_abs.append(str(resolved_path))

        declared[role] = role_raw
        resolved_rel[role] = role_rel
        resolved_abs[role] = role_abs

    # Validate any additional array roles present in `files` (e.g., exemplar/invalidator)
    # so out-of-tree paths cannot bypass containment checks.
    for extra_role, extra_entries in files_obj.items():
        if extra_role in ALL_CHECKED_ROLES:
            continue
        if not isinstance(extra_entries, list):
            raise MetadataValidationError(
                "invalid_config_schema",
                f"files.{extra_role} must be a list of relative paths",
                role=extra_role,
            )
        for entry in extra_entries:
            _resolve_within_exercise(exercise_root, extra_role, entry)

    return {
        "status": "pass",
        "exercise_dir": str(exercise_root),
        "config_path": cfg_path.relative_to(exercise_root).as_posix(),
        "declared_files": declared,
        "resolved_relative_paths": resolved_rel,
        "resolved_absolute_paths": resolved_abs,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Validate solution, test, example, and optional editor metadata paths "
            "inside an Exercism Go exercise directory."
        )
    )
    default_ex = default_repo_root() / "exercises" / "practice" / "spiral-matrix"
    parser.add_argument(
        "--exercise-dir",
        type=Path,
        default=default_ex,
        help="Path to the exercise directory (default: exercises/practice/spiral-matrix)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Optional override path to config.json inside --exercise-dir",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit validation result or error payload as JSON",
    )
    args = parser.parse_args(argv)

    try:
        report = validate_exercise_metadata(args.exercise_dir, args.config)
    except MetadataValidationError as err:
        payload = {"status": "fail", "error": err.to_dict()}
        if args.json:
            print(json.dumps(payload, indent=2), file=sys.stderr)
        else:
            print(
                f"FAIL [{err.code}] (role={err.role}, path={err.declared_path}): {err.message}",
                file=sys.stderr,
            )
        return 1

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        rel = report["resolved_relative_paths"]
        print(
            "PASS: verified metadata paths inside "
            f"{Path(report['exercise_dir']).name} "
            f"(solution={rel['solution']}, test={rel['test']}, "
            f"example={rel['example']}, editor={rel['editor']})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
