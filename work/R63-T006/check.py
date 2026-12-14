#!/usr/bin/env python3
"""Independent verification script for R63-T006 (parallel-letter-frequency).

Compares the maintained reference (.meta/example.go) with an independently
written bounded-worker-pool alternative (work/R63-T006/inputs/alternative.go):
  1. Resolves solution/test/example paths from .meta/config.json.
  2. Verifies .meta/tests.toml (13 entries, 0 exclusions), .docs/hints.md,
     and docs/maintenance/parallel-letter-frequency.md.
  3. Verifies the unmodified learner stub fails `go test -count=1 ./...`.
  4. Runs `go test -count=1 ./...`, `go test -json -count=1 ./...`, and a
     13-case output probe (verifying the named `"large texts"` excerpt
     containing `s the result of forty years underground!...`) on BOTH the
     reference and the alternative in isolated temporary copies, plus `-race`
     on the alternative and `BenchmarkConcurrentFrequency` allocation probes.
  5. Asserts both implementations produce identical FreqMap outputs on all 13
     cases, and exits non-zero on zero-test runs, non-zero child exits, or any
     assertion failure.

Saves inputs, expected vs. actual results, and tool versions to
work/R63-T006/results.json without modifying the working tree.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

NAMED_EXCERPT = (
    "s the result of forty years underground! Allow me to indulge my fancy. "
    "You see, gentlemen, reason is an excellent thing,\nthere"
)

PROBE_TEST_GO = """package parallelletterfrequency

import (
\t"encoding/json"
\t"fmt"
\t"strings"
\t"testing"
)

