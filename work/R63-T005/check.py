#!/usr/bin/env python3
"""Independent verification script for R63-T005 (dnd-character complexity study).

Verifies:
  1. Path resolution from exercises/practice/dnd-character/.meta/config.json.
  2. exercises/practice/dnd-character/.meta/tests.toml (20 entries, 1 exclusion
     2ca77b9b, 1 reimplements dca2b2ec -> 2ca77b9b, anchor header lines).
  3. exercises/practice/dnd-character/.meta/example.go has complexity/invariant
     comments and passes gofmt; docs/maintenance/dnd-character.md documents
     supported domain scales, branch/operation counts, timings, and limits.
  4. Unmodified learner stub fails `go test -count=1 ./...` in a temporary copy.
  5. Substituted reference passes correctness tests (`TestModifier` 16 subtests,
     `TestAbility`, `TestGenerateCharacter`) BEFORE any benchmark timing runs.
  6. Measures 5 repetitions per domain scale (`Modifier` on valid [3, 18] scores,
     `Ability` over 4 dice, `GenerateCharacter` over 6 abilities = 24 dice + 1
     modifier) in-process via Go `testing.B` and reports medians separately from
     compilation/process-startup wall time.
  7. Working tree under exercises/practice/dnd-character/ is never modified by
     check.py, and learner/test/tests.toml files stay clean in git.

Saves inputs, expected vs. actual results, operation table, benchmark samples, and
tool versions to work/R63-T005/results.json and exits non-zero on any failure.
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
import time
import tomllib
from pathlib import Path

ANCHOR_LINES = [
    "Recreate every description key/value pair",
    "Recreate every reimplements key/value pair, where they exist in problem-specifications",
    "Preserve any other key/value pair",
]

FIXED_OPERATION_TABLE = [
    {
        "domain_unit": "1 ability score (Modifier, score in [3, 18])",
        "size_metric": "1 scalar score (0 die rolls)",
        "loops": 0,
        "roll_dice_calls": 0,
        "slice_appends": 0,
        "slices_min_comparisons": 0,
        "arithmetic_and_conversions": "1 subtraction, 1 float64 div, 1 math.Floor, 1 int cast",
        "time_bound": "O(1)",
        "space_bound": "O(1) (0 heap allocs)",
    },
    {
        "domain_unit": "1 ability roll (Ability, 4d6 drop lowest)",
        "size_metric": "4 dice rolls -> top 3 summed",
        "loops": "1 fixed loop (4 iterations)",
        "roll_dice_calls": 4,
        "slice_appends": 4,
        "slices_min_comparisons": 3,
        "arithmetic_and_conversions": "4 rand.Intn(6)+1 calls, 4 sums, 1 subtraction",
        "time_bound": "O(1)",
        "space_bound": "O(1) (4-int slice, capacity growth 1->2->4)",
    },
    {
        "domain_unit": "1 full character (GenerateCharacter, 6 abilities + Hitpoints)",
        "size_metric": "6 abilities = 24 dice rolls + 1 Modifier call",
        "loops": "6 fixed Ability calls (24 RollDice iterations total)",
        "roll_dice_calls": 24,
        "slice_appends": 24,
        "slices_min_comparisons": 18,
        "arithmetic_and_conversions": "6 Ability evaluations + 1 Modifier + 1 addition (10 + mod)",
        "time_bound": "O(1)",
        "space_bound": "O(1) (7-field struct + 6 temporary 4-int slices)",
    },
]

DOMAIN_BENCH_TEST_GO = """package dndcharacter

import "testing"

func BenchmarkDomainModifier(b *testing.B) {
\tfor i := range b.N {
\t\ttc := modifierTests[i%len(modifierTests)]
\t\tModifier(tc.input.Score)
\t}
}

func BenchmarkDomainAbility(b *testing.B) {
\tfor b.Loop() {
\t\tAbility()
\t}
}

