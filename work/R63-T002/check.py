#!/usr/bin/env python3
"""Independent verification script for R63-T002 (relative-distance test generation audit).

Verifies the route from exercises/practice/relative-distance/.meta/tests.toml to
exercises/practice/relative-distance/cases_test.go:
  - validates tests.toml against canonical-data.json (description, reimplements,
    and preserved keys/header rules) and checks docs/maintenance/relative-distance.md;
  - regenerates cases_test.go in two fresh temporary workspaces using Go's track
    generator (.meta/gen.go + gen/), normalizing only the `// Commit:` header line;
  - runs `go test -count=1 ./...` on an unmodified copy (stub must fail) and on a
    temporary copy with .meta/example.go substituted (all 7 cases must pass);
  - records inputs, expected vs. actual results, and tool versions in
    work/R63-T002/results.json, exiting non-zero on any failure.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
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


def sha256_tree(root: Path) -> dict[str, str]:
    """Return relative-path -> sha256 digest for all files under root."""
    digests: dict[str, str] = {}
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        digests[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digests


def run_cmd(
    cmd: list[str], cwd: Path, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """Run a subprocess command and return the completed process."""
    return subprocess.run(cmd, cwd=cwd, env=env, text=True, capture_output=True, check=False)


def flatten_canonical_cases(canonical: dict) -> list[dict]:
    """Flatten nested canonical-data.json test cases in declaration order."""
    cases: list[dict] = []

    def walk(nodes: list[dict]) -> None:
        for node in nodes:
            if "uuid" in node:
                cases.append(node)
            if "cases" in node:
                walk(node["cases"])

    walk(canonical.get("cases", []))
    return cases


def normalize_generated_header(text: str) -> list[str]:
    """Normalize Go's generated `// Commit:` provenance line for comparison."""
    normalized: list[str] = []
    for line in text.splitlines():
        if line.startswith("// Commit: "):
            normalized.append("// Commit: <NORMALIZED>")
        else:
            normalized.append(line)
    return normalized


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


def check_tests_toml_and_canonical(
    tests_toml_path: Path, canonical_path: Path, assertions: list[dict]
) -> dict:
    """Verify tests.toml matches canonical-data.json and documents sync anchors."""
    toml_text = tests_toml_path.read_text(encoding="utf-8")
    with tests_toml_path.open("rb") as f:
        toml_data = tomllib.load(f)

    canonical_data = json.loads(canonical_path.read_text(encoding="utf-8"))
    canonical_cases = flatten_canonical_cases(canonical_data)
    canonical_by_uuid = {c["uuid"]: c for c in canonical_cases}

    entries = {k: v for k, v in toml_data.items() if isinstance(v, dict)}
    exclusions = [u for u, meta in entries.items() if meta.get("include") is False]
    explicit_include_true = [u for u, meta in entries.items() if meta.get("include") is True]

    assertions.append({
        "name": "tests_toml_matches_canonical_count",
        "expected": len(canonical_cases),
        "actual": len(entries),
        "passed": len(entries) == len(canonical_cases) and len(entries) == 7,
    })
    assertions.append({
        "name": "tests_toml_zero_exclusions",
        "expected": 0,
        "actual": len(exclusions),
        "passed": len(exclusions) == 0,
    })
    assertions.append({
        "name": "tests_toml_no_redundant_include_true",
        "expected": 0,
        "actual": len(explicit_include_true),
        "passed": len(explicit_include_true) == 0,
    })

    # Anchor 1: Recreate every description key/value pair
    desc_mismatches = []
    for uuid, c in canonical_by_uuid.items():
        toml_entry = entries.get(uuid, {})
        if toml_entry.get("description") != c.get("description"):
            desc_mismatches.append(uuid)
    assertions.append({
        "name": "anchor_description_pairs_match_canonical",
        "expected": [],
        "actual": desc_mismatches,
        "passed": len(desc_mismatches) == 0 and set(entries.keys()) == set(canonical_by_uuid.keys()),
    })

    # Anchor 2: Recreate every reimplements key/value pair, where they exist in problem-specifications
    reimpl_mismatches = []
    for uuid, c in canonical_by_uuid.items():
        if entries.get(uuid, {}).get("reimplements") != c.get("reimplements"):
            reimpl_mismatches.append(uuid)
    assertions.append({
        "name": "anchor_reimplements_pairs_match_canonical",
        "expected": [],
        "actual": reimpl_mismatches,
        "passed": len(reimpl_mismatches) == 0,
    })

    # Anchor 3: Preserve any other key/value pair (documented in header, and gen/toml.go only excludes include=false)
    header_clean = toml_text.replace("`", "")
    header_has_anchors = all(line in header_clean for line in ANCHOR_LINES)
    assertions.append({
        "name": "anchor_tests_toml_header_documents_rules",
        "expected": True,
        "actual": header_has_anchors,
        "passed": header_has_anchors,
    })

    return {
        "total_entries": len(entries),
        "exclusion_count": len(exclusions),
        "uuids": list(entries.keys()),
        "descriptions": [c["description"] for c in canonical_cases],
    }


