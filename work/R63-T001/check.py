#!/usr/bin/env python3
"""Independent verification script for R63-T001 (beer-song tests.toml audit).

Copies exercises/practice/beer-song into a temporary directory, substitutes the
maintained reference solution from .meta/config.json only inside that copy,
runs `go test -count=1 ./...` and `go test -json -count=1 ./...`, verifies the
8 canonical entries (0 exclusions) and 3 target UUID rationales against Go
behavior and existing tests, and saves verification outputs in work/R63-T001/.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

TARGET_UUIDS = {
    "5a02fd08-d336-4607-8006-246fe6fa9fb0": {
        "canonical_description": "first generic verse",
        "canonical_input": {"startBottles": 99, "takeDown": 1},
        "expected_verse_lines": (
            "99 bottles of beer on the wall, 99 bottles of beer.\n"
            "Take one down and pass it around, 98 bottles of beer on the wall."
        ),
        "go_test_mapping": (
            "Included in tests.toml (not excluded). Not tested standalone as Verse(99) "
            "in verseTestCases; TestBottlesVerse covers a generic plural verse via "
            "'a typical verse' (Verse(8)), and TestEntireSong covers verse 99 via "
            "Song() -> Verses(99, 0)."
        ),
        "go_operation": (
            "In .meta/example.go, Song() calls Verses(99, 0), which loops from start=99 "
            "down to stop=0 calling Verse(i). For n=99 (and n=8), Verse(n) executes the "
            "default fmt.Sprintf(\"%d bottles of beer on the wall, %d bottles of beer.\\n"
            "Take one down and pass it around, %d bottles of beer on the wall.\\n\", n, n, n-1) branch."
        ),
        "expected_subtests": [
            "TestBottlesVerse/a_typical_verse",
            "TestEntireSong",
        ],
        "required_comment_tokens": [
            "TestBottlesVerse/a_typical_verse",
            "TestEntireSong",
        ],
    },
    "77299ca6-545e-4217-a9cc-606b342e0187": {
        "canonical_description": "last generic verse",
        "canonical_input": {"startBottles": 3, "takeDown": 1},
        "expected_verse_lines": (
            "3 bottles of beer on the wall, 3 bottles of beer.\n"
            "Take one down and pass it around, 2 bottles of beer on the wall."
        ),
        "go_test_mapping": (
            "Included in tests.toml (not excluded). Directly tested in TestBottlesVerse "
            "by subtest 'another typical verse' (verse=3, expectedVerse=verse3)."
        ),
        "go_operation": (
            "In .meta/example.go, Verse(3) executes the default fmt.Sprintf(...) branch "
            "(since 3 > 2), producing plural '3 bottles' and '2 bottles'."
        ),
        "expected_subtests": [
            "TestBottlesVerse/another_typical_verse",
        ],
        "required_comment_tokens": [
            "TestBottlesVerse/another_typical_verse",
        ],
    },
    "102cbca0-b197-40fd-b548-e99609b06428": {
        "canonical_description": "verse with 2 bottles",
        "canonical_input": {"startBottles": 2, "takeDown": 1},
        "expected_verse_lines": (
            "2 bottles of beer on the wall, 2 bottles of beer.\n"
            "Take one down and pass it around, 1 bottle of beer on the wall."
        ),
        "go_test_mapping": (
            "Included in tests.toml (not excluded). Directly tested in TestBottlesVerse "
            "by subtest 'verse 2' (verse=2, expectedVerse=verse2)."
        ),
        "go_operation": (
            "In .meta/example.go, Verse(2) takes the dedicated `case n == 2:` branch "
            "to output singular '1 bottle' on the second line instead of '1 bottles'."
        ),
        "expected_subtests": [
            "TestBottlesVerse/verse_2",
        ],
        "required_comment_tokens": [
            "TestBottlesVerse/verse_2",
        ],
    },
}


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


def check_tests_toml(tests_toml_path: Path, assertions: list[dict]) -> dict:
    """Validate canonical entry counts, exclusion counts, and target UUID entries."""
    with tests_toml_path.open("rb") as f:
        data = tomllib.load(f)

    entries = {k: v for k, v in data.items() if isinstance(v, dict)}
    exclusions = [uuid for uuid, meta in entries.items() if meta.get("include") is False]

    assertions.append({
        "name": "tests_toml_entry_count",
        "expected": 8,
        "actual": len(entries),
        "passed": len(entries) == 8,
    })
    assertions.append({
        "name": "tests_toml_exclusion_count",
        "expected": 0,
        "actual": len(exclusions),
        "passed": len(exclusions) == 0,
    })

    for uuid, spec in TARGET_UUIDS.items():
        meta = entries.get(uuid)
        desc = meta.get("description") if isinstance(meta, dict) else None
        included = isinstance(meta, dict) and meta.get("include") is not False
        comment = meta.get("comment") if isinstance(meta, dict) else None
        has_comment_tokens = isinstance(comment, str) and all(
            tok in comment for tok in spec["required_comment_tokens"]
        )
        assertions.append({
            "name": f"tests_toml_uuid_{uuid}",
            "expected": {
                "present": True,
                "included": True,
                "description": spec["canonical_description"],
                "has_test_comment": True,
            },
            "actual": {
                "present": meta is not None,
                "included": included,
                "description": desc,
                "has_test_comment": has_comment_tokens,
            },
            "passed": meta is not None and included and desc == spec["canonical_description"] and has_comment_tokens,
        })

    return {
        "total_entries": len(entries),
        "exclusion_count": len(exclusions),
        "excluded_uuids": exclusions,
        "uuids": list(entries.keys()),
    }


def check_rationales(
    instructions_text: str,
    test_text: str,
    example_text: str,
    exercise_dir: Path,
    assertions: list[dict],
) -> dict[str, dict]:
    """Independently check each selected UUID against docs, tests, and reference code."""
    has_generator = (exercise_dir / ".meta" / "gen.go").exists()
    assertions.append({
        "name": "no_gen_go_handwritten_contract",
        "expected": False,
        "actual": has_generator,
        "passed": not has_generator,
    })

    checks_by_uuid = {
        "5a02fd08-d336-4607-8006-246fe6fa9fb0": [
            ("instructions_has_verse_99", TARGET_UUIDS["5a02fd08-d336-4607-8006-246fe6fa9fb0"]["expected_verse_lines"] in instructions_text),
            ("test_has_typical_verse_8", '{"a typical verse", 8, verse8, false}' in test_text),
            ("test_has_entire_song_99_to_0", "func TestEntireSong" in test_text and "Verses(99, 0)" in test_text and "Song()" in test_text),
            ("example_song_calls_verses_99_0", "result, _ = Verses(99, 0)" in example_text),
            ("example_default_branch_sprintf", "default:\n\t\tresult = fmt.Sprintf(" in example_text),
        ],
        "77299ca6-545e-4217-a9cc-606b342e0187": [
            ("instructions_has_verse_3", TARGET_UUIDS["77299ca6-545e-4217-a9cc-606b342e0187"]["expected_verse_lines"] in instructions_text),
            ("test_has_another_typical_verse_3", '{"another typical verse", 3, verse3, false}' in test_text),
            ("example_default_handles_gt_2", "case n == 2:" in example_text and "default:\n\t\tresult = fmt.Sprintf(" in example_text),
        ],
        "102cbca0-b197-40fd-b548-e99609b06428": [
            ("instructions_has_verse_2", TARGET_UUIDS["102cbca0-b197-40fd-b548-e99609b06428"]["expected_verse_lines"] in instructions_text),
            ("test_has_verse_2", '{"verse 2", 2, verse2, false}' in test_text),
            ("example_has_case_n_eq_2_singular_bottle", "case n == 2:" in example_text and "1 bottle of beer on the wall." in example_text),
        ],
    }

    rationales_report: dict[str, dict] = {}
    for uuid, spec in TARGET_UUIDS.items():
        subchecks = checks_by_uuid[uuid]
        for check_name, ok in subchecks:
            assertions.append({
                "name": f"{uuid}_{check_name}",
                "expected": True,
                "actual": ok,
                "passed": ok,
            })
        rationales_report[uuid] = {
            "canonical_description": spec["canonical_description"],
            "canonical_input": spec["canonical_input"],
            "include_in_tests_toml": True,
            "go_test_mapping": spec["go_test_mapping"],
            "go_operation": spec["go_operation"],
            "verified_checks": {name: ok for name, ok in subchecks},
        }

    return rationales_report


def check_maintenance_doc(doc_path: Path, assertions: list[dict]) -> dict:
    """Verify docs/maintenance/beer-song.md documents each target UUID and Go test."""
    exists = doc_path.is_file()
    assertions.append({
        "name": "maintenance_doc_exists",
        "expected": True,
        "actual": exists,
        "passed": exists,
    })

    doc_text = doc_path.read_text(encoding="utf-8") if exists else ""
    for uuid, spec in TARGET_UUIDS.items():
        has_mapping = uuid in doc_text and all(
            tok in doc_text for tok in spec["required_comment_tokens"]
        )
        assertions.append({
            "name": f"maintenance_doc_maps_{uuid}",
            "expected": True,
            "actual": has_mapping,
            "passed": has_mapping,
        })

    return {"path": "docs/maintenance/beer-song.md", "exists": exists}


def run_temp_go_tests(
    exercise_dir: Path,
    solution_rel: str,
    test_rel: str,
    example_rel: str,
    assertions: list[dict],
) -> dict:
    """Copy exercise with dotfiles to temp dir, substitute reference, and run go test."""
    with tempfile.TemporaryDirectory(prefix="r63-t001-beer-song-") as tmp:
        scratch_dir = Path(tmp) / "beer-song"
        shutil.copytree(exercise_dir, scratch_dir)

        scratch_solution = scratch_dir / solution_rel
        scratch_test = scratch_dir / test_rel
        scratch_example = scratch_dir / example_rel

        copied_dotfiles_ok = (scratch_dir / ".meta" / "tests.toml").exists() and (
            scratch_dir / ".docs" / "instructions.md"
        ).exists()
        assertions.append({
            "name": "scratch_copy_includes_dotfiles",
            "expected": True,
            "actual": copied_dotfiles_ok,
            "passed": copied_dotfiles_ok,
        })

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
            "actual": "Please implement the" in stub_combined,
            "passed": "Please implement the" in stub_combined,
        })

        shutil.copyfile(scratch_example, scratch_solution)
        assertions.append({
            "name": "scratch_solution_substituted",
            "expected": True,
            "actual": scratch_solution.read_bytes() == scratch_example.read_bytes() and scratch_test.exists(),
            "passed": scratch_solution.read_bytes() == scratch_example.read_bytes() and scratch_test.exists(),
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
            "name": "top_level_test_count",
            "expected": 3,
            "actual": len(top_level_passed),
            "passed": len(top_level_passed) == 3,
        })
        assertions.append({
            "name": "subtest_count",
            "expected": 11,
            "actual": len(subtests_passed),
            "passed": len(subtests_passed) == 11,
        })
        assertions.append({
            "name": "total_passed_test_events",
            "expected": 14,
            "actual": len(passed_tests),
            "passed": len(passed_tests) == 14,
        })
        assertions.append({
            "name": "zero_failed_or_skipped_tests",
            "expected": {"failed": 0, "skipped": 0},
            "actual": {"failed": len(failed_tests), "skipped": len(skipped_tests)},
            "passed": len(failed_tests) == 0 and len(skipped_tests) == 0,
        })

        for uuid, spec in TARGET_UUIDS.items():
            for test_name in spec["expected_subtests"]:
                assertions.append({
                    "name": f"executed_{uuid}_{test_name}",
                    "expected": True,
                    "actual": test_name in passed_tests,
                    "passed": test_name in passed_tests,
                })

        return {
            "stub_command": "go test -count=1 ./...",
            "stub_returncode": stub_proc.returncode,
            "stub_panic_detected": "Please implement the" in stub_combined,
            "plain_command": "go test -count=1 ./...",
            "plain_returncode": plain_proc.returncode,
            "plain_stdout": plain_proc.stdout.strip(),
            "plain_stderr": plain_proc.stderr.strip(),
            "json_command": "go test -json -count=1 ./...",
            "json_returncode": json_proc.returncode,
            "top_level_passed": top_level_passed,
            "subtests_passed": subtests_passed,
            "failed_tests": failed_tests,
            "skipped_tests": skipped_tests,
        }


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    work_dir = Path(__file__).resolve().parent
    exercise_dir = repo_root / "exercises" / "practice" / "beer-song"

    before_tree = sha256_tree(exercise_dir)
    assertions: list[dict] = []

    config_path = exercise_dir / ".meta" / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    files_cfg = config["files"]
    solution_rel = files_cfg["solution"][0]
    test_rel = files_cfg["test"][0]
    example_rel = files_cfg.get("example", files_cfg.get("exemplar"))[0]

    for label, rel in [("solution", solution_rel), ("test", test_rel), ("example", example_rel)]:
        exists = (exercise_dir / rel).is_file()
        assertions.append({
            "name": f"resolved_{label}_exists",
            "expected": True,
            "actual": exists,
            "passed": exists,
        })

    tests_toml_summary = check_tests_toml(exercise_dir / ".meta" / "tests.toml", assertions)

    instructions_text = (exercise_dir / ".docs" / "instructions.md").read_text(encoding="utf-8")
    test_text = (exercise_dir / test_rel).read_text(encoding="utf-8")
    example_text = (exercise_dir / example_rel).read_text(encoding="utf-8")
    rationales = check_rationales(instructions_text, test_text, example_text, exercise_dir, assertions)
    maintenance_doc = check_maintenance_doc(repo_root / "docs" / "maintenance" / "beer-song.md", assertions)

    go_test_result = run_temp_go_tests(exercise_dir, solution_rel, test_rel, example_rel, assertions)

    after_tree = sha256_tree(exercise_dir)
    working_tree_unchanged = before_tree == after_tree
    assertions.append({
        "name": "exercise_working_tree_unchanged",
        "expected": True,
        "actual": working_tree_unchanged,
        "passed": working_tree_unchanged,
    })

    git_diff_proc = run_cmd(
        [
            "git",
            "status",
            "--porcelain",
            "--",
            "exercises/practice/beer-song/beer_song.go",
            "exercises/practice/beer-song/beer_song_test.go",
            "exercises/practice/beer-song/.meta/example.go",
        ],
        repo_root,
    )
    git_clean = git_diff_proc.returncode == 0 and git_diff_proc.stdout.strip() == ""
    assertions.append({
        "name": "git_learner_and_reference_files_clean",
        "expected": "",
        "actual": git_diff_proc.stdout.strip(),
        "passed": git_clean,
    })

    failed_assertions = [a for a in assertions if not a["passed"]]
    overall_passed = len(failed_assertions) == 0

    report = {
        "task": "R63-T001",
        "exercise": "beer-song",
        "status": "pass" if overall_passed else "fail",
        "inputs": {
            "exercise_dir": "exercises/practice/beer-song",
            "config_json": "exercises/practice/beer-song/.meta/config.json",
            "tests_toml": "exercises/practice/beer-song/.meta/tests.toml",
            "maintenance_doc": maintenance_doc,
            "resolved_paths": {
                "solution": solution_rel,
                "test": test_rel,
                "example": example_rel,
            },
            "selected_uuids": list(TARGET_UUIDS.keys()),
        },
        "expected_vs_actual": {
            "tests_toml": {
                "expected_entries": 8,
                "actual_entries": tests_toml_summary["total_entries"],
                "expected_exclusions": 0,
                "actual_exclusions": tests_toml_summary["exclusion_count"],
                "uuids": tests_toml_summary["uuids"],
            },
            "go_test": go_test_result,
            "assertions_summary": {
                "total": len(assertions),
                "passed": len(assertions) - len(failed_assertions),
                "failed": len(failed_assertions),
            },
            "assertions": assertions,
        },
        "rationales": rationales,
        "tool_versions": collect_tool_versions(repo_root),
    }

    output_path = work_dir / "results.json"
    output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(
        f"R63-T001 check {report['status'].upper()}: "
        f"{report['expected_vs_actual']['assertions_summary']['passed']}/"
        f"{report['expected_vs_actual']['assertions_summary']['total']} assertions passed; "
        f"go test={go_test_result['top_level_passed']} ({len(go_test_result['subtests_passed'])} subtests); "
        f"saved {output_path.relative_to(repo_root)}"
    )

    if not overall_passed:
        for item in failed_assertions:
            print(f"FAILED: {item['name']} expected={item['expected']} actual={item['actual']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