func TestProbeAllCases(t *testing.T) {
\ttype caseOut struct {
\t\tDescription string         `json:"description"`
\t\tHasExcerpt  bool           `json:"has_excerpt"`
\t\tCounts      map[string]int `json:"counts"`
\t}
\texcerpt := "s the result of forty years underground! Allow me to indulge my fancy. You see, gentlemen, reason is an excellent thing,\\nthere"
\tvar out []caseOut
\tfor _, tc := range testCases {
\t\tfreq := ConcurrentFrequency(tc.input)
\t\tcounts := make(map[string]int, len(freq))
\t\tfor r, n := range freq {
\t\t\tcounts[fmt.Sprintf("U+%04X:%c", r, r)] = n
\t\t}
\t\thasExcerpt := false
\t\tfor _, s := range tc.input {
\t\t\tif strings.Contains(s, excerpt) {
\t\t\t\thasExcerpt = true
\t\t\t\tbreak
\t\t\t}
\t\t}
\t\tout = append(out, caseOut{
\t\t\tDescription: tc.description,
\t\t\tHasExcerpt:  hasExcerpt,
\t\t\tCounts:      counts,
\t\t})
\t}
\tb, err := json.Marshal(out)
\tif err != nil {
\t\tt.Fatalf("json.Marshal: %v", err)
\t}
\tt.Logf("PROBE_JSON:%s", b)
}
"""

BENCH_LINE_RE = re.compile(
    r"^BenchmarkConcurrentFrequency-\d+\s+\d+\s+([0-9.]+)\s+ns/op\s+(\d+)\s+B/op\s+(\d+)\s+allocs/op$"
)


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


def check_tests_toml_and_cases(
    tests_toml_path: Path, cases_path: Path, assertions: list[dict]
) -> dict:
    """Verify tests.toml counts/exclusions and presence of the named excerpt in cases_test.go."""
    with tests_toml_path.open("rb") as f:
        data = tomllib.load(f)

    entries = {k: v for k, v in data.items() if isinstance(v, dict)}
    exclusions = [u for u, meta in entries.items() if meta.get("include") is False]

    assertions.append({
        "name": "tests_toml_entry_count",
        "expected": 13,
        "actual": len(entries),
        "passed": len(entries) == 13,
    })
    assertions.append({
        "name": "tests_toml_zero_exclusions",
        "expected": 0,
        "actual": len(exclusions),
        "passed": len(exclusions) == 0,
    })

    cases_text = cases_path.read_text(encoding="utf-8")
    escaped_excerpt = NAMED_EXCERPT.replace("\n", "\\n")
    has_named_excerpt = escaped_excerpt in cases_text
    assertions.append({
        "name": "cases_test_contains_named_forty_years_excerpt",
        "expected": True,
        "actual": has_named_excerpt,
        "passed": has_named_excerpt,
    })

    return {
        "total_entries": len(entries),
        "exclusion_count": len(exclusions),
        "uuids": list(entries.keys()),
    }


def check_docs_and_alternative_structure(
    example_path: Path,
    alt_path: Path,
    hints_path: Path,
    maint_path: Path,
    assertions: list[dict],
) -> dict:
    """Verify alternative is genuinely distinct and docs/hints meet task requirements."""
    ref_text = example_path.read_text(encoding="utf-8")
    alt_text = alt_path.read_text(encoding="utf-8")

    # Distinct concurrency/representation: bounded GOMAXPROCS worker pool + atomic + unicode.ToLower, no chan FreqMap
    alt_is_distinct = (
        "runtime.GOMAXPROCS" in alt_text
        and "atomic.Int64" in alt_text
        and "unicode.ToLower" in alt_text
        and "chan FreqMap" not in alt_text
        and "chan FreqMap" in ref_text
    )
    assertions.append({
        "name": "alternative_uses_distinct_control_flow_and_representation",
        "expected": True,
        "actual": alt_is_distinct,
        "passed": alt_is_distinct,
    })

    gofmt_proc = run_cmd(["gofmt", "-l", str(alt_path)], alt_path.parent)
    gofmt_clean = gofmt_proc.returncode == 0 and gofmt_proc.stdout.strip() == ""
    assertions.append({
        "name": "alternative_gofmt_clean",
        "expected": "",
        "actual": gofmt_proc.stdout.strip(),
        "passed": gofmt_clean,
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
        "forty years underground" in hints_text
        and "many small texts" in hints_text
        and ("trade-off" in hints_text.lower() or "tradeoff" in hints_text.lower())
        and "func ConcurrentFrequency(texts []string)" not in hints_text
        and "wg.Add(len(texts))" not in hints_text
        and "atomic.Int64" not in hints_text
    )
    assertions.append({
        "name": "hints_doc_has_worked_example_tradeoff_and_no_solution_leak",
        "expected": True,
        "actual": hints_ok,
        "passed": hints_ok,
    })

    maint_ok = (
        "forty years underground" in maint_text
        and "many small texts" in maint_text
        and "GOMAXPROCS" in maint_text
        and "chan FreqMap" in maint_text
    )
    assertions.append({
        "name": "maintenance_doc_compares_both_implementations",
        "expected": True,
        "actual": maint_ok,
        "passed": maint_ok,
    })

    return {
        "hints_doc": "exercises/practice/parallel-letter-frequency/.docs/hints.md",
        "maintenance_doc": "docs/maintenance/parallel-letter-frequency.md",
        "alternative_source": "work/R63-T006/inputs/alternative.go",
    }


def run_stub_check(exercise_dir: Path, assertions: list[dict]) -> dict:
    """Confirm unmodified learner stub in a scratch copy exits non-zero."""
    with tempfile.TemporaryDirectory(prefix="r63-t006-stub-") as tmp:
        scratch_dir = Path(tmp) / "parallel-letter-frequency"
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
            "actual": "Implement the ConcurrentFrequency function" in stub_out,
            "passed": "Implement the ConcurrentFrequency function" in stub_out,
        })

        return {
            "stub_command": "go test -count=1 ./...",
            "stub_returncode": stub_proc.returncode,
            "stub_panic_detected": "Implement the ConcurrentFrequency function" in stub_out,
        }


def run_impl_checks(
    exercise_dir: Path,
    solution_rel: str,
    test_rels: list[str],
    impl_path: Path,
    label: str,
    run_race: bool,
    assertions: list[dict],
) -> tuple[dict, list[dict]]:
    """Run go test, probe outputs across all 13 cases, and collect 3 benchmark runs."""
    with tempfile.TemporaryDirectory(prefix=f"r63-t006-{label}-") as tmp:
        scratch_dir = Path(tmp) / "parallel-letter-frequency"
        shutil.copytree(exercise_dir, scratch_dir)

        scratch_solution = scratch_dir / solution_rel
        shutil.copyfile(impl_path, scratch_solution)
        all_tests_exist = all((scratch_dir / rel).is_file() for rel in test_rels)
        assertions.append({
            "name": f"{label}_scratch_substituted",
            "expected": True,
            "actual": scratch_solution.read_bytes() == impl_path.read_bytes() and all_tests_exist,
            "passed": scratch_solution.read_bytes() == impl_path.read_bytes() and all_tests_exist,
        })

        plain_proc = run_cmd(["go", "test", "-count=1", "./..."], scratch_dir)
        assertions.append({
            "name": f"{label}_go_test_plain_returncode",
            "expected": 0,
            "actual": plain_proc.returncode,
            "passed": plain_proc.returncode == 0,
        })

        json_proc = run_cmd(["go", "test", "-json", "-count=1", "./..."], scratch_dir)
        assertions.append({
            "name": f"{label}_go_test_json_returncode",
            "expected": 0,
            "actual": json_proc.returncode,
            "passed": json_proc.returncode == 0,
        })

        passed, failed, skipped = parse_go_test_json(json_proc.stdout)
        top_level = [t for t in passed if "/" not in t]
        subtests = [t for t in passed if "/" in t]

        assertions.append({
            "name": f"{label}_nonzero_executed_cases",
            "expected": "> 0",
            "actual": len(subtests),
            "passed": len(subtests) > 0,
        })
        assertions.append({
            "name": f"{label}_top_level_and_subtest_counts",
            "expected": {"top_level": 1, "subtests": 13},
            "actual": {"top_level": len(top_level), "subtests": len(subtests)},
            "passed": top_level == ["TestCalculateFrequencies"] and len(subtests) == 13,
        })
        assertions.append({
            "name": f"{label}_large_texts_subtest_passed",
            "expected": True,
            "actual": "TestCalculateFrequencies/large_texts" in subtests,
            "passed": "TestCalculateFrequencies/large_texts" in subtests,
        })
        assertions.append({
            "name": f"{label}_zero_failed_or_skipped",
            "expected": {"failed": 0, "skipped": 0},
            "actual": {"failed": len(failed), "skipped": len(skipped)},
            "passed": len(failed) == 0 and len(skipped) == 0,
        })

        race_rc = None
        if run_race:
            race_proc = run_cmd(["go", "test", "-race", "-count=1", "./..."], scratch_dir)
            race_rc = race_proc.returncode
            assertions.append({
                "name": f"{label}_go_test_race_passed",
                "expected": 0,
                "actual": race_rc,
                "passed": race_rc == 0,
            })

        # Probe outputs on all 13 cases
        (scratch_dir / "probe_test.go").write_text(PROBE_TEST_GO, encoding="utf-8")
        probe_proc = run_cmd(
            ["go", "test", "-v", "-count=1", "-run", "^TestProbeAllCases$", "./..."],
            scratch_dir,
        )
        probed_cases: list[dict] = []
        for line in probe_proc.stdout.splitlines():
            if "PROBE_JSON:" in line:
                probed_cases = json.loads(line.split("PROBE_JSON:", 1)[1].strip())
                break

        has_excerpt_case = any(
            c.get("description") == "large texts" and c.get("has_excerpt") for c in probed_cases
        )
        assertions.append({
            "name": f"{label}_probe_verified_all_13_and_named_excerpt",
            "expected": {"returncode": 0, "count": 13, "has_excerpt": True},
            "actual": {
                "returncode": probe_proc.returncode,
                "count": len(probed_cases),
                "has_excerpt": has_excerpt_case,
            },
            "passed": probe_proc.returncode == 0 and len(probed_cases) == 13 and has_excerpt_case,
        })

        # Remove probe_test.go before benchmarking ConcurrentFrequency
        (scratch_dir / "probe_test.go").unlink()
        bench_proc = run_cmd(
            [
                "go",
                "test",
                "-run=^$",
                "-bench=^BenchmarkConcurrentFrequency$",
                "-benchmem",
                "-benchtime=50ms",
                "-count=3",
                "./...",
            ],
            scratch_dir,
        )
        ns_samples: list[float] = []
        b_samples: list[int] = []
        alloc_samples: list[int] = []
        for line in bench_proc.stdout.splitlines():
            m = BENCH_LINE_RE.match(line.strip())
            if m:
                ns_samples.append(float(m.group(1)))
                b_samples.append(int(m.group(2)))
                alloc_samples.append(int(m.group(3)))

        assertions.append({
            "name": f"{label}_benchmark_recorded",
            "expected": {"returncode": 0, "samples": 3},
            "actual": {"returncode": bench_proc.returncode, "samples": len(ns_samples)},
            "passed": bench_proc.returncode == 0 and len(ns_samples) == 3,
        })

        summary = {
            "plain_command": "go test -count=1 ./...",
            "plain_returncode": plain_proc.returncode,
            "plain_stdout": plain_proc.stdout.strip(),
            "json_command": "go test -json -count=1 ./...",
            "json_returncode": json_proc.returncode,
            "race_returncode": race_rc,
            "top_level_passed": top_level,
            "subtests_passed": subtests,
            "executed_case_count": len(subtests),
            "failed_tests": failed,
            "skipped_tests": skipped,
            "benchmark": {
                "repetitions": len(ns_samples),
                "ns_per_op_samples": ns_samples,
                "median_ns_per_op": round(statistics.median(ns_samples), 1) if ns_samples else None,
                "median_bytes_per_op": statistics.median(b_samples) if b_samples else None,
                "median_allocs_per_op": statistics.median(alloc_samples) if alloc_samples else None,
            },
        }
        return summary, probed_cases


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    work_dir = Path(__file__).resolve().parent
    exercise_dir = repo_root / "exercises" / "practice" / "parallel-letter-frequency"
    alt_path = work_dir / "inputs" / "alternative.go"
    hints_path = exercise_dir / ".docs" / "hints.md"
    maint_path = repo_root / "docs" / "maintenance" / "parallel-letter-frequency.md"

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

    toml_summary = check_tests_toml_and_cases(
        exercise_dir / ".meta" / "tests.toml", exercise_dir / "cases_test.go", assertions
    )
    docs_summary = check_docs_and_alternative_structure(
        exercise_dir / example_rel, alt_path, hints_path, maint_path, assertions
    )
    stub_summary = run_stub_check(exercise_dir, assertions)

    ref_summary, ref_outputs = run_impl_checks(
        exercise_dir, solution_rel, test_rels, exercise_dir / example_rel, "reference", False, assertions
    )
    alt_summary, alt_outputs = run_impl_checks(
        exercise_dir, solution_rel, test_rels, alt_path, "alternative", True, assertions
    )

    outputs_agree = ref_outputs == alt_outputs and len(ref_outputs) == 13
    assertions.append({
        "name": "reference_and_alternative_agree_on_all_13_cases",
        "expected": True,
        "actual": outputs_agree,
        "passed": outputs_agree,
    })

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
            "exercises/practice/parallel-letter-frequency/parallel_letter_frequency.go",
            "exercises/practice/parallel-letter-frequency/parallel_letter_frequency_test.go",
            "exercises/practice/parallel-letter-frequency/cases_test.go",
            "exercises/practice/parallel-letter-frequency/.meta/example.go",
            "exercises/practice/parallel-letter-frequency/.meta/tests.toml",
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
        "task": "R63-T006",
        "exercise": "parallel-letter-frequency",
        "status": "pass" if overall_passed else "fail",
        "inputs": {
            "exercise_dir": "exercises/practice/parallel-letter-frequency",
            "config_json": "exercises/practice/parallel-letter-frequency/.meta/config.json",
            "tests_toml": "exercises/practice/parallel-letter-frequency/.meta/tests.toml",
            "named_excerpt": NAMED_EXCERPT,
            "docs": docs_summary,
            "resolved_paths": {
                "solution": solution_rel,
                "test": test_rels,
                "example": example_rel,
            },
        },
        "expected_vs_actual": {
            "tests_toml": toml_summary,
            "stub": stub_summary,
            "reference": ref_summary,
            "alternative": alt_summary,
            "identical_outputs_count": len(ref_outputs) if outputs_agree else 0,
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
        f"R63-T006 check {report['status'].upper()}: "
        f"{report['expected_vs_actual']['assertions_summary']['passed']}/"
        f"{report['expected_vs_actual']['assertions_summary']['total']} assertions passed; "
        f"executed_cases={ref_summary['executed_case_count']} "
        f"(ref_alt_identical={outputs_agree}); "
        f"saved {output_path.relative_to(repo_root)}"
    )

    if not overall_passed:
        for item in failed_assertions:
            print(f"FAILED: {item['name']} expected={item['expected']} actual={item['actual']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