def check_maintenance_doc(doc_path: Path, assertions: list[dict]) -> dict:
    """Verify docs/maintenance/relative-distance.md explains the anchors and commands."""
    exists = doc_path.is_file()
    assertions.append({
        "name": "maintenance_doc_exists",
        "expected": True,
        "actual": exists,
        "passed": exists,
    })
    text = doc_path.read_text(encoding="utf-8") if exists else ""
    plain_text = text.replace("`", "")
    has_all_anchors = all(anchor in plain_text for anchor in ANCHOR_LINES)
    has_source_ref = "exercises/practice/relative-distance/.meta/tests.toml" in text
    has_gen_cmd = "GO111MODULE=off go run exercises/practice/relative-distance/.meta/gen.go" in text
    has_sync_cmd = "configlet sync" in text
    has_ownership = "Generated" in text and "By hand" in text

    assertions.append({
        "name": "maintenance_doc_identifies_anchor_source",
        "expected": True,
        "actual": has_all_anchors and has_source_ref,
        "passed": has_all_anchors and has_source_ref,
    })
    assertions.append({
        "name": "maintenance_doc_documents_repro_commands_and_ownership",
        "expected": True,
        "actual": has_gen_cmd and has_sync_cmd and has_ownership,
        "passed": has_gen_cmd and has_sync_cmd and has_ownership,
    })

    return {
        "path": "docs/maintenance/relative-distance.md",
        "exists": exists,
    }


def run_single_regeneration(
    repo_root: Path, canonical_path: Path, label: str
) -> tuple[int, str, str, str, list[str]]:
    """Regenerate cases_test.go from scratch in an isolated temporary workspace."""
    with tempfile.TemporaryDirectory(prefix=f"r63-t002-{label}-") as tmp:
        tmp_root = Path(tmp)
        ps_dir = tmp_root / "problem-specifications"
        ps_case_dir = ps_dir / "exercises" / "relative-distance"
        ps_case_dir.mkdir(parents=True)
        shutil.copyfile(canonical_path, ps_case_dir / "canonical-data.json")

        run_cmd(["git", "init", "-q"], ps_dir)
        run_cmd(["git", "add", "exercises/relative-distance/canonical-data.json"], ps_dir)
        commit_proc = run_cmd(
            [
                "git",
                "-c",
                "user.name=R63-T002 Check",
                "-c",
                "user.email=check@example.invalid",
                "commit",
                "-q",
                "-m",
                "snapshot canonical-data",
            ],
            ps_dir,
        )
        if commit_proc.returncode != 0:
            raise RuntimeError(f"git commit failed in {ps_dir}: {commit_proc.stderr}")

        go_tmp = tmp_root / "go"
        shutil.copytree(repo_root / "gen", go_tmp / "gen")
        shutil.copytree(repo_root / "gotools", go_tmp / "gotools")
        ex_tmp = go_tmp / "exercises" / "practice" / "relative-distance"
        shutil.copytree(repo_root / "exercises" / "practice" / "relative-distance", ex_tmp)

        cases_tmp = ex_tmp / "cases_test.go"
        cases_tmp.unlink()

        env = os.environ.copy()
        env["GO111MODULE"] = "off"
        gen_proc = run_cmd(
            ["go", "run", "exercises/practice/relative-distance/.meta/gen.go"],
            go_tmp,
            env=env,
        )
        generated_text = cases_tmp.read_text(encoding="utf-8") if cases_tmp.is_file() else ""
        commit_headers = [
            line for line in generated_text.splitlines() if line.startswith("// Commit: ")
        ]
        return (
            gen_proc.returncode,
            gen_proc.stdout.strip(),
            gen_proc.stderr.strip(),
            generated_text,
            commit_headers,
        )


