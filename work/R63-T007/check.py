#!/usr/bin/env python3
"""Independent verification script for R63-T007 (series construct & hint study).

Verifies:
  1. Path resolution from exercises/practice/series/.meta/config.json.
  2. exercises/practice/series/.meta/tests.toml (11 entries, 0 exclusions,
     sync header rules).
  3. exercises/practice/series/.docs/hints.md and docs/maintenance/series.md
     document byte vs. rune handling (`s[i:n]`, `len(s)`), the ASCII digit
     micro-example ("49142"), and the contrasting multi-byte pitfall ("①②③")
     without publishing the full reference solution.
  4. Unmodified learner stub fails `go test -count=1 ./...` in a temp copy.
  5. Reference solution (.meta/example.go) passes all 17 subtests (6 TestUnsafeFirst
     + 11 TestAll) in a temporary copy.
  6. Both micro-examples execute in Go via subprocess and their stdout matches
     the published `// Output:` expectations in `.docs/hints.md`.
  7. Working tree learner solution, tests, reference, and tests.toml stay clean.

Saves inputs, expected vs. actual results, and tool versions to
work/R63-T007/results.json and exits non-zero on any failure.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ANCHOR_LINES = [
    "Recreate every description key/value pair",
    "Recreate every reimplements key/value pair, where they exist in problem-specifications",
    "Preserve any other key/value pair",
]

MICRO_EXAMPLE_MAIN_GO = """package main

import (
\t"fmt"
\t"unicode/utf8"
)

func main() {
\ts := "49142"
\tfmt.Println(len(s), s[0:3], utf8.ValidString(s[0:3]))

\tu := "①②③"
\tfmt.Println(len(u), fmt.Sprintf("%q", u[0:2]), utf8.ValidString(u[0:2]))

\trunes := []rune(u)
\tfmt.Println(len(runes), string(runes[0:2]), utf8.ValidString(string(runes[0:2])))
}
"""


def sha256_tree(root: Path) -> dict[str, str]:
    """Return relative-path -> sha256 digest for all files under root."""
    digests: dict[str, str] = {}
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        digests[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digests


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run subprocess command and return CompletedProcess."""
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=False)


def collect_tool_versions(repo_root: Path) -> dict[str, str]:
    """Collect local tool versions and git metadata for audit logging."""
    versions: dict[str, str] = {
        "python3": sys.version.splitlines()[0],
    }
    probes = {
        "go": ["go", "version"],
        "git_branch": ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        "git_commit": ["git", "rev-parse", "HEAD"],
    }
    configlet = repo_root / "bin" / "configlet"
    if configlet.exists():
        probes["configlet"] = [str(configlet), "--version"]

    for name, cmd in probes.items():
        proc = run_cmd(cmd, repo_root)
        if proc.returncode == 0:
            versions[name] = proc.stdout.strip()
        else:
            versions[name] = f"error (rc={proc.returncode}): {proc.stderr.strip()}"
    return versions


def parse_go_test_json(stdout: str) -> tuple[list[str], list[str], list[str]]:
    """Return (passed_tests, failed_tests, skipped_tests) from `go test -json` output."""
    passed: list[str] = []
    failed: list[str] = []
    skipped: list[str] = []
    for line in stdout.splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        test_name = event.get("Test")
        action = event.get("Action")
        if not test_name:
            continue
        if action == "pass":
            passed.append(test_name)
        elif action == "fail":
            failed.append(test_name)
        elif action == "skip":
            skipped.append(test_name)
    return passed, failed, skipped


def check_tests_toml(tests_toml_path: Path, assertions: list[dict]) -> dict:
    """Validate canonical entry count, exclusions, and header anchor lines."""
    toml_text = tests_toml_path.read_text(encoding="utf-8")
    with tests_toml_path.open("rb") as f:
        data = tomllib.load(f)

    entries = {k: v for k, v in data.items() if isinstance(v, dict)}
    exclusions = [u for u, meta in entries.items() if meta.get("include") is False]

    assertions.append({
        "name": "tests_toml_entry_count",
        "expected": 11,
        "actual": len(entries),
        "passed": len(entries) == 11,
    })
    assertions.append({
        "name": "tests_toml_zero_exclusions",
        "expected": 0,
        "actual": len(exclusions),
        "passed": len(exclusions) == 0,
    })

    header_clean = toml_text.replace("`", "")
    has_anchors = all(anchor in header_clean for anchor in ANCHOR_LINES)
    assertions.append({
        "name": "tests_toml_header_documents_anchors",
        "expected": True,
        "actual": has_anchors,
        "passed": has_anchors,
    })

    return {
        "total_entries": len(entries),
        "exclusion_count": len(exclusions),
        "uuids": list(entries.keys()),
    }


