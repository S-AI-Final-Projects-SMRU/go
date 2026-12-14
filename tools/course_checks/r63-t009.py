#!/usr/bin/env python3
"""Focused isolated test runner for exercises/practice/clock (R63-T009).

Resolves solution, test, and example paths strictly from
`exercises/practice/clock/.meta/config.json`, copies the exercise including dotfiles
into a temporary directory, substitutes the maintained reference over the solution
file inside that scratch copy only, runs `go test -count=1 ./...` (plus `-json` to
verify real executed test/subtest counts), propagates non-zero exits and zero-test
runs as failures, guarantees temporary directory cleanup, and checks that learner
file hashes are identical before and after every run.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import signal
import subprocess
import tempfile
from typing import Any


class RunnerConfigError(ValueError):
    """Raised when exercise metadata cannot be safely resolved."""


def default_repo_root() -> Path:
    """Return repository root relative to tools/course_checks/r63-t009.py."""
    return Path(__file__).resolve().parents[2]


def _resolve_relative_inside(exercise_root: Path, role: str, entry: Any) -> Path:
    if not isinstance(entry, str) or not entry.strip():
        raise RunnerConfigError(f"files.{role} contains invalid entry: {entry!r}")
    if "\x00" in entry or "\\" in entry:
        raise RunnerConfigError(f"files.{role} contains disallowed characters: {entry!r}")
    posix = PurePosixPath(entry)
    if posix.is_absolute() or os.path.isabs(entry):
        raise RunnerConfigError(f"files.{role} must be relative: {entry!r}")
    if ".." in posix.parts:
        raise RunnerConfigError(f"files.{role} disallows parent traversal: {entry!r}")
    resolved = (exercise_root / entry).resolve(strict=False)
    try:
        resolved.relative_to(exercise_root)
    except ValueError as exc:
        raise RunnerConfigError(
            f"files.{role} escapes exercise directory: {entry!r}"
        ) from exc
    if resolved == exercise_root or not resolved.is_file():
        raise RunnerConfigError(
            f"files.{role} target does not exist inside exercise directory: {entry!r}"
        )
    return resolved


def resolve_clock_paths(exercise_dir: Path) -> dict[str, list[str]]:
    """Parse `.meta/config.json` `files` and resolve paths inside `exercise_dir`."""
    exercise_root = exercise_dir.resolve()
    cfg_path = exercise_root / ".meta" / "config.json"
    if not cfg_path.is_file():
        raise RunnerConfigError(f"Missing config.json at {cfg_path}")

    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    files_obj = data.get("files")
    if not isinstance(files_obj, dict):
        raise RunnerConfigError(f"{cfg_path} must define a 'files' object")

    resolved: dict[str, list[str]] = {}
    for role in ("solution", "test", "example"):
        entries = files_obj.get(role)
        if not isinstance(entries, list) or not entries:
            raise RunnerConfigError(f"files.{role} must be a non-empty list in {cfg_path}")
        resolved[role] = [
            _resolve_relative_inside(exercise_root, role, item)
            .relative_to(exercise_root)
            .as_posix()
            for item in entries
        ]

    editor_entries = files_obj.get("editor", [])
    if not isinstance(editor_entries, list):
        raise RunnerConfigError(f"files.editor must be a list in {cfg_path}")
    resolved["editor"] = [
        _resolve_relative_inside(exercise_root, "editor", item)
        .relative_to(exercise_root)
        .as_posix()
        for item in editor_entries
    ]
    return resolved


def hash_exercise_files(exercise_dir: Path) -> dict[str, str]:
    """Compute SHA-256 digests for every regular file under `exercise_dir`."""
    root = exercise_dir.resolve()
    digests: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            rel = path.relative_to(root).as_posix()
            digests[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digests


def parse_go_test_json(stdout: str) -> dict[str, Any]:
    """Extract top-level and leaf subtest counts and outcomes from `go test -json`."""
    top_passed: list[str] = []
    subtests_passed: list[str] = []
    failed: list[str] = []
    skipped: list[str] = []
    no_tests_warning = False

    for raw_line in stdout.splitlines():
        line = raw_line.strip()
        if not line or not line.startswith("{"):
            continue
        event = json.loads(line)
        output_text = event.get("Output", "")
        if isinstance(output_text, str) and "[no tests to run]" in output_text:
            no_tests_warning = True
        if isinstance(output_text, str) and "no tests to run" in output_text:
            no_tests_warning = True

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

    executed_case_count = (
        len(subtests_passed) if subtests_passed else len(top_passed)
    )
    return {
        "top_level_passed": top_passed,
        "subtests_passed": subtests_passed,
        "top_level_count": len(top_passed),
        "subtest_count": len(subtests_passed),
        "executed_case_count": executed_case_count,
        "failed_tests": failed,
        "skipped_tests": skipped,
        "no_tests_warning": no_tests_warning,
    }


def _run_subprocess_tracked(
    cmd: list[str],
    cwd: Path,
    active_procs: list[subprocess.Popen[str]],
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run subprocess in its own process group so signals clean up child processes."""
    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        start_new_session=True,
    )
    active_procs.append(proc)
    try:
        stdout, stderr = proc.communicate()
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=proc.returncode,
            stdout=stdout,
            stderr=stderr,
        )
    except BaseException:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
        proc.wait()
        raise
    finally:
        if proc in active_procs:
            active_procs.remove(proc)