def check_dual_regeneration(
    repo_root: Path,
    canonical_path: Path,
    repo_cases_path: Path,
    descriptions: list[str],
    assertions: list[dict],
) -> dict:
    """Regenerate cases_test.go in two fresh temp copies and compare against repo."""
    rc1, out1, err1, text1, hdr1 = run_single_regeneration(repo_root, canonical_path, "regen1")
    rc2, out2, err2, text2, hdr2 = run_single_regeneration(repo_root, canonical_path, "regen2")

    assertions.append({
        "name": "regen_copy1_returncode",
        "expected": 0,
        "actual": rc1,
        "passed": rc1 == 0 and bool(text1),
    })
    assertions.append({
        "name": "regen_copy2_returncode",
        "expected": 0,
        "actual": rc2,
        "passed": rc2 == 0 and bool(text2),
    })

    norm1 = normalize_generated_header(text1)
    norm2 = normalize_generated_header(text2)
    repo_text = repo_cases_path.read_text(encoding="utf-8")
    norm_repo = normalize_generated_header(repo_text)
    repo_hdr = [line for line in repo_text.splitlines() if line.startswith("// Commit: ")]

    diff_regen1_vs_regen2 = list(
        difflib.unified_diff(norm1, norm2, fromfile="regen1", tofile="regen2", lineterm="")
    )
    diff_regen1_vs_repo = list(
        difflib.unified_diff(norm_repo, norm1, fromfile="repo", tofile="regen1", lineterm="")
    )

    assertions.append({
        "name": "two_regenerations_match_after_header_normalization",
        "expected": 0,
        "actual": len(diff_regen1_vs_regen2),
        "passed": len(diff_regen1_vs_regen2) == 0,
    })
    assertions.append({
        "name": "regenerated_matches_repo_cases_after_header_normalization",
        "expected": 0,
        "actual": len(diff_regen1_vs_repo),
        "passed": len(diff_regen1_vs_repo) == 0,
    })

    missing_descriptions = [d for d in descriptions if f'"{d}"' not in text1]
    assertions.append({
        "name": "no_canonical_case_silently_dropped",
        "expected": [],
        "actual": missing_descriptions,
        "passed": len(missing_descriptions) == 0,
    })

    # Verify gen package unit tests pass as well
    env = os.environ.copy()
    env["GO111MODULE"] = "off"
    gen_test_proc = run_cmd(["go", "test", "-count=1", "./..."], repo_root / "gen", env=env)
    assertions.append({
        "name": "track_gen_package_tests_pass",
        "expected": 0,
        "actual": gen_test_proc.returncode,
        "passed": gen_test_proc.returncode == 0,
    })

    return {
        "regen1_returncode": rc1,
        "regen2_returncode": rc2,
        "repo_commit_header": repo_hdr[0] if repo_hdr else "",
        "regen1_commit_header": hdr1[0] if hdr1 else "",
        "regen2_commit_header": hdr2[0] if hdr2 else "",
        "diff_regen1_vs_regen2_lines": diff_regen1_vs_regen2,
        "diff_regen1_vs_repo_lines": diff_regen1_vs_repo,
        "gen_package_test_stdout": gen_test_proc.stdout.strip(),
        "regen1_stdout": out1,
        "regen1_stderr": err1,
        "regen2_stderr": err2,
    }


