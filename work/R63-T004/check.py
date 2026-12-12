#!/usr/bin/env python3
"""Independent verification script for R63-T004 (tournament readability refactor).

Verifies:
  1. Path resolution from exercises/practice/tournament/.meta/config.json.
  2. exercises/practice/tournament/.meta/tests.toml (12 canonical entries,
     0 exclusions, anchor header rules) and docs/maintenance/tournament.md.
  3. Refactored .meta/example.go keeps stdlib-only imports, identical exported
     API (`Tally`), clean gofmt formatting, and concrete readability changes
     compared to work/R63-T004/inputs/example_before.go.
  4. Unmodified learner stub fails `go test -count=1 ./...` in a temporary copy.
  5. Both before and after reference implementations pass all 17 enabled subtests
     (12 canonical + 1 extra + 4 error) and produce byte-for-byte identical
     Tally outputs and error behavior across all 17 cases.
  6. Working tree learner solution, tests, and tests.toml remain untouched.

Saves inputs, expected vs. actual results, and tool versions in
work/R63-T004/results.json and exits non-zero on any assertion failure.
"""

from __future__ import annotations

import difflib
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

OUTPUT_PROBE_TEST_GO = """package tournament

import (
\t"bytes"
\t"encoding/json"
\t"strings"
\t"testing"
)

func TestCaptureAllOutputs(t *testing.T) {
\ttype caseOutput struct {
\t\tGroup       string `json:"group"`
\t\tDescription string `json:"description"`
\t\tOutput      string `json:"output"`
\t\tHasError    bool   `json:"has_error"`
\t\tErrorText   string `json:"error_text"`
\t}

\tvar collected []caseOutput
\trunCase := func(group, desc, input string) {
\t\tvar buf bytes.Buffer
\t\terr := Tally(strings.NewReader(input), &buf)
\t\terrText := ""
\t\tif err != nil {
\t\t\terrText = err.Error()
\t\t}
\t\tcollected = append(collected, caseOutput{
\t\t\tGroup:       group,
\t\t\tDescription: desc,
\t\t\tOutput:      buf.String(),
\t\t\tHasError:    err != nil,
\t\t\tErrorText:   errText,
\t\t})
\t}

\tfor _, tc := range testCases {
\t\trunCase("canonical", tc.description, tc.input)
\t}
\tfor _, tc := range extraTestCases {
\t\trunCase("extra", tc.description, tc.input)
\t}
\tfor _, tc := range errorTestCases {
\t\trunCase("error", tc.description, tc.input)
\t}

\tpayload, err := json.Marshal(collected)
\tif err != nil {
\t\tt.Fatalf("json.Marshal failed: %v", err)
\t}
\tt.Logf("OUTPUTS_JSON:%s", payload)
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


def extract_imports_and_exports(go_source: str) -> tuple[list[str], list[str]]:
    """Extract imported packages and exported top-level declarations from Go source."""
    import_block = re.search(r"import\s*\((.*?)\)", go_source, re.DOTALL)
    imports: list[str] = []
    if import_block:
        imports = re.findall(r'"([^"]+)"', import_block.group(1))
    exports = re.findall(r"^(?:func|type|const|var)\s+([A-Z]\w*)", go_source, re.MULTILINE)
    return sorted(imports), sorted(exports)


def check_tests_toml(tests_toml_path: Path, assertions: list[dict]) -> dict:
    """Validate canonical entry count, exclusions, and anchor header lines."""
    toml_text = tests_toml_path.read_text(encoding="utf-8")
    with tests_toml_path.open("rb") as f:
        data = tomllib.load(f)

    entries = {k: v for k, v in data.items() if isinstance(v, dict)}
    exclusions = [u for u, meta in entries.items() if meta.get("include") is False]

    assertions.append({
        "name": "tests_toml_entry_count",
        "expected": 12,
        "actual": len(entries),
        "passed": len(entries) == 12,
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


def check_refactor_contract(
    before_path: Path, after_path: Path, doc_path: Path, assertions: list[dict]
) -> dict:
    """Verify readability diff, identical imports/API, gofmt, and maintenance doc."""
    before_text = before_path.read_text(encoding="utf-8")
    after_text = after_path.read_text(encoding="utf-8")

    before_imports, before_exports = extract_imports_and_exports(before_text)
    after_imports, after_exports = extract_imports_and_exports(after_text)

    assertions.append({
        "name": "no_new_dependencies_introduced",
        "expected": before_imports,
        "actual": after_imports,
        "passed": before_imports == after_imports and all("/" not in imp or imp == "encoding/csv" for imp in after_imports),
    })
    assertions.append({
        "name": "public_api_unchanged",
        "expected": ["Tally"],
        "actual": after_exports,
        "passed": before_exports == ["Tally"] and after_exports == ["Tally"],
    })
    assertions.append({
        "name": "tally_signature_preserved",
        "expected": True,
        "actual": "func Tally(r io.Reader, w io.Writer) error {" in after_text,
        "passed": "func Tally(r io.Reader, w io.Writer) error {" in after_text,
    })

    diff_lines = list(
        difflib.unified_diff(
            before_text.splitlines(),
            after_text.splitlines(),
            fromfile="work/R63-T004/inputs/example_before.go",
            tofile="exercises/practice/tournament/.meta/example.go",
            lineterm="",
        )
    )
    has_readability_refactor = (
        len(diff_lines) > 0
        and "func (r teamResult) played() int" in after_text
        and "func (r teamResult) points() int" in after_text
        and "standingsByTeam" in after_text
        and "teamOutcome" in after_text
    )
    assertions.append({
        "name": "concrete_readability_improvement_present",
        "expected": True,
        "actual": has_readability_refactor,
        "passed": has_readability_refactor,
    })

    gofmt_proc = run_cmd(["gofmt", "-l", str(after_path)], after_path.parent)
    gofmt_clean = gofmt_proc.returncode == 0 and gofmt_proc.stdout.strip() == ""
    assertions.append({
        "name": "refactored_example_gofmt_clean",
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
        and "played()" in doc_text
        and "points()" in doc_text
        and "standings" in doc_text
    )
    assertions.append({
        "name": "maintenance_doc_explains_anchors_and_improvement",
        "expected": True,
        "actual": doc_ok,
        "passed": doc_ok,
    })

    return {
        "before_imports": before_imports,
        "after_imports": after_imports,
        "exported_symbols": after_exports,
        "diff": diff_lines,
        "maintenance_doc": {"path": "docs/maintenance/tournament.md", "exists": doc_exists},
    }


def run_stub_check(exercise_dir: Path, assertions: list[dict]) -> dict:
    """Verify unmodified learner stub in a scratch copy exits non-zero."""
    with tempfile.TemporaryDirectory(prefix="r63-t004-stub-") as tmp:
        scratch_dir = Path(tmp) / "tournament"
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
            "actual": "Please implement the Tally function" in stub_out,
            "passed": "Please implement the Tally function" in stub_out,
        })

        return {
            "stub_command": "go test -count=1 ./...",
            "stub_returncode": stub_proc.returncode,
            "stub_panic_detected": "Please implement the Tally function" in stub_out,
        }


def run_reference_suite_and_capture(
    exercise_dir: Path,
    solution_rel: str,
    test_rels: list[str],
    source_path: Path,
    label: str,
    assertions: list[dict],
) -> tuple[dict, list[dict]]:
    """Run existing suite + capture all case outputs for `source_path` in a temp copy."""
    with tempfile.TemporaryDirectory(prefix=f"r63-t004-{label}-") as tmp:
        scratch_dir = Path(tmp) / "tournament"
        shutil.copytree(exercise_dir, scratch_dir)
        scratch_solution = scratch_dir / solution_rel
        shutil.copyfile(source_path, scratch_solution)

        all_tests_exist = all((scratch_dir / rel).is_file() for rel in test_rels)
        assertions.append({
            "name": f"{label}_scratch_substituted",
            "expected": True,
            "actual": scratch_solution.read_bytes() == source_path.read_bytes() and all_tests_exist,
            "passed": scratch_solution.read_bytes() == source_path.read_bytes() and all_tests_exist,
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
            "name": f"{label}_top_level_test_count",
            "expected": 3,
            "actual": len(top_level),
            "passed": len(top_level) == 3 and set(top_level) == {"TestTallyCanonical", "TestTallyExtra", "TestTallyError"},
        })
        assertions.append({
            "name": f"{label}_subtest_count",
            "expected": 17,
            "actual": len(subtests),
            "passed": len(subtests) == 17,
        })
        assertions.append({
            "name": f"{label}_zero_failed_or_skipped",
            "expected": {"failed": 0, "skipped": 0},
            "actual": {"failed": len(failed), "skipped": len(skipped)},
            "passed": len(failed) == 0 and len(skipped) == 0,
        })

        # Capture exact outputs & errors across all 17 cases
        (scratch_dir / "output_probe_test.go").write_text(OUTPUT_PROBE_TEST_GO, encoding="utf-8")
        probe_proc = run_cmd(
            ["go", "test", "-v", "-count=1", "-run", "^TestCaptureAllOutputs$", "./..."],
            scratch_dir,
        )
        captured_cases: list[dict] = []
        for line in probe_proc.stdout.splitlines():
            if "OUTPUTS_JSON:" in line:
                raw_json = line.split("OUTPUTS_JSON:", 1)[1].strip()
                captured_cases = json.loads(raw_json)
                break

        assertions.append({
            "name": f"{label}_output_probe_captured_all_17_cases",
            "expected": {"returncode": 0, "count": 17},
            "actual": {"returncode": probe_proc.returncode, "count": len(captured_cases)},
            "passed": probe_proc.returncode == 0 and len(captured_cases) == 17,
        })

        summary = {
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
        }
        return summary, captured_cases


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    work_dir = Path(__file__).resolve().parent
    exercise_dir = repo_root / "exercises" / "practice" / "tournament"
    before_example_path = work_dir / "inputs" / "example_before.go"
    maintenance_doc_path = repo_root / "docs" / "maintenance" / "tournament.md"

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
    refactor_summary = check_refactor_contract(
        before_example_path, exercise_dir / example_rel, maintenance_doc_path, assertions
    )
    stub_summary = run_stub_check(exercise_dir, assertions)

    before_summary, before_outputs = run_reference_suite_and_capture(
        exercise_dir, solution_rel, test_rels, before_example_path, "before", assertions
    )
    after_summary, after_outputs = run_reference_suite_and_capture(
        exercise_dir, solution_rel, test_rels, exercise_dir / example_rel, "after", assertions
    )

    outputs_agree = before_outputs == after_outputs and len(after_outputs) == 17
    assertions.append({
        "name": "before_and_after_outputs_agree_on_all_17_cases",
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
            "exercises/practice/tournament/tournament.go",
            "exercises/practice/tournament/tournament_test.go",
            "exercises/practice/tournament/cases_test.go",
            "exercises/practice/tournament/.meta/tests.toml",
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
        "task": "R63-T004",
        "exercise": "tournament",
        "status": "pass" if overall_passed else "fail",
        "inputs": {
            "exercise_dir": "exercises/practice/tournament",
            "config_json": "exercises/practice/tournament/.meta/config.json",
            "tests_toml": "exercises/practice/tournament/.meta/tests.toml",
            "before_example_snapshot": "work/R63-T004/inputs/example_before.go",
            "resolved_paths": {
                "solution": solution_rel,
                "test": test_rels,
                "example": example_rel,
            },
            "anchor_rules": ANCHOR_LINES,
        },
        "expected_vs_actual": {
            "tests_toml": toml_summary,
            "refactor": refactor_summary,
            "stub": stub_summary,
            "before": before_summary,
            "after": after_summary,
            "outputs_match_count": len(after_outputs) if outputs_agree else 0,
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
        f"R63-T004 check {report['status'].upper()}: "
        f"{report['expected_vs_actual']['assertions_summary']['passed']}/"
        f"{report['expected_vs_actual']['assertions_summary']['total']} assertions passed; "
        f"executed_cases={after_summary['executed_case_count']} "
        f"(before_after_identical={outputs_agree}); "
        f"saved {output_path.relative_to(repo_root)}"
    )

    if not overall_passed:
        for item in failed_assertions:
            print(f"FAILED: {item['name']} expected={item['expected']} actual={item['actual']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
