#!/usr/bin/env python3
"""Verification script for R63-T010 (exercises/practice/binary-search).

Resolves paths from `exercises/practice/binary-search/.meta/config.json`, copies the
exercise including dotfiles to an isolated temporary directory, confirms the learner
stub fails while `.meta/example.go` passes `go test -count=1 ./...` across all 11
canonical cases, reproduces every decision-table row and outside-contract probe against
the reference inside the scratch copy, checks `.docs/hints.md` and
`docs/maintenance/binary-search.md`, saves `work/R63-T010/results.json`, and exits
non-zero on any failure.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from typing import Any

EXPECTED_DECISION_TABLE = [
    {
        "description": "finds a value in an array with one element",
        "condition": "single element equals key",
        "input_list": [6],
        "input_key": 6,
        "expected": 0,
        "canonical_err": "",
    },
    {
        "description": "finds a value in the middle of an array",
        "condition": "initial midpoint matches key",
        "input_list": [1, 3, 4, 6, 8, 9, 11],
        "input_key": 6,
        "expected": 3,
        "canonical_err": "",
    },
    {
        "description": "finds a value at the beginning of an array",
        "condition": "leftmost element matches key",
        "input_list": [1, 3, 4, 6, 8, 9, 11],
        "input_key": 1,
        "expected": 0,
        "canonical_err": "",
    },
    {
        "description": "finds a value at the end of an array",
        "condition": "rightmost element matches key",
        "input_list": [1, 3, 4, 6, 8, 9, 11],
        "input_key": 11,
        "expected": 6,
        "canonical_err": "",
    },
    {
        "description": "finds a value in an array of odd length",
        "condition": "odd-length ascending slice with present key",
        "input_list": [1, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377, 634],
        "input_key": 144,
        "expected": 9,
        "canonical_err": "",
    },
    {
        "description": "finds a value in an array of even length",
        "condition": "even-length ascending slice with present key",
        "input_list": [1, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377],
        "input_key": 21,
        "expected": 5,
        "canonical_err": "",
    },
    {
        "description": "identifies that a value is not included in the array",
        "condition": "absent key inside min..max bounds",
        "input_list": [1, 3, 4, 6, 8, 9, 11],
        "input_key": 7,
        "expected": -1,
        "canonical_err": "value not in array",
    },
    {
        "description": "a value smaller than the array's smallest value is not found",
        "condition": "key smaller than list[0]",
        "input_list": [1, 3, 4, 6, 8, 9, 11],
        "input_key": 0,
        "expected": -1,
        "canonical_err": "value not in array",
    },
    {
        "description": "a value larger than the array's largest value is not found",
        "condition": "key larger than list[len-1]",
        "input_list": [1, 3, 4, 6, 8, 9, 11],
        "input_key": 13,
        "expected": -1,
        "canonical_err": "value not in array",
    },
    {
        "description": "nothing is found in an empty array",
        "condition": "empty slice (len == 0)",
        "input_list": [],
        "input_key": 1,
        "expected": -1,
        "canonical_err": "value not in array",
    },
    {
        "description": "nothing is found when the left and right bounds cross",
        "condition": "bounds cross (left > right)",
        "input_list": [1, 2],
        "input_key": 0,
        "expected": -1,
        "canonical_err": "value not in array",
    },
]

OUTSIDE_CONTRACT_PROBES = [
    {
        "name": "unsorted_slice",
        "go_list_expr": "[]int{3, 1, 2}",
        "input_key": 3,
        "expected_reference_observation": -1,
        "contract_note": "Unsorted input violates precondition; spec imposes no sort/coercion or error.",
    },
    {
        "name": "duplicate_values",
        "go_list_expr": "[]int{1, 2, 2, 2, 3}",
        "input_key": 2,
        "expected_reference_observation": 2,
        "contract_note": "Tie-breaking among duplicate indices is unspecified by the contract.",
    },
    {
        "name": "nil_slice",
        "go_list_expr": "[]int(nil)",
        "input_key": 1,
        "expected_reference_observation": -1,
        "contract_note": "nil slice has len == 0 and evaluates identically to []int{}.",
    },
]


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def snapshot_tree(root: Path) -> dict[str, str]:
    digests: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            rel = path.relative_to(root).as_posix()
            digests[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digests


def resolve_config_files(exercise_dir: Path) -> dict[str, list[str]]:
    ex_root = exercise_dir.resolve()
    cfg_path = ex_root / ".meta" / "config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    files_obj = cfg["files"]
    resolved: dict[str, list[str]] = {}
    for role in ("solution", "test", "example", "editor"):
        entries = files_obj.get(role, [])
        if role in ("solution", "test", "example") and not entries:
            raise RuntimeError(f"Missing required config role files.{role}")
        out: list[str] = []
        for entry in entries:
            posix = PurePosixPath(entry)
            if posix.is_absolute() or ".." in posix.parts:
                raise RuntimeError(f"Disallowed config path {entry!r} in files.{role}")
            target = (ex_root / entry).resolve()
            target.relative_to(ex_root)
            if not target.is_file():
                raise RuntimeError(f"Declared file missing: {target}")
            out.append(target.relative_to(ex_root).as_posix())
        resolved[role] = out
    return resolved


def parse_cases_test(cases_path: Path) -> list[dict[str, Any]]:
    text = cases_path.read_text(encoding="utf-8")
    pattern = re.compile(
        r'description:\s*"([^"]+)",\s*'
        r"inputList:\s*\[\]int\{([^}]*)\},\s*"
        r"inputKey:\s*(-?\d+),\s*"
        r"expectedKey:\s*(-?\d+),\s*"
        r'err:\s*"([^"]*)",',
        re.MULTILINE,
    )
    parsed: list[dict[str, Any]] = []
    for match in pattern.finditer(text):
        desc, raw_list, raw_key, raw_exp, err_msg = match.groups()
        nums = [int(part.strip()) for part in raw_list.split(",") if part.strip()]
        parsed.append(
            {
                "description": desc,
                "input_list": nums,
                "input_key": int(raw_key),
                "expected": int(raw_exp),
                "canonical_err": err_msg,
            }
        )
    return parsed


def parse_go_test_json(stdout: str) -> dict[str, Any]:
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


def build_probe_program(root_dir: Path) -> str:
    canonical_lines = []
    for row in EXPECTED_DECISION_TABLE:
        elems = ", ".join(str(x) for x in row["input_list"])
        canonical_lines.append(
            f'\t\t{{"{row["description"]}", []int{{{elems}}}, {row["input_key"]}, {row["expected"]}}},'
        )
    probe_lines = []
    for probe in OUTSIDE_CONTRACT_PROBES:
        probe_lines.append(
            f'\t\t{{"{probe["name"]}", {probe["go_list_expr"]}, {probe["input_key"]}, {probe["expected_reference_observation"]}}},'
        )
    return "\n".join(
        [
            "package binarysearch",
            "",
            'import "fmt"',
            'import "testing"',
            "",
            "func TestR63T010ContractProbes(t *testing.T) {",
            "\tcanonical := []struct {",
            "\t\tdesc string",
            "\t\tlist []int",
            "\t\tkey  int",
            "\t\twant int",
            "\t}{",
            *canonical_lines,
            "\t}",
            "\tfor _, tc := range canonical {",
            "\t\tgot := SearchInts(tc.list, tc.key)",
            '\t\tfmt.Printf("CANONICAL|%s|%d|%d\\n", tc.desc, tc.want, got)',
            "\t\tif got != tc.want {",
            '\t\t\tt.Fatalf("%s: got %d want %d", tc.desc, got, tc.want)',
            "\t\t}",
            "\t}",
            "\tprobes := []struct {",
            "\t\tname string",
            "\t\tlist []int",
            "\t\tkey  int",
            "\t\twant int",
            "\t}{",
            *probe_lines,
            "\t}",
            "\tfor _, p := range probes {",
            "\t\tgot := SearchInts(p.list, p.key)",
            '\t\tfmt.Printf("PROBE|%s|%d|%d\\n", p.name, p.want, got)',
            "\t\tif got != p.want {",
            '\t\t\tt.Fatalf("probe %s: got %d want %d", p.name, got, p.want)',
            "\t\t}",
            "\t}",
            "}",
            "",
        ]
    )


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
    ex_dir = root / "exercises" / "practice" / "binary-search"
    tests_toml_path = ex_dir / ".meta" / "tests.toml"
    cases_test_path = ex_dir / "cases_test.go"
    hints_path = ex_dir / ".docs" / "hints.md"
    maint_path = root / "docs" / "maintenance" / "binary-search.md"
    out_dir = root / "work" / "R63-T010"
    out_dir.mkdir(parents=True, exist_ok=True)
    results_path = out_dir / "results.json"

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

    # 1. Resolve config.json files
    resolved = resolve_config_files(ex_dir)
    expected_resolved = {
        "solution": ["binary_search.go"],
        "test": ["binary_search_test.go", "cases_test.go"],
        "example": [".meta/example.go"],
        "editor": [],
    }
    record("resolved_config_paths", expected_resolved, resolved, resolved == expected_resolved)

    # 2. Verify tests.toml & cases_test.go vs decision table
    toml_raw = tests_toml_path.read_text(encoding="utf-8")
    toml_data = tomllib.loads(toml_raw)
    exclusions = [u for u, meta in toml_data.items() if meta.get("include", True) is False]
    toml_descriptions = [meta["description"] for meta in toml_data.values()]
    has_header_comment_line = 'so comments can be added in a "comment" key.' in toml_raw

    parsed_cases = parse_cases_test(cases_test_path)
    expected_cases_comparable = [
        {
            "description": r["description"],
            "input_list": r["input_list"],
            "input_key": r["input_key"],
            "expected": r["expected"],
            "canonical_err": r["canonical_err"],
        }
        for r in EXPECTED_DECISION_TABLE
    ]

    record("tests_toml_entry_count", 11, len(toml_data), len(toml_data) == 11)
    record("tests_toml_zero_exclusions", 0, len(exclusions), len(exclusions) == 0)
    record("tests_toml_header_comment_present", True, has_header_comment_line, has_header_comment_line)
    record(
        "decision_table_matches_tests_toml_descriptions",
        toml_descriptions,
        [r["description"] for r in EXPECTED_DECISION_TABLE],
        toml_descriptions == [r["description"] for r in EXPECTED_DECISION_TABLE],
    )
    record(
        "decision_table_matches_exact_cases_test_inputs_and_outcomes",
        expected_cases_comparable,
        parsed_cases,
        parsed_cases == expected_cases_comparable,
    )

    # 3. Verify hints.md & maintenance doc
    hints_exists = hints_path.is_file()
    hints_text = hints_path.read_text(encoding="utf-8") if hints_exists else ""
    maint_exists = maint_path.is_file()
    maint_text = maint_path.read_text(encoding="utf-8") if maint_exists else ""

    missing_in_hints = [
        row["description"]
        for row in EXPECTED_DECISION_TABLE
        if row["description"] not in hints_text
    ]
    missing_in_maint = [
        row["description"]
        for row in EXPECTED_DECISION_TABLE
        if row["description"] not in maint_text
    ]
    hints_covers_contract = (
        "SearchInts(list []int, key int) int" in hints_text
        and "-1" in hints_text
        and "value not in array" in hints_text
        and "Unsorted" in hints_text
        and "Duplicate" in hints_text
        and "for i, j := 0, len(s)-1" not in hints_text
    )
    maint_covers_contract = (
        "python3 work/R63-T010/check.py" in maint_text
        and "Unsorted input" in maint_text
        and "Duplicate elements" in maint_text
    )
    record("hints_doc_exists", True, hints_exists, hints_exists)
    record("maintenance_doc_exists", True, maint_exists, maint_exists)
    record(
        "hints_doc_covers_all_11_cases_and_contract",
        {"missing": [], "contract": True},
        {"missing": missing_in_hints, "contract": hints_covers_contract},
        hints_exists and not missing_in_hints and hints_covers_contract,
    )
    record(
        "maintenance_doc_covers_all_11_cases_and_contract",
        {"missing": [], "contract": True},
        {"missing": missing_in_maint, "contract": maint_covers_contract},
        maint_exists and not missing_in_maint and maint_covers_contract,
    )

    # 4. Scratch execution: stub failure, reference pass (`go test -count=1 ./...`), and contract probe reproduction
    stub_returncode: int | None = None
    stub_panic_detected = False
    plain_returncode: int | None = None
    plain_stdout = ""
    json_returncode: int | None = None
    parsed_json: dict[str, Any] = {}
    probe_returncode: int | None = None
    canonical_reproduced: list[dict[str, Any]] = []
    outside_probes_reproduced: list[dict[str, Any]] = []
    scratch_dotfiles_copied = False
    scratch_reference_substituted = False

    solution_rel = resolved["solution"][0]
    example_rel = resolved["example"][0]

    with tempfile.TemporaryDirectory(prefix="r63-t010-binary-search-") as td:
        scratch = Path(td) / "binary-search"
        shutil.copytree(ex_dir, scratch, symlinks=True)
        scratch_dotfiles_copied = (
            (scratch / ".meta" / "config.json").is_file()
            and (scratch / ".meta" / "example.go").is_file()
            and (scratch / ".meta" / "tests.toml").is_file()
            and (scratch / ".docs" / "instructions.md").is_file()
            and (scratch / ".docs" / "hints.md").is_file()
        )

        # 4a. Unmodified stub
        stub_proc = subprocess.run(
            ["go", "test", "-count=1", "./..."],
            cwd=scratch,
            capture_output=True,
            text=True,
            check=False,
        )
        stub_returncode = stub_proc.returncode
        stub_panic_detected = "Please implement the SearchInts function" in (
            stub_proc.stdout + "\n" + stub_proc.stderr
        )

        # 4b. Substitute reference inside scratch copy only
        shutil.copyfile(scratch / example_rel, scratch / solution_rel)
        scratch_reference_substituted = (
            (scratch / solution_rel).read_bytes() == (ex_dir / example_rel).read_bytes()
        )

        plain_proc = subprocess.run(
            ["go", "test", "-count=1", "./..."],
            cwd=scratch,
            capture_output=True,
            text=True,
            check=False,
        )
        plain_returncode = plain_proc.returncode
        plain_stdout = re.sub(r"\s+", " ", plain_proc.stdout.strip())

        json_proc = subprocess.run(
            ["go", "test", "-json", "-count=1", "./..."],
            cwd=scratch,
            capture_output=True,
            text=True,
            check=False,
        )
        json_returncode = json_proc.returncode
        parsed_json = parse_go_test_json(json_proc.stdout)

        # 4c. Reproduce all 11 canonical decision-table cases + 3 outside-contract probes
        probe_file = scratch / "r63_t010_probe_test.go"
        probe_file.write_text(build_probe_program(scratch), encoding="utf-8")
        probe_proc = subprocess.run(
            ["go", "test", "-v", "-count=1", "-run", "^TestR63T010ContractProbes$", "."],
            cwd=scratch,
            capture_output=True,
            text=True,
            check=False,
        )
        probe_returncode = probe_proc.returncode
        for line in probe_proc.stdout.splitlines():
            if line.startswith("CANONICAL|"):
                _, desc, want_s, got_s = line.split("|", 3)
                canonical_reproduced.append(
                    {
                        "description": desc,
                        "expected": int(want_s),
                        "actual": int(got_s),
                        "matched": int(want_s) == int(got_s),
                    }
                )
            elif line.startswith("PROBE|"):
                _, name, want_s, got_s = line.split("|", 3)
                outside_probes_reproduced.append(
                    {
                        "probe": name,
                        "expected_observation": int(want_s),
                        "actual_observation": int(got_s),
                        "matched": int(want_s) == int(got_s),
                    }
                )

    record("scratch_copy_includes_dotfiles", True, scratch_dotfiles_copied, scratch_dotfiles_copied)
    record("stub_unmodified_exits_nonzero", True, stub_returncode != 0, stub_returncode != 0)
    record("stub_unmodified_reports_unimplemented", True, stub_panic_detected, stub_panic_detected)
    record("scratch_reference_substituted", True, scratch_reference_substituted, scratch_reference_substituted)
    record("go_test_plain_returncode", 0, plain_returncode, plain_returncode == 0)
    record("go_test_json_returncode", 0, json_returncode, json_returncode == 0)

    executed_count = parsed_json.get("executed_case_count", 0)
    record(
        "nonzero_executed_cases",
        11,
        executed_count,
        isinstance(executed_count, int) and executed_count == 11 and executed_count > 0,
    )
    record(
        "top_level_test_passes",
        ["TestSearchInts"],
        parsed_json.get("top_level_passed", []),
        parsed_json.get("top_level_passed") == ["TestSearchInts"],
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
    record(
        "canonical_decision_table_reproduced_in_scratch",
        True,
        probe_returncode == 0
        and len(canonical_reproduced) == 11
        and all(item["matched"] for item in canonical_reproduced),
        probe_returncode == 0
        and len(canonical_reproduced) == 11
        and all(item["matched"] for item in canonical_reproduced),
    )
    record(
        "outside_contract_probes_reproduced_in_scratch",
        True,
        probe_returncode == 0
        and len(outside_probes_reproduced) == 3
        and all(item["matched"] for item in outside_probes_reproduced),
        probe_returncode == 0
        and len(outside_probes_reproduced) == 3
        and all(item["matched"] for item in outside_probes_reproduced),
    )

    # 5. Working tree & canonical instructions unchanged
    after_snapshot = snapshot_tree(ex_dir)
    git_non_hint = subprocess.run(
        [
            "git",
            "status",
            "--porcelain",
            "--",
            "exercises/practice/binary-search",
            ":(exclude)exercises/practice/binary-search/.docs/hints.md",
        ],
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
        "stub_tests_reference_and_instructions_clean_in_git",
        "",
        git_non_hint.stdout.strip(),
        git_non_hint.returncode == 0 and git_non_hint.stdout.strip() == "",
    )

    passed_count = sum(1 for item in assertions if item["passed"])
    failed_count = len(assertions) - passed_count
    overall_status = "pass" if failed_count == 0 else "fail"

    report = {
        "task": "R63-T010",
        "exercise": "binary-search",
        "status": overall_status,
        "inputs": {
            "exercise_dir": "exercises/practice/binary-search",
            "config_json": "exercises/practice/binary-search/.meta/config.json",
            "tests_toml": "exercises/practice/binary-search/.meta/tests.toml",
            "hints_doc": "exercises/practice/binary-search/.docs/hints.md",
            "maintenance_doc": "docs/maintenance/binary-search.md",
            "resolved_paths": resolved,
            "decision_table": EXPECTED_DECISION_TABLE,
            "outside_contract_probes": OUTSIDE_CONTRACT_PROBES,
        },
        "expected_vs_actual": {
            "tests_toml": {
                "total_entries": len(toml_data),
                "exclusion_count": len(exclusions),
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
                "plain_stdout": plain_stdout,
                "json_command": "go test -json -count=1 ./...",
                "json_returncode": json_returncode,
                **parsed_json,
            },
            "contract_reproduction": {
                "probe_returncode": probe_returncode,
                "canonical_results": canonical_reproduced,
                "outside_contract_results": outside_probes_reproduced,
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
        failing = [a["name"] for a in assertions if not a["passed"]]
        print(
            f"R63-T010 check FAIL: {passed_count}/{len(assertions)} assertions passed; "
            f"failed={failing}",
            file=sys.stderr,
        )
        return 1

    print(
        f"R63-T010 check PASS: {passed_count}/{len(assertions)} assertions passed; "
        f"executed_cases={executed_count}; saved work/R63-T010/results.json"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
