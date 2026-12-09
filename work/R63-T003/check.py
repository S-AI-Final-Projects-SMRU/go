#!/usr/bin/env python3
"""Independent verification script for R63-T003 (affine-cipher mutant audit).

Verifies:
  1. Path resolution from exercises/practice/affine-cipher/.meta/config.json.
  2. exercises/practice/affine-cipher/.meta/tests.toml (16 entries, 0 exclusions,
     anchor header rules), docs/maintenance/affine-cipher.md, and
     exercises/practice/affine-cipher/.docs/hints.md.
  3. Unmodified learner stub fails `go test -count=1 ./...` in a temporary copy.
  4. Maintained reference (.meta/example.go) passes all 16 subtests (9 encode, 7 decode)
     when substituted only inside a temporary copy.
  5. Deliberate semantic mutant (group size 5 -> 6 in cipher) fails the named
     existing case (`TestEncode/encode_mindblowingly`) and fails the minimal
     6-character specification input (`Encode("aaaaaa", 1, 0)` -> `"aaaaa a"`)
     while still passing 5-character input (`Encode("aaaaa", 1, 0)` -> `"aaaaa"`).
  6. Working tree under exercises/practice/affine-cipher/ is never modified by checks.

Saves inputs, expected vs. actual results, and tool versions to
work/R63-T003/results.json and exits non-zero on any failure.
"""

from __future__ import annotations

import difflib
import hashlib
import json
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

ORIGINAL_GROUP_LINE = "\t\tif op == encode && accum != 0 && (accum%5) == 0 {"
MUTANT_GROUP_LINE = "\t\tif op == encode && accum != 0 && (accum%6) == 0 {"