def run_temp_go_tests(
    exercise_dir: Path,
    solution_rel: str,
    test_rels: list[str],
    example_rel: str,
    descriptions: list[str],
    assertions: list[dict],
) -> dict:
    """Copy exercise with dotfiles to temp dir, check stub fails, substitute reference, run go test."""
    with tempfile.TemporaryDirectory(prefix="r63-t002-relativedistance-") as tmp:
        scratch_dir = Path(tmp) / "relative-distance"
        shutil.copytree(exercise_dir, scratch_dir)

        scratch_solution = scratch_dir / solution_rel
        scratch_example = scratch_dir / example_rel

        copied_dotfiles_ok = (scratch_dir / ".meta" / "tests.toml").is_file() and (
            scratch_dir / ".docs" / "instructions.md"
        ).is_file()
        assertions.append({
            "name": "scratch_copy_includes_dotfiles",
            "expected": True,
            "actual": copied_dotfiles_ok,
            "passed": copied_dotfiles_ok,
        })

        # Unmodified stub must fail
        stub_proc = run_cmd(["go", "test", "-count=1", "./..."], scratch_dir)
        stub_combined = stub_proc.stdout + stub_proc.stderr
        assertions.append({
            "name": "stub_unmodified_exits_nonzero",
            "expected": True,
            "actual": stub_proc.returncode != 0,
            "passed": stub_proc.returncode != 0,
        })
        assertions.append({
            "name": "stub_unmodified_reports_unimplemented",
            "expected": True,
            "actual": "Please implement the DegreeOfSeparation function" in stub_combined,
            "passed": "Please implement the DegreeOfSeparation function" in stub_combined,
        })

        # Substitute reference only inside temp copy
        shutil.copyfile(scratch_example, scratch_solution)
        all_tests_exist = all((scratch_dir / rel).is_file() for rel in test_rels)
        assertions.append({
            "name": "scratch_solution_substituted",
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

        passed_tests: list[str] = []
        failed_tests: list[str] = []
        skipped_tests: list[str] = []
        for line in json_proc.stdout.splitlines():
            if not line.strip():
                continue
            event = json.loads(line)
            test_name = event.get("Test")
            action = event.get("Action")
            if not test_name:
                continue
            if action == "pass":
                passed_tests.append(test_name)
            elif action == "fail":
                failed_tests.append(test_name)
            elif action == "skip":
                skipped_tests.append(test_name)

        top_level_passed = [t for t in passed_tests if "/" not in t]
        subtests_passed = [t for t in passed_tests if "/" in t]

        assertions.append({
            "name": "nonzero_executed_cases",
            "expected": "> 0",
            "actual": len(subtests_passed),
            "passed": len(subtests_passed) > 0,
        })
        assertions.append({
            "name": "top_level_test_count",
            "expected": 1,
            "actual": len(top_level_passed),
            "passed": len(top_level_passed) == 1,
        })
        assertions.append({
            "name": "subtest_count",
            "expected": len(descriptions),
            "actual": len(subtests_passed),
            "passed": len(subtests_passed) == len(descriptions),
        })
        assertions.append({
            "name": "zero_failed_or_skipped_tests",
            "expected": {"failed": 0, "skipped": 0},
            "actual": {"failed": len(failed_tests), "skipped": len(skipped_tests)},
            "passed": len(failed_tests) == 0 and len(skipped_tests) == 0,
        })

        expected_subtest_names = [f"TestDegreeOfSeparation/{d.replace(' ', '_')}" for d in descriptions]
        missing_subtests = [name for name in expected_subtest_names if name not in subtests_passed]
        assertions.append({
            "name": "all_canonical_subtests_passed",
            "expected": [],
            "actual": missing_subtests,
            "passed": len(missing_subtests) == 0,
        })

        return {
            "stub_command": "go test -count=1 ./...",
            "stub_returncode": stub_proc.returncode,
            "stub_panic_detected": "Please implement the DegreeOfSeparation function" in stub_combined,
            "plain_command": "go test -count=1 ./...",
            "plain_returncode": plain_proc.returncode,
            "plain_stdout": plain_proc.stdout.strip(),
            "plain_stderr": plain_proc.stderr.strip(),
            "json_command": "go test -json -count=1 ./...",
            "json_returncode": json_proc.returncode,
            "top_level_passed": top_level_passed,
            "subtests_passed": subtests_passed,
            "executed_case_count": len(subtests_passed),
            "failed_tests": failed_tests,
            "skipped_tests": skipped_tests,
        }


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    work_dir = Path(__file__).resolve().parent
    exercise_dir = repo_root / "exercises" / "practice" / "relative-distance"
    canonical_path = work_dir / "inputs" / "canonical-data.json"
    maintenance_doc_path = repo_root / "docs" / "maintenance" / "relative-distance.md"

    before_tree = sha256_tree(exercise_dir)
    assertions: list[dict] = []

    config_path = exercise_dir / ".meta" / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    files_cfg = config["files"]
    solution_rel = files_cfg["solution"][0]
    test_rels = files_cfg["test"]
    example_rel = files_cfg.get("example", files_cfg.get("exemplar"))[0]

    paths_to_check = [("solution", solution_rel), ("example", example_rel)] + [
        (f"test_{i}", rel) for i, rel in enumerate(test_rels)
    ]
    for label, rel in paths_to_check:
        exists = (exercise_dir / rel).is_file()
        assertions.append({
            "name": f"resolved_{label}_exists",
            "expected": True,
            "actual": exists,
            "passed": exists,
        })

    has_gen_go = (exercise_dir / ".meta" / "gen.go").is_file()
    assertions.append({
        "name": "exercise_gen_go_exists",
        "expected": True,
        "actual": has_gen_go,
        "passed": has_gen_go,
    })

    toml_summary = check_tests_toml_and_canonical(
        exercise_dir / ".meta" / "tests.toml", canonical_path, assertions
    )
    doc_summary = check_maintenance_doc(maintenance_doc_path, assertions)
    regen_summary = check_dual_regeneration(
        repo_root,
        canonical_path,
        exercise_dir / "cases_test.go",
        toml_summary["descriptions"],
        assertions,
    )
    go_test_result = run_temp_go_tests(
        exercise_dir,
        solution_rel,
        test_rels,
        example_rel,
        toml_summary["descriptions"],
        assertions,
    )

    after_tree = sha256_tree(exercise_dir)
    working_tree_unchanged = before_tree == after_tree
    assertions.append({
        "name": "exercise_working_tree_unchanged",
        "expected": True,
        "actual": working_tree_unchanged,
        "passed": working_tree_unchanged,
    })

    git_proc = run_cmd(
        ["git", "status", "--porcelain", "--", "exercises/practice/relative-distance"],
        repo_root,
    )
    git_clean = git_proc.returncode == 0 and git_proc.stdout.strip() == ""
    assertions.append({
        "name": "git_exercise_dir_clean",
        "expected": "",
        "actual": git_proc.stdout.strip(),
        "passed": git_clean,
    })

    failed_assertions = [a for a in assertions if not a["passed"]]
    overall_passed = len(failed_assertions) == 0

    report = {
        "task": "R63-T002",
        "exercise": "relative-distance",
        "status": "pass" if overall_passed else "fail",
        "inputs": {
            "exercise_dir": "exercises/practice/relative-distance",
            "config_json": "exercises/practice/relative-distance/.meta/config.json",
            "tests_toml": "exercises/practice/relative-distance/.meta/tests.toml",
            "gen_go": "exercises/practice/relative-distance/.meta/gen.go",
            "canonical_input_snapshot": "work/R63-T002/inputs/canonical-data.json",
            "maintenance_doc": doc_summary,
            "resolved_paths": {
                "solution": solution_rel,
                "test": test_rels,
                "example": example_rel,
            },
            "anchor_rules": ANCHOR_LINES,
        },
        "expected_vs_actual": {
            "tests_toml": {
                "expected_entries": 7,
                "actual_entries": toml_summary["total_entries"],
                "expected_exclusions": 0,
                "actual_exclusions": toml_summary["exclusion_count"],
                "uuids": toml_summary["uuids"],
            },
            "regeneration": regen_summary,
            "go_test": go_test_result,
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
        f"R63-T002 check {report['status'].upper()}: "
        f"{report['expected_vs_actual']['assertions_summary']['passed']}/"
        f"{report['expected_vs_actual']['assertions_summary']['total']} assertions passed; "
        f"executed_cases={go_test_result['executed_case_count']} "
        f"(top_level={go_test_result['top_level_passed']}); "
        f"saved {output_path.relative_to(repo_root)}"
    )

    if not overall_passed:
        for item in failed_assertions:
            print(f"FAILED: {item['name']} expected={item['expected']} actual={item['actual']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
