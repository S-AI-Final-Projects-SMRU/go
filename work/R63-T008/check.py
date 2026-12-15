#!/usr/bin/env python3
"""Verification script for R63-T008 (exercises/practice/spiral-matrix).

Validates `.meta/config.json` path resolution via `tools/course_checks/r63-t008.py`,
tests missing-reference / missing-test / outside-exercise invalid metadata fixtures,
checks `docs/maintenance/spiral-matrix.md` and `.meta/tests.toml`, verifies the
unmodified learner stub fails while the reference passes `go test -count=1 ./...` in
an isolated temporary copy, and writes results to `work/R63-T008/results.json`.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from typing import Any


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_course_checker(root: Path) -> Any:
    checker_path = root / "tools" / "course_checks" / "r63-t008.py"
    spec = importlib.util.spec_from_file_location("course_check_r63_t008", checker_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load checker module from {checker_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def snapshot_tree(root: Path) -> dict[str, str]:
    """Return relative-path -> sha256 digest map for every file under `root`."""
    hashes: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            rel = path.relative_to(root).as_posix()
            hashes[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def parse_go_test_json(stdout: str) -> dict[str, Any]:
    """Parse `go test -json` lines into top-level and subtest pass/fail/skip lists."""
    top_passed: list[str] = []
    subtests_passed: list[str] = []
    failed: list[str] = []
    skipped: list[str] = []

    for raw_line in stdout.splitlines():
        line = raw_line.strip()
        if not line or not line.startswith("{"):
            continue
        event = json.loads(line)
        action = event.get("Action")
        test_name = event.get("Test")
        if not test_name:
            continue
        if action == "pass":
            if "/" in test_name:
                subtests_passed.append(test_name)
            else:
                top_passed.append(test_name)
        elif action == "fail":
            failed.append(test_name)
        elif action == "skip":
            skipped.append(test_name)

    return {
        "top_level_passed": top_passed,
        "subtests_passed": subtests_passed,
        "executed_case_count": len(subtests_passed),
        "failed_tests": failed,
        "skipped_tests": skipped,
    }


def run_cli_checker(root: Path, exercise_dir: Path) -> subprocess.CompletedProcess[str]:
    checker_script = root / "tools" / "course_checks" / "r63-t008.py"
    return subprocess.run(
        [
            sys.executable,
            str(checker_script),
            "--exercise-dir",
            str(exercise_dir),
            "--json",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )


def mutate_fixture_config(exercise_copy: Path, mutator: Any) -> None:
    cfg_path = exercise_copy / ".meta" / "config.json"
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    mutator(data)
    cfg_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def run_fixture_check(
    root: Path,
    source_ex: Path,
    checker_mod: Any,
    name: str,
    mutator: Any,
    expected_code: str,
    expected_role: str,
    setup_parent: Any | None = None,
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        if setup_parent is not None:
            setup_parent(td_path)
        ex_copy = td_path / "spiral-matrix"
        shutil.copytree(source_ex, ex_copy)
        mutate_fixture_config(ex_copy, mutator)

        caught_code: str | None = None
        caught_role: str | None = None
        caught_msg: str | None = None
        try:
            checker_mod.validate_exercise_metadata(ex_copy)
        except checker_mod.MetadataValidationError as err:
            caught_code = err.code
            caught_role = err.role
            caught_msg = err.message

        cli_proc = run_cli_checker(root, ex_copy)
        cli_error: dict[str, Any] | None = None
        if cli_proc.stderr.strip().startswith("{"):
            try:
                cli_error = json.loads(cli_proc.stderr).get("error")
            except json.JSONDecodeError:
                cli_error = None

        return {
            "fixture": name,
            "expected_code": expected_code,
            "expected_role": expected_role,
            "actual_code": caught_code,
            "actual_role": caught_role,
            "actual_message": caught_msg,
            "cli_returncode": cli_proc.returncode,
            "cli_error_code": cli_error.get("code") if cli_error else None,
            "cli_error_role": cli_error.get("role") if cli_error else None,
            "passed": (
                caught_code == expected_code
                and caught_role == expected_role
                and cli_proc.returncode != 0
                and cli_error is not None
                and cli_error.get("code") == expected_code
                and cli_error.get("role") == expected_role
            ),
        }


def collect_tool_versions(root: Path) -> dict[str, str]:
    versions: dict[str, str] = {"python3": sys.version.replace("\n", " ")}

    go_res = subprocess.run(
        ["go", "version"], cwd=root, capture_output=True, text=True, check=False
    )
    versions["go"] = go_res.stdout.strip() if go_res.returncode == 0 else "unavailable"

    branch_res = subprocess.run(
        ["git", "branch", "--show-current"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    versions["git_branch"] = branch_res.stdout.strip()

    commit_res = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    versions["git_commit"] = commit_res.stdout.strip()

    configlet_bin = root / "bin" / "configlet"
    if configlet_bin.is_file():
        cfg_res = subprocess.run(
            [str(configlet_bin), "--version"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        versions["configlet"] = (cfg_res.stdout or cfg_res.stderr).strip()
    else:
        versions["configlet"] = "not installed"

    return versions


def main() -> int:
    root = repo_root()
    ex_dir = root / "exercises" / "practice" / "spiral-matrix"
    maint_doc = root / "docs" / "maintenance" / "spiral-matrix.md"
    tests_toml_path = ex_dir / ".meta" / "tests.toml"
    cases_test_path = ex_dir / "cases_test.go"
    out_dir = root / "work" / "R63-T008"
    out_dir.mkdir(parents=True, exist_ok=True)
    results_path = out_dir / "results.json"

    checker_mod = load_course_checker(root)
    before_snapshot = snapshot_tree(ex_dir)

    assertions: list[dict[str, Any]] = []

    def record(name: str, expected: Any, actual: Any, passed: bool) -> None:
        assertions.append(
            {
                "name": name,
                "expected": expected,
                "actual": actual,
                "passed": bool(passed),
            }
        )

    # 1. Real metadata validation via module + CLI subprocess (no heuristic filenames)
    real_metadata: dict[str, Any] = {}
    real_cli_payload: dict[str, Any] = {}
    real_cli_proc = run_cli_checker(root, ex_dir)
    if real_cli_proc.returncode == 0 and real_cli_proc.stdout.strip():
        real_cli_payload = json.loads(real_cli_proc.stdout)

    try:
        real_metadata = checker_mod.validate_exercise_metadata(ex_dir)
    except checker_mod.MetadataValidationError as err:
        real_metadata = {"status": "fail", "error": err.to_dict()}

    resolved_rel = real_metadata.get("resolved_relative_paths", {})
    record(
        "real_metadata_passes",
        "pass",
        real_metadata.get("status"),
        real_metadata.get("status") == "pass",
    )
    record(
        "real_metadata_cli_returncode",
        0,
        real_cli_proc.returncode,
        real_cli_proc.returncode == 0 and real_cli_payload.get("status") == "pass",
    )
    record(
        "config_declares_expected_solution_test_example_editor",
        {
            "solution": ["spiral_matrix.go"],
            "test": ["spiral_matrix_test.go", "cases_test.go"],
            "example": [".meta/example.go"],
            "editor": [],
        },
        resolved_rel,
        resolved_rel
        == {
            "solution": ["spiral_matrix.go"],
            "test": ["spiral_matrix_test.go", "cases_test.go"],
            "example": [".meta/example.go"],
            "editor": [],
        },
    )

    # 2. Three deliberately invalid metadata fixtures + symlink escape guard
    def missing_ref_mutator(d: dict[str, Any]) -> None:
        d["files"]["example"] = [".meta/missing_example.go"]

    def missing_test_mutator(d: dict[str, Any]) -> None:
        d["files"]["test"] = ["spiral_matrix_test.go", "missing_cases_test.go"]

    def outside_path_mutator(d: dict[str, Any]) -> None:
        d["files"]["solution"] = ["../outside.go"]

    def create_outside_target(td_path: Path) -> None:
        (td_path / "outside.go").write_text("package spiralmatrix\n", encoding="utf-8")

    fixture_missing_ref = run_fixture_check(
        root,
        ex_dir,
        checker_mod,
        "missing_reference",
        missing_ref_mutator,
        "missing_declared_file",
        "example",
    )
    fixture_missing_test = run_fixture_check(
        root,
        ex_dir,
        checker_mod,
        "missing_test",
        missing_test_mutator,
        "missing_declared_file",
        "test",
    )
    fixture_outside_path = run_fixture_check(
        root,
        ex_dir,
        checker_mod,
        "outside_exercise_path",
        outside_path_mutator,
        "parent_traversal",
        "solution",
        setup_parent=create_outside_target,
    )

    # Extra editor traversal & symlink escape verification
    editor_outside_rejected = False
    symlink_escape_rejected = False
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        outside_file = td_path / "external_editor.go"
        outside_file.write_text("package spiralmatrix\n", encoding="utf-8")

        ex_editor = td_path / "editor_fixture"
        shutil.copytree(ex_dir, ex_editor)
        mutate_fixture_config(
            ex_editor, lambda d: d["files"].__setitem__("editor", ["../external_editor.go"])
        )
        try:
            checker_mod.validate_exercise_metadata(ex_editor)
        except checker_mod.MetadataValidationError as err:
            editor_outside_rejected = (
                err.code == "parent_traversal" and err.role == "editor"
            )

        ex_sym = td_path / "symlink_fixture"
        shutil.copytree(ex_dir, ex_sym)
        sym_link = ex_sym / "linked_escape.go"
        try:
            os.symlink(outside_file, sym_link)
            mutate_fixture_config(
                ex_sym, lambda d: d["files"].__setitem__("editor", ["linked_escape.go"])
            )
            try:
                checker_mod.validate_exercise_metadata(ex_sym)
            except checker_mod.MetadataValidationError as err:
                symlink_escape_rejected = (
                    err.code == "outside_exercise_dir" and err.role == "editor"
                )
        except OSError:
            symlink_escape_rejected = True

    record(
        "invalid_fixture_missing_reference_fails",
        True,
        fixture_missing_ref["passed"],
        fixture_missing_ref["passed"],
    )
    record(
        "invalid_fixture_missing_test_fails",
        True,
        fixture_missing_test["passed"],
        fixture_missing_test["passed"],
    )
    record(
        "invalid_fixture_outside_exercise_fails",
        True,
        fixture_outside_path["passed"],
        fixture_outside_path["passed"],
    )
    record(
        "invalid_editor_traversal_rejected",
        True,
        editor_outside_rejected,
        editor_outside_rejected,
    )
    record(
        "invalid_symlink_escape_rejected",
        True,
        symlink_escape_rejected,
        symlink_escape_rejected,
    )

    # 3. Inspect tests.toml and cases_test.go alignment
    toml_raw = tests_toml_path.read_text(encoding="utf-8")
    toml_data = tomllib.loads(toml_raw)
    exclusions = [
        uuid for uuid, meta in toml_data.items() if meta.get("include", True) is False
    ]
    toml_descriptions = [meta["description"] for meta in toml_data.values()]
    cases_text = cases_test_path.read_text(encoding="utf-8")
    descriptions_in_cases = [
        desc
        for desc in toml_descriptions
        if f'description: "{desc}"' in cases_text
    ]
    has_header_comment_line = 'so comments can be added in a "comment" key.' in toml_raw

    record("tests_toml_entry_count", 6, len(toml_data), len(toml_data) == 6)
    record("tests_toml_zero_exclusions", 0, len(exclusions), len(exclusions) == 0)
    record(
        "tests_toml_header_comment_present",
        True,
        has_header_comment_line,
        has_header_comment_line,
    )
    record(
        "all_canonical_descriptions_present_in_cases_test",
        6,
        len(descriptions_in_cases),
        len(descriptions_in_cases) == 6,
    )

    # 4. Check docs/maintenance/spiral-matrix.md content
    doc_exists = maint_doc.is_file()
    doc_text = maint_doc.read_text(encoding="utf-8") if doc_exists else ""
    required_doc_tokens = [
        "exercises/practice/spiral-matrix/spiral_matrix.go",
        "exercises/practice/spiral-matrix/.meta/example.go",
        "exercises/practice/spiral-matrix/spiral_matrix_test.go",
        "exercises/practice/spiral-matrix/cases_test.go",
        ".meta/gen.go",
        "go.mod",
        ".meta/tests.toml",
        "bin/verify-exercises-in-docker",
        "bin/run-tests",
        "python3 tools/course_checks/r63-t008.py",
    ]
    missing_doc_tokens = [tok for tok in required_doc_tokens if tok not in doc_text]
    record("maintenance_doc_exists", True, doc_exists, doc_exists)
    record(
        "maintenance_doc_maps_files_and_runners",
        [],
        missing_doc_tokens,
        doc_exists and len(missing_doc_tokens) == 0,
    )

    # 5. Scratch directory Go tests: stub failure + substituted reference pass
    stub_returncode: int | None = None
    stub_panic_detected = False
    plain_returncode: int | None = None
    plain_stdout = ""
    json_returncode: int | None = None
    parsed_json: dict[str, Any] = {}
    scratch_dotfiles_copied = False
    scratch_reference_substituted = False

    if real_metadata.get("status") == "pass":
        solution_rel = resolved_rel["solution"][0]
        example_rel = resolved_rel["example"][0]
        with tempfile.TemporaryDirectory() as td:
            scratch = Path(td) / "spiral-matrix"
            shutil.copytree(ex_dir, scratch)
            scratch_dotfiles_copied = (
                (scratch / ".meta" / "config.json").is_file()
                and (scratch / ".meta" / "example.go").is_file()
                and (scratch / ".meta" / "tests.toml").is_file()
                and (scratch / ".docs" / "instructions.md").is_file()
            )

            stub_proc = subprocess.run(
                ["go", "test", "-count=1", "./..."],
                cwd=scratch,
                capture_output=True,
                text=True,
                check=False,
            )
            stub_returncode = stub_proc.returncode
            stub_combined = stub_proc.stdout + "\n" + stub_proc.stderr
            stub_panic_detected = "Please implement the SpiralMatrix function" in stub_combined

            # Substitute reference over declared solution inside scratch copy only
            shutil.copyfile(scratch / example_rel, scratch / solution_rel)
            scratch_reference_substituted = (
                scratch / solution_rel
            ).read_bytes() == (ex_dir / example_rel).read_bytes()

            plain_proc = subprocess.run(
                ["go", "test", "-count=1", "./..."],
                cwd=scratch,
                capture_output=True,
                text=True,
                check=False,
            )
            plain_returncode = plain_proc.returncode
            plain_stdout = plain_proc.stdout.strip()

            json_proc = subprocess.run(
                ["go", "test", "-json", "-count=1", "./..."],
                cwd=scratch,
                capture_output=True,
                text=True,
                check=False,
            )
            json_returncode = json_proc.returncode
            parsed_json = parse_go_test_json(json_proc.stdout)

    record(
        "scratch_copy_includes_dotfiles",
        True,
        scratch_dotfiles_copied,
        scratch_dotfiles_copied,
    )
    record(
        "stub_unmodified_exits_nonzero",
        True,
        stub_returncode is not None and stub_returncode != 0,
        stub_returncode is not None and stub_returncode != 0,
    )
    record(
        "stub_unmodified_reports_unimplemented",
        True,
        stub_panic_detected,
        stub_panic_detected,
    )
    record(
        "scratch_reference_substituted",
        True,
        scratch_reference_substituted,
        scratch_reference_substituted,
    )
    record(
        "go_test_plain_returncode",
        0,
        plain_returncode,
        plain_returncode == 0,
    )
    record(
        "go_test_json_returncode",
        0,
        json_returncode,
        json_returncode == 0,
    )
    executed_count = parsed_json.get("executed_case_count", 0)
    record(
        "nonzero_executed_cases",
        6,
        executed_count,
        isinstance(executed_count, int) and executed_count == 6 and executed_count > 0,
    )
    record(
        "top_level_test_passes",
        ["TestSpiralMatrix"],
        parsed_json.get("top_level_passed", []),
        parsed_json.get("top_level_passed") == ["TestSpiralMatrix"],
    )
    record(
        "zero_failed_or_skipped",
        {"failed": 0, "skipped": 0},
        {
            "failed": len(parsed_json.get("failed_tests", [])),
            "skipped": len(parsed_json.get("skipped_tests", [])),
        },
        len(parsed_json.get("failed_tests", [])) == 0
        and len(parsed_json.get("skipped_tests", [])) == 0,
    )

    # 6. Verify exercise tree untouched by checks and clean in git
    after_snapshot = snapshot_tree(ex_dir)
    git_ex_status = subprocess.run(
        ["git", "status", "--porcelain", "--", "exercises/practice/spiral-matrix"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    record(
        "exercise_working_tree_unchanged_by_check",
        True,
        before_snapshot == after_snapshot,
        before_snapshot == after_snapshot,
    )
    record(
        "git_exercise_files_clean",
        "",
        git_ex_status.stdout.strip(),
        git_ex_status.returncode == 0 and git_ex_status.stdout.strip() == "",
    )

    passed_count = sum(1 for item in assertions if item["passed"])
    failed_count = len(assertions) - passed_count
    overall_status = "pass" if failed_count == 0 else "fail"

    report = {
        "task": "R63-T008",
        "exercise": "spiral-matrix",
        "status": overall_status,
        "inputs": {
            "exercise_dir": "exercises/practice/spiral-matrix",
            "config_json": "exercises/practice/spiral-matrix/.meta/config.json",
            "tests_toml": "exercises/practice/spiral-matrix/.meta/tests.toml",
            "course_checker": "tools/course_checks/r63-t008.py",
            "maintenance_doc": "docs/maintenance/spiral-matrix.md",
            "resolved_paths": resolved_rel,
        },
        "expected_vs_actual": {
            "real_metadata_check": real_cli_payload,
            "invalid_metadata_fixtures": [
                fixture_missing_ref,
                fixture_missing_test,
                fixture_outside_path,
            ],
            "tests_toml": {
                "total_entries": len(toml_data),
                "exclusion_count": len(exclusions),
                "uuids": list(toml_data.keys()),
                "descriptions": toml_descriptions,
            },
            "stub": {
                "command": "go test -count=1 ./...",
                "returncode": stub_returncode,
                "panic_detected": stub_panic_detected,
            },
            "reference": {
                "plain_command": "go test -count=1 ./...",
                "plain_returncode": plain_returncode,
                "plain_stdout": re.sub(r"\s+", " ", plain_stdout),
                "json_command": "go test -json -count=1 ./...",
                "json_returncode": json_returncode,
                **parsed_json,
            },
            "assertions_summary": {
                "total": len(assertions),
                "passed": passed_count,
                "failed": failed_count,
            },
            "assertions": assertions,
        },
        "tool_versions": collect_tool_versions(root),
    }

    results_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    if failed_count > 0:
        failing_names = [a["name"] for a in assertions if not a["passed"]]
        print(
            f"R63-T008 check FAIL: {passed_count}/{len(assertions)} assertions passed; "
            f"failed={failing_names}",
            file=sys.stderr,
        )
        return 1

    print(
        f"R63-T008 check PASS: {passed_count}/{len(assertions)} assertions passed; "
        f"executed_cases={executed_count}; saved work/R63-T008/results.json"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