def run_isolated_clock(
    exercise_dir: Path,
    *,
    reference_override: Path | None = None,
    test_filter: str | None = None,
    keep_stub: bool = False,
) -> dict[str, Any]:
    """Run `clock` tests in an isolated scratch copy and verify file invariance."""
    exercise_root = exercise_dir.resolve()
    resolved_paths = resolve_clock_paths(exercise_root)
    before_hashes = hash_exercise_files(exercise_root)

    solution_rel = resolved_paths["solution"][0]
    example_rel = resolved_paths["example"][0]
    if reference_override is not None and not reference_override.is_file():
        raise RunnerConfigError(
            f"Override reference file does not exist: {reference_override}"
        )

    active_procs: list[subprocess.Popen[str]] = []
    temp_root_path: Path | None = None
    interrupted_signal: int | None = None

    prev_sigint = signal.getsignal(signal.SIGINT)
    prev_sigterm = signal.getsignal(signal.SIGTERM)

    def _handle_signal(signum: int, _frame: Any) -> None:
        nonlocal interrupted_signal
        interrupted_signal = signum
        for proc in list(active_procs):
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
        if signum == signal.SIGINT:
            raise KeyboardInterrupt(f"Interrupted by signal {signum}")
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    plain_cmd = ["go", "test", "-count=1"]
    json_cmd = ["go", "test", "-json", "-count=1"]
    if test_filter is not None:
        plain_cmd.extend(["-run", test_filter])
        json_cmd.extend(["-run", test_filter])
    plain_cmd.append("./...")
    json_cmd.append("./...")

    plain_res: subprocess.CompletedProcess[str] | None = None
    json_res: subprocess.CompletedProcess[str] | None = None
    parsed_json: dict[str, Any] = {}
    after_hashes: dict[str, str] = {}
    temp_dir_cleaned = False
    dotfiles_copied = False

    try:
        with tempfile.TemporaryDirectory(prefix="clock-runner-") as td:
            temp_root_path = Path(td)
            gotmp_dir = temp_root_path / "go-tmp"
            gotmp_dir.mkdir()
            sub_env = os.environ.copy()
            sub_env["GOTMPDIR"] = str(gotmp_dir)

            scratch = temp_root_path / exercise_root.name
            shutil.copytree(exercise_root, scratch, symlinks=True)

            dotfiles_copied = (
                (scratch / ".meta" / "config.json").is_file()
                and (scratch / ".meta" / "example.go").is_file()
                and (scratch / ".meta" / "tests.toml").is_file()
                and (scratch / ".docs" / "instructions.md").is_file()
            )

            if not keep_stub:
                src_ref = (
                    reference_override
                    if reference_override is not None
                    else (scratch / example_rel)
                )
                shutil.copyfile(src_ref, scratch / solution_rel)

            plain_res = _run_subprocess_tracked(
                plain_cmd, scratch, active_procs, env=sub_env
            )
            json_res = _run_subprocess_tracked(
                json_cmd, scratch, active_procs, env=sub_env
            )
            parsed_json = parse_go_test_json(json_res.stdout)
    finally:
        signal.signal(signal.SIGINT, prev_sigint)
        signal.signal(signal.SIGTERM, prev_sigterm)
        temp_dir_cleaned = (
            temp_root_path is None or not temp_root_path.exists()
        )
        after_hashes = hash_exercise_files(exercise_root)

    hashes_identical = before_hashes == after_hashes
    plain_rc = plain_res.returncode if plain_res is not None else 1
    json_rc = json_res.returncode if json_res is not None else 1
    plain_stdout = plain_res.stdout.strip() if plain_res is not None else ""
    plain_stderr = plain_res.stderr.strip() if plain_res is not None else ""

    no_tests_in_plain = "no tests to run" in (plain_stdout + "\n" + plain_stderr)
    executed_count = parsed_json.get("executed_case_count", 0)
    failed_tests = parsed_json.get("failed_tests", [])
    skipped_tests = parsed_json.get("skipped_tests", [])

    failure_reason: str | None = None
    if not hashes_identical:
        failure_reason = "learner_files_modified"
    elif plain_rc != 0 or json_rc != 0 or failed_tests:
        failure_reason = "tests_failed"
    elif (
        executed_count <= 0
        or no_tests_in_plain
        or parsed_json.get("no_tests_warning", False)
    ):
        failure_reason = "zero_tests_executed"
    elif skipped_tests:
        failure_reason = "tests_skipped"
    elif not dotfiles_copied:
        failure_reason = "dotfiles_missing_in_scratch"
    elif not temp_dir_cleaned:
        failure_reason = "temp_dir_not_cleaned"

    passed = failure_reason is None
    return {
        "status": "pass" if passed else "fail",
        "failure_reason": failure_reason,
        "exercise_dir": str(exercise_root),
        "resolved_paths": resolved_paths,
        "keep_stub": keep_stub,
        "reference_override": str(reference_override) if reference_override else None,
        "test_filter": test_filter,
        "plain_command": " ".join(plain_cmd),
        "plain_returncode": plain_rc,
        "plain_stdout": plain_stdout,
        "plain_stderr": plain_stderr,
        "json_command": " ".join(json_cmd),
        "json_returncode": json_rc,
        "dotfiles_copied": dotfiles_copied,
        "temp_dir_cleaned": temp_dir_cleaned,
        "file_count_hashed": len(before_hashes),
        "hashes_identical": hashes_identical,
        "learner_hashes": {
            "clock.go": {
                "before": before_hashes.get(solution_rel),
                "after": after_hashes.get(solution_rel),
            },
            **{
                rel: {
                    "before": before_hashes.get(rel),
                    "after": after_hashes.get(rel),
                }
                for rel in resolved_paths["test"]
            },
        },
        **parsed_json,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Isolated test runner for exercises/practice/clock resolving paths from "
            ".meta/config.json and protecting learner files."
        )
    )
    default_ex = default_repo_root() / "exercises" / "practice" / "clock"
    parser.add_argument(
        "--exercise-dir",
        type=Path,
        default=default_ex,
        help="Path to the clock exercise directory",
    )
    parser.add_argument(
        "--reference",
        type=Path,
        default=None,
        help="Optional replacement Go file to substitute as clock.go in the scratch copy",
    )
    parser.add_argument(
        "--run",
        dest="test_filter",
        default=None,
        help="Optional regex passed to `go test -run` (empty test selections fail)",
    )
    parser.add_argument(
        "--stub",
        action="store_true",
        help="Keep the learner stub unsolved instead of substituting .meta/example.go",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit full JSON result payload",
    )
    args = parser.parse_args(argv)

    try:
        result = run_isolated_clock(
            args.exercise_dir,
            reference_override=args.reference,
            test_filter=args.test_filter,
            keep_stub=args.stub,
        )
    except RunnerConfigError as exc:
        err_payload = {"status": "fail", "failure_reason": "config_error", "error": str(exc)}
        if args.json:
            print(json.dumps(err_payload, indent=2), file=sys.stderr)
        else:
            print(f"FAIL [config_error]: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("FAIL [interrupted]: cleaned up temporary directory cleanly", file=sys.stderr)
        return 130

    if args.json:
        stream = sys.stdout if result["status"] == "pass" else sys.stderr
        print(json.dumps(result, indent=2), file=stream)
    else:
        if result["status"] == "pass":
            print(
                f"PASS: executed_cases={result['executed_case_count']} "
                f"(top_level={result['top_level_count']}, "
                f"subtests={result['subtest_count']}), "
                f"hashes_identical={result['hashes_identical']}, "
                f"temp_dir_cleaned={result['temp_dir_cleaned']}"
            )
        else:
            print(
                f"FAIL [{result['failure_reason']}]: rc={result['plain_returncode']}, "
                f"executed_cases={result['executed_case_count']}, "
                f"failed_tests={result['failed_tests']}, "
                f"hashes_identical={result['hashes_identical']}",
                file=sys.stderr,
            )

    if result["status"] == "pass":
        return 0
    return result["plain_returncode"] if result["plain_returncode"] != 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