func BenchmarkDomainCharacter(b *testing.B) {
\tfor b.Loop() {
\t\tGenerateCharacter()
\t}
}
"""

BENCH_LINE_RE = re.compile(
    r"^(BenchmarkDomain(?:Modifier|Ability|Character))-\d+\s+\d+\s+([0-9.]+)\s+ns/op\s+(\d+)\s+B/op\s+(\d+)\s+allocs/op$"
)


def sha256_tree(root: Path) -> dict[str, str]:
    """Return relative-path -> sha256 digest for all files under root."""
    digests: dict[str, str] = {}
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        digests[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digests


def run_cmd(cmd: list[str], cwd: Path) -> tuple[subprocess.CompletedProcess[str], float]:
    """Run subprocess command and return (CompletedProcess, elapsed_seconds)."""
    start = time.perf_counter()
    proc = subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=False)
    elapsed = time.perf_counter() - start
    return proc, elapsed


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
        proc, _ = run_cmd(cmd, repo_root)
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
    """Validate canonical entries, exclusion, reimplements, and header rules."""
    toml_text = tests_toml_path.read_text(encoding="utf-8")
    with tests_toml_path.open("rb") as f:
        data = tomllib.load(f)

    entries = {k: v for k, v in data.items() if isinstance(v, dict)}
    exclusions = [u for u, meta in entries.items() if meta.get("include") is False]
    reimplements = {
        u: meta["reimplements"] for u, meta in entries.items() if "reimplements" in meta
    }

    assertions.append({
        "name": "tests_toml_entry_count",
        "expected": 20,
        "actual": len(entries),
        "passed": len(entries) == 20,
    })
    assertions.append({
        "name": "tests_toml_exclusion_matches_2ca77b9b",
        "expected": ["2ca77b9b-c099-46c3-a02c-0d0f68ffa0fe"],
        "actual": exclusions,
        "passed": exclusions == ["2ca77b9b-c099-46c3-a02c-0d0f68ffa0fe"],
    })
    assertions.append({
        "name": "tests_toml_reimplements_matches_dca2b2ec",
        "expected": {"dca2b2ec-f729-4551-84b9-078876bb4808": "2ca77b9b-c099-46c3-a02c-0d0f68ffa0fe"},
        "actual": reimplements,
        "passed": reimplements == {"dca2b2ec-f729-4551-84b9-078876bb4808": "2ca77b9b-c099-46c3-a02c-0d0f68ffa0fe"},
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
        "excluded_uuids": exclusions,
        "reimplements": reimplements,
        "enabled_canonical_entries": len(entries) - len(exclusions),
    }


def check_example_and_maintenance_doc(
    example_path: Path, doc_path: Path, assertions: list[dict]
) -> dict:
    """Verify complexity comments in .meta/example.go and maintenance documentation."""
    example_text = example_path.read_text(encoding="utf-8")
    has_comments = (
        "Complexity: O(1)" in example_text
        and "for range 4" in example_text
        and "slices.Min(scores)" in example_text
        and "24 RollDice calls" in example_text
    )
    assertions.append({
        "name": "example_go_has_complexity_invariant_comments",
        "expected": True,
        "actual": has_comments,
        "passed": has_comments,
    })

    gofmt_proc, _ = run_cmd(["gofmt", "-l", str(example_path)], example_path.parent)
    gofmt_clean = gofmt_proc.returncode == 0 and gofmt_proc.stdout.strip() == ""
    assertions.append({
        "name": "example_go_gofmt_clean",
        "expected": "",
        "actual": gofmt_proc.stdout.strip(),
        "passed": gofmt_clean,
    })

    doc_exists = doc_path.is_file()
    assertions.append({
        "name": "maintenance_doc_exists",
        "expected": True,
        "actual": doc_exists,
        "passed": doc_exists,
    })

    doc_text = doc_path.read_text(encoding="utf-8") if doc_exists else ""
    doc_ok = (
        all(anchor in doc_text.replace("`", "") for anchor in ANCHOR_LINES)
        and "O(1)" in doc_text
        and "median" in doc_text.lower()
        and ("startup" in doc_text.lower() or "compilation" in doc_text.lower())
        and "limit" in doc_text.lower()
    )
    assertions.append({
        "name": "maintenance_doc_covers_domain_bounds_timings_and_limits",
        "expected": True,
        "actual": doc_ok,
        "passed": doc_ok,
    })

    return {
        "example_gofmt_clean": gofmt_clean,
        "maintenance_doc": {"path": "docs/maintenance/dnd-character.md", "exists": doc_exists},
    }


def run_stub_correctness_and_benchmarks(
    exercise_dir: Path,
    solution_rel: str,
    test_rels: list[str],
    example_rel: str,
    assertions: list[dict],
) -> tuple[dict, dict, dict]:
    """Run stub failure check, correctness tests before timing, and 5x domain benchmarks."""
    with tempfile.TemporaryDirectory(prefix="r63-t005-dnd-") as tmp:
        scratch_dir = Path(tmp) / "dnd-character"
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

        # 1. Unmodified learner stub must fail
        stub_proc, stub_wall_s = run_cmd(["go", "test", "-count=1", "./..."], scratch_dir)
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
            "actual": "Please implement the Modifier() function" in stub_out,
            "passed": "Please implement the Modifier() function" in stub_out,
        })

        # 2. Substitute reference solution only inside scratch copy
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

        # 3. Assert correctness BEFORE timing
        plain_proc, plain_wall_s = run_cmd(["go", "test", "-count=1", "./..."], scratch_dir)
        assertions.append({
            "name": "go_test_plain_returncode",
            "expected": 0,
            "actual": plain_proc.returncode,
            "passed": plain_proc.returncode == 0,
        })

        json_proc, json_wall_s = run_cmd(["go", "test", "-json", "-count=1", "./..."], scratch_dir)
        assertions.append({
            "name": "go_test_json_returncode",
            "expected": 0,
            "actual": json_proc.returncode,
            "passed": json_proc.returncode == 0,
        })

        passed, failed, skipped = parse_go_test_json(json_proc.stdout)
        top_level = [t for t in passed if "/" not in t]
        subtests = [t for t in passed if "/" in t]

        assertions.append({
            "name": "nonzero_executed_cases",
            "expected": "> 0",
            "actual": len(passed),
            "passed": len(passed) > 0,
        })
        assertions.append({
            "name": "top_level_test_count",
            "expected": 3,
            "actual": len(top_level),
            "passed": len(top_level) == 3 and set(top_level) == {"TestModifier", "TestAbility", "TestGenerateCharacter"},
        })
        assertions.append({
            "name": "modifier_subtest_count",
            "expected": 16,
            "actual": len(subtests),
            "passed": len(subtests) == 16,
        })
        assertions.append({
            "name": "zero_failed_or_skipped",
            "expected": {"failed": 0, "skipped": 0},
            "actual": {"failed": len(failed), "skipped": len(skipped)},
            "passed": len(failed) == 0 and len(skipped) == 0,
        })

        correctness_passed_before_timing = (
            plain_proc.returncode == 0
            and json_proc.returncode == 0
            and len(failed) == 0
            and len(skipped) == 0
            and len(top_level) == 3
            and len(subtests) == 16
        )
        assertions.append({
            "name": "correctness_verified_before_timing",
            "expected": True,
            "actual": correctness_passed_before_timing,
            "passed": correctness_passed_before_timing,
        })

        # 4. Run 5-repetition benchmarks ONLY on valid specification inputs inside scratch copy
        (scratch_dir / "domain_bench_test.go").write_text(DOMAIN_BENCH_TEST_GO, encoding="utf-8")
        bench_cmd = [
            "go",
            "test",
            "-run=^$",
            "-bench=^BenchmarkDomain(Modifier|Ability|Character)$",
            "-benchmem",
            "-benchtime=50ms",
            "-count=5",
            "./...",
        ]
        bench_proc, bench_total_wall_s = run_cmd(bench_cmd, scratch_dir)
        assertions.append({
            "name": "domain_benchmarks_returncode",
            "expected": 0,
            "actual": bench_proc.returncode,
            "passed": bench_proc.returncode == 0,
        })

        samples: dict[str, list[dict]] = {
            "BenchmarkDomainModifier": [],
            "BenchmarkDomainAbility": [],
            "BenchmarkDomainCharacter": [],
        }
        for line in bench_proc.stdout.splitlines():
            m = BENCH_LINE_RE.match(line.strip())
            if m:
                name, ns_str, b_str, allocs_str = m.groups()
                samples[name].append({
                    "ns_per_op": float(ns_str),
                    "bytes_per_op": int(b_str),
                    "allocs_per_op": int(allocs_str),
                })

        bench_summary: dict[str, dict] = {}
        for name, runs in samples.items():
            ns_vals = [r["ns_per_op"] for r in runs]
            b_vals = [r["bytes_per_op"] for r in runs]
            alloc_vals = [r["allocs_per_op"] for r in runs]
            ok = len(runs) == 5 and all(v > 0 for v in ns_vals)
            assertions.append({
                "name": f"{name}_five_repetitions_recorded",
                "expected": 5,
                "actual": len(runs),
                "passed": ok,
            })
            bench_summary[name] = {
                "repetitions": len(runs),
                "ns_per_op_samples": ns_vals,
                "median_ns_per_op": round(statistics.median(ns_vals), 2) if ns_vals else None,
                "median_bytes_per_op": statistics.median(b_vals) if b_vals else None,
                "median_allocs_per_op": statistics.median(alloc_vals) if alloc_vals else None,
            }

        stub_summary = {
            "stub_command": "go test -count=1 ./...",
            "stub_returncode": stub_proc.returncode,
            "stub_panic_detected": "Please implement the Modifier() function" in stub_out,
            "stub_process_wall_seconds": round(stub_wall_s, 3),
        }
        test_summary = {
            "plain_command": "go test -count=1 ./...",
            "plain_returncode": plain_proc.returncode,
            "plain_stdout": plain_proc.stdout.strip(),
            "plain_process_wall_seconds": round(plain_wall_s, 3),
            "json_command": "go test -json -count=1 ./...",
            "json_returncode": json_proc.returncode,
            "json_process_wall_seconds": round(json_wall_s, 3),
            "top_level_passed": top_level,
            "subtests_passed": subtests,
            "executed_case_count": len(passed),
            "failed_tests": failed,
            "skipped_tests": skipped,
        }
        timing_summary = {
            "benchmark_command": " ".join(bench_cmd),
            "benchmark_returncode": bench_proc.returncode,
            "compile_and_process_total_wall_seconds": round(bench_total_wall_s, 3),
            "in_process_domain_scales": bench_summary,
            "note": (
                "median_ns_per_op measures in-process algorithm work inside Go's testing.B "
                "after compilation; compile_and_process_total_wall_seconds includes go build, "
                "binary startup, and 15 benchmark sub-runs."
            ),
        }
        return stub_summary, test_summary, timing_summary


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    work_dir = Path(__file__).resolve().parent
    exercise_dir = repo_root / "exercises" / "practice" / "dnd-character"
    doc_path = repo_root / "docs" / "maintenance" / "dnd-character.md"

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
    docs_summary = check_example_and_maintenance_doc(exercise_dir / example_rel, doc_path, assertions)
    stub_summary, test_summary, timing_summary = run_stub_correctness_and_benchmarks(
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

    git_proc, _ = run_cmd(
        [
            "git",
            "status",
            "--porcelain",
            "--",
            "exercises/practice/dnd-character/dnd_character.go",
            "exercises/practice/dnd-character/dnd_character_test.go",
            "exercises/practice/dnd-character/cases_test.go",
            "exercises/practice/dnd-character/.meta/tests.toml",
        ],
        repo_root,
    )
    git_clean = git_proc.returncode == 0 and git_proc.stdout.strip() == ""
    assertions.append({
        "name": "git_learner_tests_and_tests_toml_clean",
        "expected": "",
        "actual": git_proc.stdout.strip(),
        "passed": git_clean,
    })

    failed_assertions = [a for a in assertions if not a["passed"]]
    overall_passed = len(failed_assertions) == 0

    report = {
        "task": "R63-T005",
        "exercise": "dnd-character",
        "status": "pass" if overall_passed else "fail",
        "inputs": {
            "exercise_dir": "exercises/practice/dnd-character",
            "config_json": "exercises/practice/dnd-character/.meta/config.json",
            "tests_toml": "exercises/practice/dnd-character/.meta/tests.toml",
            "resolved_paths": {
                "solution": solution_rel,
                "test": test_rels,
                "example": example_rel,
            },
            "anchor_rules": ANCHOR_LINES,
            "measured_domain_scales": [
                "Modifier(score) for valid score in [3, 18] (0 die rolls)",
                "Ability() (4 RollDice calls, drop lowest)",
                "GenerateCharacter() (6 Ability calls = 24 RollDice calls + 1 Modifier)",
            ],
        },
        "expected_vs_actual": {
            "tests_toml": toml_summary,
            "docs_and_example": docs_summary,
            "stub": stub_summary,
            "correctness": test_summary,
            "fixed_operation_table": FIXED_OPERATION_TABLE,
            "timings": timing_summary,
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
        f"R63-T005 check {report['status'].upper()}: "
        f"{report['expected_vs_actual']['assertions_summary']['passed']}/"
        f"{report['expected_vs_actual']['assertions_summary']['total']} assertions passed; "
        f"executed_cases={test_summary['executed_case_count']}; "
        f"saved {output_path.relative_to(repo_root)}"
    )

    if not overall_passed:
        for item in failed_assertions:
            print(f"FAILED: {item['name']} expected={item['expected']} actual={item['actual']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