def check_docs_and_run_micro_examples(
    example_path: Path, hints_path: Path, maint_path: Path, assertions: list[dict]
) -> dict:
    """Verify docs/hints name the reference construct and run micro-examples via Go."""
    example_text = example_path.read_text(encoding="utf-8")
    construct_in_ref = "s[i:n]" in example_text and "len(s)" in example_text and "s[:n]" in example_text
    assertions.append({
        "name": "byte_slicing_construct_present_in_reference",
        "expected": True,
        "actual": construct_in_ref,
        "passed": construct_in_ref,
    })

    hints_exists = hints_path.is_file()
    maint_exists = maint_path.is_file()
    assertions.append({
        "name": "hints_doc_exists",
        "expected": True,
        "actual": hints_exists,
        "passed": hints_exists,
    })
    assertions.append({
        "name": "maintenance_doc_exists",
        "expected": True,
        "actual": maint_exists,
        "passed": maint_exists,
    })

    hints_text = hints_path.read_text(encoding="utf-8") if hints_exists else ""
    maint_text = maint_path.read_text(encoding="utf-8") if maint_exists else ""

    hints_ok = (
        "s[i:n]" in hints_text
        and "len(s)" in hints_text
        and "49142" in hints_text
        and "①②③" in hints_text
        and "[]rune" in hints_text
        and "for i := 0; n <= len(s); i++" not in hints_text
    )
    assertions.append({
        "name": "hints_doc_explains_construct_examples_and_no_solution_leak",
        "expected": True,
        "actual": hints_ok,
        "passed": hints_ok,
    })

    maint_ok = (
        "s[i:n]" in maint_text
        and "49142" in maint_text
        and "①②③" in maint_text
        and "Rune vs. byte handling" in maint_text
    )
    assertions.append({
        "name": "maintenance_doc_explains_construct_and_pitfall",
        "expected": True,
        "actual": maint_ok,
        "passed": maint_ok,
    })

    hint_outputs = re.findall(r"^// Output:\s*(.+)$", hints_text, re.MULTILINE)
    assertions.append({
        "name": "hints_doc_contains_three_output_lines",
        "expected": 3,
        "actual": len(hint_outputs),
        "passed": len(hint_outputs) == 3,
    })

    with tempfile.TemporaryDirectory(prefix="r63-t007-micro-") as tmp:
        micro_dir = Path(tmp)
        (micro_dir / "go.mod").write_text("module microexample\n\ngo 1.27\n", encoding="utf-8")
        (micro_dir / "main.go").write_text(MICRO_EXAMPLE_MAIN_GO, encoding="utf-8")
        proc = run_cmd(["go", "run", "."], micro_dir)
        actual_lines = proc.stdout.strip().splitlines()

    expected_lines = [
        "5 491 true",
        '9 "\\xe2\\x91" false',
        "3 ①② true",
    ]
    assertions.append({
        "name": "micro_examples_go_run_returncode",
        "expected": 0,
        "actual": proc.returncode,
        "passed": proc.returncode == 0,
    })
    assertions.append({
        "name": "micro_example_outputs_match_expected",
        "expected": expected_lines,
        "actual": actual_lines,
        "passed": actual_lines == expected_lines,
    })
    assertions.append({
        "name": "micro_example_outputs_agree_with_published_hint",
        "expected": hint_outputs,
        "actual": actual_lines,
        "passed": actual_lines == hint_outputs,
    })

    return {
        "hints_doc": "exercises/practice/series/.docs/hints.md",
        "maintenance_doc": "docs/maintenance/series.md",
        "micro_example_expected": expected_lines,
        "micro_example_actual": actual_lines,
        "hint_output_annotations": hint_outputs,
    }


