#!/usr/bin/env python3
"""Verification script for R63-T009 (exercises/practice/clock isolated runner).

Tests `tools/course_checks/r63-t009.py` across:
  1. Unmodified learner stub (expected non-zero exit / panic)
  2. Real reference from `.meta/config.json` (expected pass, 68 subtests / 6 top-level tests)
  3. Deliberately failing reference in a temp file (expected non-zero failure propagation)
  4. Empty test selection `--run ^$` (expected non-zero zero-test failure)
  5. Interrupted run (`SIGINT`) verifying temp directory cleanup and hash invariance

Hashes all files under `exercises/practice/clock` (including `clock.go`, `clock_test.go`,
`cases_test.go`, and `.meta/example.go`) before and after every single run, verifies
`.meta/tests.toml` / `cases_test.go` / `docs/maintenance/clock.md`, saves full results
to `work/R63-T009/results.json`, and exits non-zero if any assertion fails.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time
import tomllib
from typing import Any


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_runner_module(root: Path) -> Any:
    runner_path = root / "tools" / "course_checks" / "r63-t009.py"
    spec = importlib.util.spec_from_file_location("course_runner_r63_t009", runner_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load runner from {runner_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_runner_cli(
    root: Path,
    args: list[str],
    *,
    env_override: dict[str, str] | None = None,
) -> tuple[subprocess.CompletedProcess[str], dict[str, Any] | None]:
    runner_path = root / "tools" / "course_checks" / "r63-t009.py"
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if env_override:
        env.update(env_override)
    proc = subprocess.run(
        [sys.executable, str(runner_path), *args, "--json"],
        cwd=root,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    raw_json = proc.stdout if proc.returncode == 0 else proc.stderr
    payload: dict[str, Any] | None = None
    if raw_json.strip().startswith("{"):
        try:
            payload = json.loads(raw_json)
        except json.JSONDecodeError:
            payload = None
    return proc, payload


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
    ex_dir = root / "exercises" / "practice" / "clock"
    tests_toml_path = ex_dir / ".meta" / "tests.toml"
    cases_test_path = ex_dir / "cases_test.go"
    maint_doc_path = root / "docs" / "maintenance" / "clock.md"
    runner_path = root / "tools" / "course_checks" / "r63-t009.py"
    out_dir = root / "work" / "R63-T009"
    out_dir.mkdir(parents=True, exist_ok=True)
    results_path = out_dir / "results.json"

    runner_mod = load_runner_module(root)
    resolved_paths = runner_mod.resolve_clock_paths(ex_dir)
    initial_hashes = runner_mod.hash_exercise_files(ex_dir)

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

    # 1. Verify config.json path resolution
    expected_paths = {
        "solution": ["clock.go"],
        "test": ["clock_test.go", "cases_test.go"],
        "example": [".meta/example.go"],
        "editor": [],
    }
    record(
        "resolved_paths_from_config_json",
        expected_paths,
        resolved_paths,
        resolved_paths == expected_paths,
    )

    # 2. Verify tests.toml & cases_test.go baseline
    toml_raw = tests_toml_path.read_text(encoding="utf-8")
    toml_data = tomllib.loads(toml_raw)
    exclusions = [
        uuid for uuid, entry in toml_data.items() if entry.get("include", True) is False
    ]
    toml_descriptions = [entry["description"] for entry in toml_data.values()]
    cases_text = cases_test_path.read_text(encoding="utf-8")
    matched_descriptions = [
        desc
        for desc in toml_descriptions
        if f'description: "{desc}"' in cases_text or f'"{desc}"' in cases_text
    ]
    has_header_comment = 'so comments can be added in a "comment" key.' in toml_raw

    record("tests_toml_entry_count", 52, len(toml_data), len(toml_data) == 52)
    record("tests_toml_zero_exclusions", 0, len(exclusions), len(exclusions) == 0)
    record("tests_toml_header_comment_present", True, has_header_comment, has_header_comment)
    record(
        "all_52_canonical_descriptions_in_cases_test",
        52,
        len(matched_descriptions),
        len(matched_descriptions) == 52,
    )

    # 3. Run A: unmodified learner stub (--stub)
    before_a = runner_mod.hash_exercise_files(ex_dir)
    stub_proc, stub_payload = run_runner_cli(root, ["--stub"])
    after_a = runner_mod.hash_exercise_files(ex_dir)
    stub_hashes_ok = before_a == initial_hashes == after_a

    record(
        "stub_run_exits_nonzero",
        True,
        stub_proc.returncode != 0,
        stub_proc.returncode != 0,
    )
    record(
        "stub_run_temp_cleaned_and_hashes_identical",
        True,
        bool(stub_payload and stub_payload.get("temp_dir_cleaned") and stub_hashes_ok),
        bool(stub_payload and stub_payload.get("temp_dir_cleaned") and stub_hashes_ok),
    )

    # 4. Run B: real reference implementation (default runner mode)
    before_b = runner_mod.hash_exercise_files(ex_dir)
    real_proc, real_payload = run_runner_cli(root, [])
    after_b = runner_mod.hash_exercise_files(ex_dir)
    real_hashes_ok = before_b == initial_hashes == after_b

    real_top = sorted(real_payload.get("top_level_passed", [])) if real_payload else []
    real_subtests = real_payload.get("subtests_passed", []) if real_payload else []
    real_subtest_counts_by_top: dict[str, int] = {}
    for st in real_subtests:
        top = st.split("/", 1)[0]
        real_subtest_counts_by_top[top] = real_subtest_counts_by_top.get(top, 0) + 1

    record(
        "real_ref_returncode_zero",
        0,
        real_proc.returncode,
        real_proc.returncode == 0,
    )
    record(
        "real_ref_status_pass",
        "pass",
        real_payload.get("status") if real_payload else None,
        bool(real_payload and real_payload.get("status") == "pass"),
    )
    record(
        "real_ref_dotfiles_copied_and_temp_cleaned",
        True,
        bool(
            real_payload
            and real_payload.get("dotfiles_copied")
            and real_payload.get("temp_dir_cleaned")
        ),
        bool(
            real_payload
            and real_payload.get("dotfiles_copied")
            and real_payload.get("temp_dir_cleaned")
        ),
    )
    record(
        "real_ref_top_level_test_count_6",
        6,
        len(real_top),
        len(real_top) == 6,
    )
    record(
        "real_ref_executed_case_count_68",
        68,
        real_payload.get("executed_case_count") if real_payload else 0,
        bool(real_payload and real_payload.get("executed_case_count") == 68),
    )
    record(
        "real_ref_subtest_breakdown",
        {
            "TestCreateClock": 20,
            "TestAddMinutes": 8,
            "TestSubtractMinutes": 8,
            "TestAddMinutesStringless": 8,
            "TestSubtractMinutesStringless": 8,
            "TestCompareClocks": 16,
        },
        real_subtest_counts_by_top,
        real_subtest_counts_by_top
        == {
            "TestCreateClock": 20,
            "TestAddMinutes": 8,
            "TestSubtractMinutes": 8,
            "TestAddMinutesStringless": 8,
            "TestSubtractMinutesStringless": 8,
            "TestCompareClocks": 16,
        },
    )
    record(
        "real_ref_zero_failed_or_skipped",
        {"failed": 0, "skipped": 0},
        {
            "failed": len(real_payload.get("failed_tests", [])) if real_payload else -1,
            "skipped": len(real_payload.get("skipped_tests", [])) if real_payload else -1,
        },
        bool(
            real_payload
            and len(real_payload.get("failed_tests", [])) == 0
            and len(real_payload.get("skipped_tests", [])) == 0
        ),
    )
    record(
        "real_ref_learner_hashes_identical",
        True,
        real_hashes_ok and bool(real_payload and real_payload.get("hashes_identical")),
        real_hashes_ok and bool(real_payload and real_payload.get("hashes_identical")),
    )

    # 5. Run C: deliberately failing reference in a temporary file
    fail_proc: subprocess.CompletedProcess[str] | None = None
    fail_payload: dict[str, Any] | None = None
    before_c = runner_mod.hash_exercise_files(ex_dir)
    with tempfile.TemporaryDirectory(prefix="clock-fail-ref-") as td:
        bad_ref = Path(td) / "bad_clock.go"
        bad_ref.write_text(
            'package clock\n\n'
            'type Clock int\n\n'
            'func New(h, m int) Clock { return 0 }\n'
            'func (c Clock) Add(m int) Clock { return 0 }\n'
            'func (c Clock) Subtract(m int) Clock { return 0 }\n'
            'func (c Clock) String() string { return "99:99" }\n',
            encoding="utf-8",
        )
        fail_proc, fail_payload = run_runner_cli(root, ["--reference", str(bad_ref)])
    after_c = runner_mod.hash_exercise_files(ex_dir)
    fail_hashes_ok = before_c == initial_hashes == after_c

    record(
        "deliberate_failing_ref_exits_nonzero",
        True,
        fail_proc.returncode != 0,
        fail_proc.returncode != 0,
    )
    record(
        "deliberate_failing_ref_reports_tests_failed",
        "tests_failed",
        fail_payload.get("failure_reason") if fail_payload else None,
        bool(
            fail_payload
            and fail_payload.get("failure_reason") == "tests_failed"
            and len(fail_payload.get("failed_tests", [])) > 0
            and fail_payload.get("temp_dir_cleaned")
        ),
    )
    record(
        "deliberate_failing_ref_learner_hashes_identical",
        True,
        fail_hashes_ok and bool(fail_payload and fail_payload.get("hashes_identical")),
        fail_hashes_ok and bool(fail_payload and fail_payload.get("hashes_identical")),
    )

    # 6. Run D: empty test selection (--run ^$)
    before_d = runner_mod.hash_exercise_files(ex_dir)
    empty_proc, empty_payload = run_runner_cli(root, ["--run", "^$"])
    after_d = runner_mod.hash_exercise_files(ex_dir)
    empty_hashes_ok = before_d == initial_hashes == after_d

    record(
        "empty_selection_exits_nonzero",
        True,
        empty_proc.returncode != 0,
        empty_proc.returncode != 0,
    )
    record(
        "empty_selection_detects_zero_tests",
        "zero_tests_executed",
        empty_payload.get("failure_reason") if empty_payload else None,
        bool(
            empty_payload
            and empty_payload.get("failure_reason") == "zero_tests_executed"
            and empty_payload.get("executed_case_count") == 0
            and empty_payload.get("plain_returncode") == 0
            and empty_payload.get("temp_dir_cleaned")
        ),
    )
    record(
        "empty_selection_learner_hashes_identical",
        True,
        empty_hashes_ok and bool(empty_payload and empty_payload.get("hashes_identical")),
        empty_hashes_ok and bool(empty_payload and empty_payload.get("hashes_identical")),
    )

    # 7. Run E: interrupted run cleanup & hash invariance (`SIGINT`)
    before_e = runner_mod.hash_exercise_files(ex_dir)
    interrupt_rc: int | None = None
    interrupt_temp_cleaned = False
    interrupt_saw_scratch_dir = False

    with tempfile.TemporaryDirectory(prefix="clock-interrupt-test-") as td:
        td_path = Path(td)
        isolated_tmp = td_path / "runner_tmp"
        isolated_tmp.mkdir()
        slow_ref = td_path / "slow_clock.go"
        slow_ref.write_text(
            'package clock\n\n'
            'import "time"\n\n'
            'type Clock int\n\n'
            'func New(h, m int) Clock {\n'
            '    time.Sleep(30 * time.Second)\n'
            '    return 0\n'
            '}\n'
            'func (c Clock) Add(m int) Clock { return 0 }\n'
            'func (c Clock) Subtract(m int) Clock { return 0 }\n'
            'func (c Clock) String() string { return "00:00" }\n',
            encoding="utf-8",
        )
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["TMPDIR"] = str(isolated_tmp)

        proc = subprocess.Popen(
            [sys.executable, str(runner_path), "--reference", str(slow_ref)],
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline and proc.poll() is None:
            scratch_dirs = list(isolated_tmp.glob("clock-runner-*"))
            if scratch_dirs:
                interrupt_saw_scratch_dir = True
                go_builds = list(isolated_tmp.glob("clock-runner-*/go-tmp/go-build*"))
                if go_builds:
                    time.sleep(0.15)
                    os.kill(proc.pid, signal.SIGINT)
                    break
            time.sleep(0.05)

        if proc.poll() is None and not interrupt_saw_scratch_dir:
            os.kill(proc.pid, signal.SIGINT)

        try:
            proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()

        interrupt_rc = proc.returncode
        interrupt_temp_cleaned = len(list(isolated_tmp.iterdir())) == 0

    after_e = runner_mod.hash_exercise_files(ex_dir)
    interrupt_hashes_ok = before_e == initial_hashes == after_e

    record(
        "interrupted_run_exits_nonzero",
        True,
        interrupt_rc is not None and interrupt_rc != 0,
        interrupt_rc is not None and interrupt_rc != 0,
    )
    record(
        "interrupted_run_saw_and_cleaned_temp_dir",
        True,
        interrupt_saw_scratch_dir and interrupt_temp_cleaned,
        interrupt_saw_scratch_dir and interrupt_temp_cleaned,
    )
    record(
        "interrupted_run_learner_hashes_identical",
        True,
        interrupt_hashes_ok,
        interrupt_hashes_ok,
    )

    # 8. Maintenance doc & clean git working tree check
    doc_exists = maint_doc_path.is_file()
    doc_text = maint_doc_path.read_text(encoding="utf-8") if doc_exists else ""
    required_doc_tokens = [
        "tools/course_checks/r63-t009.py",
        "exercises/practice/clock/.meta/config.json",
        "clock.go",
        "clock_test.go",
        "cases_test.go",
        ".meta/example.go",
        "go.mod",
        "configlet",
        "python3 work/R63-T009/check.py",
        "68",
    ]
    missing_tokens = [tok for tok in required_doc_tokens if tok not in doc_text]
    git_ex_status = subprocess.run(
        ["git", "status", "--porcelain", "--", "exercises/practice/clock"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )

    record("maintenance_doc_exists", True, doc_exists, doc_exists)
    record(
        "maintenance_doc_documents_command_and_tools",
        [],
        missing_tokens,
        doc_exists and len(missing_tokens) == 0,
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
        "task": "R63-T009",
        "exercise": "clock",
        "status": overall_status,
        "inputs": {
            "exercise_dir": "exercises/practice/clock",
            "config_json": "exercises/practice/clock/.meta/config.json",
            "tests_toml": "exercises/practice/clock/.meta/tests.toml",
            "runner": "tools/course_checks/r63-t009.py",
            "maintenance_doc": "docs/maintenance/clock.md",
            "resolved_paths": resolved_paths,
        },
        "expected_vs_actual": {
            "tests_toml": {
                "total_entries": len(toml_data),
                "exclusion_count": len(exclusions),
            },
            "runs": {
                "stub": {
                    "returncode": stub_proc.returncode,
                    "failure_reason": stub_payload.get("failure_reason")
                    if stub_payload
                    else None,
                    "temp_dir_cleaned": stub_payload.get("temp_dir_cleaned")
                    if stub_payload
                    else False,
                    "hashes_identical": stub_hashes_ok,
                },
                "real_reference": {
                    "command": real_payload.get("plain_command")
                    if real_payload
                    else None,
                    "returncode": real_proc.returncode,
                    "plain_stdout": re.sub(
                        r"\s+", " ", real_payload.get("plain_stdout", "")
                    )
                    if real_payload
                    else "",
                    "executed_case_count": real_payload.get("executed_case_count")
                    if real_payload
                    else 0,
                    "top_level_passed": real_top,
                    "subtest_counts_by_top": real_subtest_counts_by_top,
                    "dotfiles_copied": real_payload.get("dotfiles_copied")
                    if real_payload
                    else False,
                    "temp_dir_cleaned": real_payload.get("temp_dir_cleaned")
                    if real_payload
                    else False,
                    "hashes_identical": real_hashes_ok,
                    "learner_hashes": real_payload.get("learner_hashes")
                    if real_payload
                    else {},
                },
                "deliberately_failing_reference": {
                    "returncode": fail_proc.returncode,
                    "failure_reason": fail_payload.get("failure_reason")
                    if fail_payload
                    else None,
                    "failed_test_count": len(fail_payload.get("failed_tests", []))
                    if fail_payload
                    else 0,
                    "temp_dir_cleaned": fail_payload.get("temp_dir_cleaned")
                    if fail_payload
                    else False,
                    "hashes_identical": fail_hashes_ok,
                },
                "empty_test_selection": {
                    "filter": "^$",
                    "returncode": empty_proc.returncode,
                    "raw_go_returncode": empty_payload.get("plain_returncode")
                    if empty_payload
                    else None,
                    "failure_reason": empty_payload.get("failure_reason")
                    if empty_payload
                    else None,
                    "executed_case_count": empty_payload.get("executed_case_count")
                    if empty_payload
                    else None,
                    "temp_dir_cleaned": empty_payload.get("temp_dir_cleaned")
                    if empty_payload
                    else False,
                    "hashes_identical": empty_hashes_ok,
                },
                "interrupted_sigint": {
                    "returncode": interrupt_rc,
                    "saw_scratch_dir": interrupt_saw_scratch_dir,
                    "temp_dir_cleaned": interrupt_temp_cleaned,
                    "hashes_identical": interrupt_hashes_ok,
                },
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
        failing = [item["name"] for item in assertions if not item["passed"]]
        print(
            f"R63-T009 check FAIL: {passed_count}/{len(assertions)} assertions passed; "
            f"failed={failing}",
            file=sys.stderr,
        )
        return 1

    print(
        f"R63-T009 check PASS: {passed_count}/{len(assertions)} assertions passed; "
        f"executed_cases={real_payload.get('executed_case_count')}; "
        f"saved work/R63-T009/results.json"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