DIAGNOSTIC_TEST_GO = """package affinecipher

import "testing"

func TestMinimalDiagnosticBoundary5(t *testing.T) {
\tgot, err := Encode("aaaaa", 1, 0)
\tif err != nil {
\t\tt.Fatalf("Encode(\\"aaaaa\\", 1, 0) unexpected error: %v", err)
\t}
\tif got != "aaaaa" {
\t\tt.Fatalf("Encode(\\"aaaaa\\", 1, 0) = %q, want %q", got, "aaaaa")
\t}
}

func TestMinimalDiagnosticRejecting6(t *testing.T) {
\tgot, err := Encode("aaaaaa", 1, 0)
\tif err != nil {
\t\tt.Fatalf("Encode(\\"aaaaaa\\", 1, 0) unexpected error: %v", err)
\t}
\tif got != "aaaaa a" {
\t\tt.Fatalf("Encode(\\"aaaaaa\\", 1, 0) = %q, want %q", got, "aaaaa a")
\t}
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
    """Run a subprocess command and return the completed process."""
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
    """Validate canonical entry count, exclusions, and header anchor phrases."""
    toml_text = tests_toml_path.read_text(encoding="utf-8")
    with tests_toml_path.open("rb") as f:
        data = tomllib.load(f)

    entries = {k: v for k, v in data.items() if isinstance(v, dict)}
    exclusions = [u for u, meta in entries.items() if meta.get("include") is False]
    encode_entries = [
        u for u, meta in entries.items() if str(meta.get("description", "")).startswith("encode -> ")
    ]
    decode_entries = [
        u for u, meta in entries.items() if str(meta.get("description", "")).startswith("decode -> ")
    ]

    assertions.append({
        "name": "tests_toml_entry_count",
        "expected": 16,
        "actual": len(entries),
        "passed": len(entries) == 16,
    })
    assertions.append({
        "name": "tests_toml_zero_exclusions",
        "expected": 0,
        "actual": len(exclusions),
        "passed": len(exclusions) == 0,
    })
    assertions.append({
        "name": "tests_toml_encode_and_decode_counts",
        "expected": {"encode": 9, "decode": 7},
        "actual": {"encode": len(encode_entries), "decode": len(decode_entries)},
        "passed": len(encode_entries) == 9 and len(decode_entries) == 7,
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
        "encode_entries": len(encode_entries),
        "decode_entries": len(decode_entries),
        "uuids": list(entries.keys()),
    }


def check_docs_and_hints(
    maintenance_doc: Path, hints_doc: Path, assertions: list[dict]
) -> dict:
    """Verify maintenance page and learner hint satisfy task requirements."""
    maint_exists = maintenance_doc.is_file()
    hints_exists = hints_doc.is_file()

    assertions.append({
        "name": "maintenance_doc_exists",
        "expected": True,
        "actual": maint_exists,
        "passed": maint_exists,
    })
    assertions.append({
        "name": "hints_doc_exists",
        "expected": True,
        "actual": hints_exists,
        "passed": hints_exists,
    })

    maint_text = maintenance_doc.read_text(encoding="utf-8") if maint_exists else ""
    hints_text = hints_doc.read_text(encoding="utf-8") if hints_exists else ""

    maint_ok = (
        all(anchor in maint_text.replace("`", "") for anchor in ANCHOR_LINES)
        and "accum%5" in maint_text
        and "accum%6" in maint_text
        and "TestEncode/encode_mindblowingly" in maint_text
        and 'Encode("aaaaaa", 1, 0)' in maint_text
    )
    assertions.append({
        "name": "maintenance_doc_covers_anchors_mutant_and_minimal_case",
        "expected": True,
        "actual": maint_ok,
        "passed": maint_ok,
    })

    hints_ok = (
        "coprime" in hints_text.lower()
        and "5" in hints_text
        and 'Encode("aaaaaa", 1, 0)' in hints_text
        and "multiInv" not in hints_text
        and "decryptionFunc" not in hints_text
        and "encryptionFunc" not in hints_text
    )
    assertions.append({
        "name": "hints_doc_explains_contract_with_diagnostic_and_no_solution_leak",
        "expected": True,
        "actual": hints_ok,
        "passed": hints_ok,
    })

    return {
        "maintenance_doc": {"path": "docs/maintenance/affine-cipher.md", "exists": maint_exists},
        "hints_doc": {"path": "exercises/practice/affine-cipher/.docs/hints.md", "exists": hints_exists},
    }


def make_mutant_source(example_text: str, assertions: list[dict]) -> tuple[str, list[str]]:
    """Create a deliberate single-boundary mutant changing group size 5 -> 6."""
    occurrences = example_text.count(ORIGINAL_GROUP_LINE)
    mutated_text = example_text.replace(ORIGINAL_GROUP_LINE, MUTANT_GROUP_LINE, 1)
    diff_lines = list(
        difflib.unified_diff(
            example_text.splitlines(),
            mutated_text.splitlines(),
            fromfile=".meta/example.go",
            tofile="mutant/affine_cipher.go",
            lineterm="",
        )
    )
    semantic_change = occurrences == 1 and mutated_text != example_text and len(diff_lines) > 0
    assertions.append({
        "name": "mutant_diff_is_single_semantic_change",
        "expected": True,
        "actual": semantic_change,
        "passed": semantic_change,
    })
    return mutated_text, diff_lines


def run_stub_and_original(
    exercise_dir: Path,
    solution_rel: str,
    test_rels: list[str],
    example_rel: str,
    assertions: list[dict],
) -> dict:
    """Run unmodified stub (must fail) and original reference + diagnostic (must pass)."""
    with tempfile.TemporaryDirectory(prefix="r63-t003-orig-") as tmp:
        scratch_dir = Path(tmp) / "affine-cipher"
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
            "actual": "Please implement the Encode function" in stub_out,
            "passed": "Please implement the Encode function" in stub_out,
        })

        # Substitute original reference inside temporary copy only
        scratch_solution = scratch_dir / solution_rel
        scratch_example = scratch_dir / example_rel
        shutil.copyfile(scratch_example, scratch_solution)
        all_tests_exist = all((scratch_dir / rel).is_file() for rel in test_rels)
        assertions.append({
            "name": "scratch_original_substituted",
            "expected": True,
            "actual": scratch_solution.read_bytes() == scratch_example.read_bytes() and all_tests_exist,
            "passed": scratch_solution.read_bytes() == scratch_example.read_bytes() and all_tests_exist,
        })

        plain_proc = run_cmd(["go", "test", "-count=1", "./..."], scratch_dir)
        assertions.append({
            "name": "original_go_test_plain_returncode",
            "expected": 0,
            "actual": plain_proc.returncode,
            "passed": plain_proc.returncode == 0,
        })

        json_proc = run_cmd(["go", "test", "-json", "-count=1", "./..."], scratch_dir)
        assertions.append({
            "name": "original_go_test_json_returncode",
            "expected": 0,
            "actual": json_proc.returncode,
            "passed": json_proc.returncode == 0,
        })

        passed, failed, skipped = parse_go_test_json(json_proc.stdout)
        top_level = [t for t in passed if "/" not in t]
        subtests = [t for t in passed if "/" in t]

        assertions.append({
            "name": "original_nonzero_executed_cases",
            "expected": "> 0",
            "actual": len(subtests),
            "passed": len(subtests) > 0,
        })
        assertions.append({
            "name": "original_top_level_test_count",
            "expected": 2,
            "actual": len(top_level),
            "passed": len(top_level) == 2 and set(top_level) == {"TestEncode", "TestDecode"},
        })
        assertions.append({
            "name": "original_subtest_count",
            "expected": 16,
            "actual": len(subtests),
            "passed": len(subtests) == 16,
        })
        assertions.append({
            "name": "original_zero_failed_or_skipped",
            "expected": {"failed": 0, "skipped": 0},
            "actual": {"failed": len(failed), "skipped": len(skipped)},
            "passed": len(failed) == 0 and len(skipped) == 0,
        })

        # Add minimal diagnostic tests to scratch copy and run against original
        (scratch_dir / "diagnostic_test.go").write_text(DIAGNOSTIC_TEST_GO, encoding="utf-8")
        diag_proc = run_cmd(
            ["go", "test", "-json", "-count=1", "-run", "TestMinimalDiagnostic", "./..."],
            scratch_dir,
        )
        diag_passed, diag_failed, _ = parse_go_test_json(diag_proc.stdout)
        assertions.append({
            "name": "original_passes_minimal_diagnostic_tests",
            "expected": {
                "returncode": 0,
                "passed": ["TestMinimalDiagnosticBoundary5", "TestMinimalDiagnosticRejecting6"],
            },
            "actual": {"returncode": diag_proc.returncode, "passed": diag_passed, "failed": diag_failed},
            "passed": (
                diag_proc.returncode == 0
                and "TestMinimalDiagnosticBoundary5" in diag_passed
                and "TestMinimalDiagnosticRejecting6" in diag_passed
                and len(diag_failed) == 0
            ),
        })

        return {
            "stub_command": "go test -count=1 ./...",
            "stub_returncode": stub_proc.returncode,
            "stub_panic_detected": "Please implement the Encode function" in stub_out,
            "plain_command": "go test -count=1 ./...",
            "plain_returncode": plain_proc.returncode,
            "plain_stdout": plain_proc.stdout.strip(),
            "plain_stderr": plain_proc.stderr.strip(),
            "json_command": "go test -json -count=1 ./...",
            "json_returncode": json_proc.returncode,
            "top_level_passed": top_level,
            "subtests_passed": subtests,
            "executed_case_count": len(subtests),
            "failed_tests": failed,
            "skipped_tests": skipped,
            "diagnostic_returncode": diag_proc.returncode,
            "diagnostic_passed": diag_passed,
            "diagnostic_failed": diag_failed,
        }


def run_mutant_tests(
    exercise_dir: Path,
    solution_rel: str,
    mutated_source: str,
    assertions: list[dict],
) -> dict:
    """Run existing suite and minimal diagnostic against the mutated reference copy."""
    with tempfile.TemporaryDirectory(prefix="r63-t003-mutant-") as tmp:
        scratch_dir = Path(tmp) / "affine-cipher"
        shutil.copytree(exercise_dir, scratch_dir)
        (scratch_dir / solution_rel).write_text(mutated_source, encoding="utf-8")

        plain_proc = run_cmd(["go", "test", "-count=1", "./..."], scratch_dir)
        assertions.append({
            "name": "mutant_exits_nonzero_against_existing_suite",
            "expected": True,
            "actual": plain_proc.returncode != 0,
            "passed": plain_proc.returncode != 0,
        })

        json_proc = run_cmd(["go", "test", "-json", "-count=1", "./..."], scratch_dir)
        passed, failed, skipped = parse_go_test_json(json_proc.stdout)

        assertions.append({
            "name": "mutant_rejected_by_named_existing_case",
            "expected": True,
            "actual": "TestEncode/encode_mindblowingly" in failed,
            "passed": "TestEncode/encode_mindblowingly" in failed,
        })
        assertions.append({
            "name": "mutant_passes_short_encode_and_all_decode_cases",
            "expected": True,
            "actual": (
                "TestEncode/encode_yes" in passed
                and "TestEncode/encode_no" in passed
                and "TestEncode/encode_OMG" in passed
                and "TestEncode/encode_O_M_G" in passed
                and "TestDecode" in passed
            ),
            "passed": (
                "TestEncode/encode_yes" in passed
                and "TestEncode/encode_no" in passed
                and "TestEncode/encode_OMG" in passed
                and "TestEncode/encode_O_M_G" in passed
                and "TestDecode" in passed
            ),
        })

        # Run minimal diagnostic reduction against mutant
        (scratch_dir / "diagnostic_test.go").write_text(DIAGNOSTIC_TEST_GO, encoding="utf-8")
        diag_proc = run_cmd(
            ["go", "test", "-json", "-count=1", "-run", "TestMinimalDiagnostic", "./..."],
            scratch_dir,
        )
        diag_passed, diag_failed, _ = parse_go_test_json(diag_proc.stdout)
        assertions.append({
            "name": "mutant_passes_5char_and_fails_6char_minimal_diagnostic",
            "expected": {
                "returncode_nonzero": True,
                "passed": ["TestMinimalDiagnosticBoundary5"],
                "failed": ["TestMinimalDiagnosticRejecting6"],
            },
            "actual": {
                "returncode": diag_proc.returncode,
                "passed": diag_passed,
                "failed": diag_failed,
            },
            "passed": (
                diag_proc.returncode != 0
                and "TestMinimalDiagnosticBoundary5" in diag_passed
                and "TestMinimalDiagnosticRejecting6" in diag_failed
            ),
        })

        return {
            "plain_command": "go test -count=1 ./...",
            "plain_returncode": plain_proc.returncode,
            "passed_tests": passed,
            "failed_tests": failed,
            "skipped_tests": skipped,
            "diagnostic_returncode": diag_proc.returncode,
            "diagnostic_passed": diag_passed,
            "diagnostic_failed": diag_failed,
        }


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    work_dir = Path(__file__).resolve().parent
    exercise_dir = repo_root / "exercises" / "practice" / "affine-cipher"
    maintenance_doc = repo_root / "docs" / "maintenance" / "affine-cipher.md"
    hints_doc = exercise_dir / ".docs" / "hints.md"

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
    docs_summary = check_docs_and_hints(maintenance_doc, hints_doc, assertions)

    example_text = (exercise_dir / example_rel).read_text(encoding="utf-8")
    mutated_source, mutant_diff = make_mutant_source(example_text, assertions)

    original_result = run_stub_and_original(
        exercise_dir, solution_rel, test_rels, example_rel, assertions
    )
    mutant_result = run_mutant_tests(exercise_dir, solution_rel, mutated_source, assertions)

    after_tree = sha256_tree(exercise_dir)
    working_tree_unchanged = before_tree == after_tree
    assertions.append({
        "name": "exercise_working_tree_unchanged",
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
            "exercises/practice/affine-cipher/affine_cipher.go",
            "exercises/practice/affine-cipher/affine_cipher_test.go",
            "exercises/practice/affine-cipher/cases_test.go",
            "exercises/practice/affine-cipher/.meta/example.go",
            "exercises/practice/affine-cipher/.meta/tests.toml",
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
        "task": "R63-T003",
        "exercise": "affine-cipher",
        "status": "pass" if overall_passed else "fail",
        "inputs": {
            "exercise_dir": "exercises/practice/affine-cipher",
            "config_json": "exercises/practice/affine-cipher/.meta/config.json",
            "tests_toml": "exercises/practice/affine-cipher/.meta/tests.toml",
            "docs": docs_summary,
            "resolved_paths": {
                "solution": solution_rel,
                "test": test_rels,
                "example": example_rel,
            },
            "mutant": {
                "original_line": ORIGINAL_GROUP_LINE.strip(),
                "mutated_line": MUTANT_GROUP_LINE.strip(),
                "diff": mutant_diff,
                "named_rejecting_existing_case": "TestEncode/encode_mindblowingly",
                "minimal_boundary_passing_input": {"phrase": "aaaaa", "a": 1, "b": 0, "expected": "aaaaa"},
                "minimal_rejecting_input": {"phrase": "aaaaaa", "a": 1, "b": 0, "expected": "aaaaa a"},
            },
        },
        "expected_vs_actual": {
            "tests_toml": toml_summary,
            "original": original_result,
            "mutant": mutant_result,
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
        f"R63-T003 check {report['status'].upper()}: "
        f"{report['expected_vs_actual']['assertions_summary']['passed']}/"
        f"{report['expected_vs_actual']['assertions_summary']['total']} assertions passed; "
        f"executed_cases={original_result['executed_case_count']} "
        f"(mutant failed={len([t for t in mutant_result['failed_tests'] if '/' in t])} subtests); "
        f"saved {output_path.relative_to(repo_root)}"
    )

    if not overall_passed:
        for item in failed_assertions:
            print(f"FAILED: {item['name']} expected={item['expected']} actual={item['actual']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