def run_stub_and_reference_tests(
    exercise_dir: Path,
    solution_rel: str,
    test_rels: list[str],
    example_rel: str,
    assertions: list[dict],
) -> tuple[dict, dict]:
    """Verify unmodified stub fails and reference passes all 17 subtests in a scratch copy."""
    with tempfile.TemporaryDirectory(prefix="r63-t007-series-") as tmp:
        scratch_dir = Path(tmp) / "series"
        shutil.copytree(exercise_dir, scratch_dir)

        copied_dotfiles = (scratch_dir / ".meta" / "tests.toml").is_file() and (
            scratch_dir / ".docs" / "instructions.md"
        ).is_file()
        assertions.append({
            "name": "scratch_copy_includes_dotfiles",
            "expected": True,
            "actual": copied_dotfiles,
            "passed": copied_dotfiles,
        })

        # Unmodified stub must fail
        stub_proc = run_cmd(["go", "test", "-count=1", "./..."], scratch_dir)
        stub_out = stub_proc.stdout + stub_proc.stderr
        assertions.append({
            "name": "stub_unmodified_exits_nonzero",
            "expected": True,
            "actual": stub_proc.returncode != 0,
            "passed": stub_proc.returncode != 0,
        })
        assertions.append({
            "name": "stub_unmodified_reports_unimplemented",
            "expected": True,
            "actual": "Please implement the All function" in stub_out or "Please implement the UnsafeFirst function" in stub_out,
            "passed": "Please implement the All function" in stub_out or "Please implement the UnsafeFirst function" in stub_out,
        })

        # Substitute reference only inside temporary copy
        scratch_solution = scratch_dir / solution_rel
        scratch_example = scratch_dir / example_rel
        shutil.copyfile(scratch_example, scratch_solution)
        all_tests_exist = all((scratch_dir / rel).is_file() for rel in test_rels)
        assertions.append({
            "name": "scratch_reference_substituted",
            "expected": True,
            "actual": scratch_solution.read_bytes() == scratch_example.read_bytes() and all_tests_exist,
            "passed": scratch_solution.read_bytes() == scratch_example.read_bytes() and all_tests_exist,
        })

        plain_proc = run_cmd(["go", "test", "-count=1", "./..."], scratch_dir)
        assertions.append({
            "name": "go_test_plain_returncode",
            "expected": 0,
            "actual": plain_proc.returncode,
            "passed": plain_proc.returncode == 0,
        })

        json_proc = run_cmd(["go", "test", "-json", "-count=1", "./..."], scratch_dir)
        assertions.append({
            "name": "go_test_json_returncode",
            "expected": 0,
            "actual": json_proc.returncode,
            "passed": json_proc.returncode == 0,
        })

        passed, failed, skipped = parse_go_test_json(json_proc.stdout)
        top_level = [t for t in passed if "/" not in t]
        subtests = [t for t in passed if "/" in t]
        unsafe_subtests = [t for t in subtests if t.startswith("TestUnsafeFirst/")]
        all_subtests = [t for t in subtests if t.startswith("TestAll/")]

        assertions.append({
            "name": "nonzero_executed_cases",
            "expected": "> 0",
            "actual": len(subtests),
            "passed": len(subtests) > 0,
        })
        assertions.append({
            "name": "top_level_test_count",
            "expected": 2,
            "actual": len(top_level),
            "passed": set(top_level) == {"TestUnsafeFirst", "TestAll"},
        })
        assertions.append({
            "name": "subtest_counts_match_6_and_11",
            "expected": {"TestUnsafeFirst": 6, "TestAll": 11, "total": 17},
            "actual": {
                "TestUnsafeFirst": len(unsafe_subtests),
                "TestAll": len(all_subtests),
                "total": len(subtests),
            },
            "passed": len(unsafe_subtests) == 6 and len(all_subtests) == 11 and len(subtests) == 17,
        })
        assertions.append({
            "name": "zero_failed_or_skipped",
            "expected": {"failed": 0, "skipped": 0},
            "actual": {"failed": len(failed), "skipped": len(skipped)},
            "passed": len(failed) == 0 and len(skipped) == 0,
        })

        stub_summary = {
            "stub_command": "go test -count=1 ./...",
            "stub_returncode": stub_proc.returncode,
            "stub_panic_detected": "Please implement the" in stub_out,
        }
        ref_summary = {
            "plain_command": "go test -count=1 ./...",
            "plain_returncode": plain_proc.returncode,
            "plain_stdout": plain_proc.stdout.strip(),
            "json_command": "go test -json -count=1 ./...",
            "json_returncode": json_proc.returncode,
            "top_level_passed": top_level,
            "subtests_passed": subtests,
            "executed_case_count": len(subtests),
            "failed_tests": failed,
            "skipped_tests": skipped,
        }
        return stub_summary, ref_summary


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    work_dir = Path(__file__).resolve().parent
    exercise_dir = repo_root / "exercises" / "practice" / "series"
    hints_path = exercise_dir / ".docs" / "hints.md"
    maint_path = repo_root / "docs" / "maintenance" / "series.md"

    before_tree = sha256_tree(exercise_dir)
    assertions: list[dict] = []

    config_path = exercise_dir / ".meta" / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    files_cfg = config["files"]
    solution_rel = files_cfg["solution"][0]
    test_rels = files_cfg["test"]
    example_rel = files_cfg.get("example", files_cfg.get("exemplar"))[0]

    for label, rel in [("solution", solution_rel), ("example", example_rel)] + [
        (f"test_{i}", r) for i, r in enumerate(test_rels)
    ]:
        exists = (exercise_dir / rel).is_file()
        assertions.append({
            "name": f"resolved_{label}_exists",
            "expected": True,
            "actual": exists,
            "passed": exists,
        })

    toml_summary = check_tests_toml(exercise_dir / ".meta" / "tests.toml", assertions)
    micro_summary = check_docs_and_run_micro_examples(
        exercise_dir / example_rel, hints_path, maint_path, assertions
    )
    stub_summary, ref_summary = run_stub_and_reference_tests(
        exercise_dir, solution_rel, test_rels, example_rel, assertions
    )

    after_tree = sha256_tree(exercise_dir)
    working_tree_unchanged = before_tree == after_tree
    assertions.append({
        "name": "exercise_working_tree_unchanged_by_check",
        "expected": True,
        "actual": working_tree_unchanged,
        "passed": working_tree_unchanged,
    })

    git_proc = run_cmd(
        [
            "git",
            "status",
            "--porcelain",
            "--",
            "exercises/practice/series/series.go",
            "exercises/practice/series/series_test.go",
            "exercises/practice/series/first_test.go",
            "exercises/practice/series/asktoomuch_test.go",
            "exercises/practice/series/cases_test.go",
            "exercises/practice/series/.meta/example.go",
            "exercises/practice/series/.meta/tests.toml",
        ],
        repo_root,
    )
    git_clean = git_proc.returncode == 0 and git_proc.stdout.strip() == ""
    assertions.append({
        "name": "git_learner_tests_and_reference_clean",
        "expected": "",
        "actual": git_proc.stdout.strip(),
        "passed": git_clean,
    })

    failed_assertions = [a for a in assertions if not a["passed"]]
    overall_passed = len(failed_assertions) == 0

    report = {
        "task": "R63-T007",
        "exercise": "series",
        "status": "pass" if overall_passed else "fail",
        "inputs": {
            "exercise_dir": "exercises/practice/series",
            "config_json": "exercises/practice/series/.meta/config.json",
            "tests_toml": "exercises/practice/series/.meta/tests.toml",
            "resolved_paths": {
                "solution": solution_rel,
                "test": test_rels,
                "example": example_rel,
            },
            "selected_construct": "rune versus byte handling (len(s) and s[i:n])",
            "micro_example_inputs": ["49142", "①②③"],
        },
        "expected_vs_actual": {
            "tests_toml": toml_summary,
            "micro_examples": micro_summary,
            "stub": stub_summary,
            "reference": ref_summary,
            "assertions_summary": {
                "total": len(assertions),
                "passed": len(assertions) - len(failed_assertions),
                "failed": len(failed_assertions),
            },
            "assertions": assertions,
        },
        "tool_versions": collect_tool_versions(repo_root),
    }

    output_path = work_dir / "results.json"
    output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(
        f"R63-T007 check {report['status'].upper()}: "
        f"{report['expected_vs_actual']['assertions_summary']['passed']}/"
        f"{report['expected_vs_actual']['assertions_summary']['total']} assertions passed; "
        f"executed_cases={ref_summary['executed_case_count']}; "
        f"saved {output_path.relative_to(repo_root)}"
    )

    if not overall_passed:
        for item in failed_assertions:
            print(f"FAILED: {item['name']} expected={item['expected']} actual={item['actual']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
