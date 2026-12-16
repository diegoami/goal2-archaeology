#!/usr/bin/env python3
"""Run stock and adjusted Ghidra imports of E041's synthetic MZ fixtures."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys

from run_matrix import CONFIGS, ROOT, EXPERIMENT, new_work, now, properties, sha256
from summarize import summarize


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--select", action="append", default=[],
                        help="fixture:configuration; repeatable (default: all)")
    parser.add_argument("--fixture-root", type=Path, default=EXPERIMENT / "fixtures/mz")
    args = parser.parse_args()
    fixture_root = args.fixture_root.resolve()
    fixture_names = ["relative-branches", "segment-start"]
    selections = args.select or [f"{fixture}:{case}" for fixture in fixture_names for case in CONFIGS]
    output_root = EXPERIMENT / "out" / args.run_id
    if output_root.exists():
        parser.error(f"output exists: {output_root}")
    output_root.mkdir(parents=True)
    lock_path = Path.home() / "goal2-ghidra-work" / "E041-matrix.lock"
    with lock_path.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("another E041 run holds the Ghidra lock")
        for selection in selections:
            try:
                fixture_name, case = selection.split(":", 1)
            except ValueError:
                parser.error(f"invalid selection {selection}")
            if fixture_name not in fixture_names or case not in CONFIGS:
                parser.error(f"invalid selection {selection}")
            fixture = fixture_root / fixture_name
            fixture_manifest = json.loads((fixture / "manifest.json").read_text())
            image = fixture / "fixture.exe"
            if sha256(image) != fixture_manifest["sha256"]:
                raise RuntimeError(f"fixture digest mismatch: {image}")
            version, ghidra_dir, jdk_dir, java_expected, mode = CONFIGS[case]
            ghidra = Path.home() / "tools" / ghidra_dir
            java_home = Path.home() / "tools" / jdk_dir
            props = properties(ghidra / "Ghidra/application.properties")
            if props["application.version"] != version:
                raise RuntimeError(f"wrong Ghidra for {case}: {props['application.version']}")
            java = subprocess.run([str(java_home / "bin/java"), "-version"],
                                  capture_output=True, text=True, check=True)
            java_lines = (java.stderr + java.stdout).strip().splitlines()
            if f'"{java_expected}"' not in java_lines[0]:
                raise RuntimeError(f"wrong JDK for {case}: {java_lines[0]}")

            name = f"{fixture_name}-{case}"
            output = output_root / name
            output.mkdir()
            work = new_work("E041-" + args.run_id + "-" + name)
            raw = work / "raw"
            project = work / "project"
            temporary = work / "tmp"
            for directory in (raw, project, temporary):
                directory.mkdir()
            routines = fixture / "routines.tsv"
            census = fixture / "branch-census.tsv"
            scripts = f"{EXPERIMENT / 'ghidra'};{ROOT / 'tools/static/ghidra'}"
            command = [str(ghidra / "support/analyzeHeadless"), str(project), "synthetic",
                       "-import", str(image), "-loader", "MzLoader",
                       "-processor", "x86:LE:16:Real Mode", "-scriptPath", scripts,
                       "-preScript", "E041Load.java", str(raw), str(image),
                       str(fixture_manifest["header_bytes"]), str(fixture / "probes.tsv")]
            if mode == "adjusted":
                command += ["-preScript", "E041SyntheticSetup.java", str(routines),
                            str(raw / "segmap.tsv")]
            command += ["-postScript", "E041Analysis.java", str(raw), mode, str(census), str(routines)]
            if mode == "adjusted":
                command += [str(raw / "segmap.tsv")]
            command += ["-deleteProject", "-max-cpu", "2"]
            environment = os.environ.copy()
            environment.update({"JAVA_HOME": str(java_home), "TMPDIR": str(temporary),
                                "TMP": str(temporary), "TEMP": str(temporary)})
            started = now()
            with (work / "ghidra.log").open("w") as log:
                completed = subprocess.run(command, cwd=ROOT, env=environment, stdout=log,
                                           stderr=subprocess.STDOUT)
            log_text = (work / "ghidra.log").read_text(errors="replace")
            errors = [line for line in log_text.splitlines() if "SCRIPT ERROR" in line]
            if completed.returncode or errors:
                (output / "failure.json").write_text(json.dumps({
                    "status": "failed", "exit_code": completed.returncode, "script_errors": errors,
                    "private_work_directory": str(work)}, indent=2) + "\n")
                raise RuntimeError(f"{name} failed; see {work / 'ghidra.log'}")
            summary = summarize(raw, output, tuple(fixture_manifest["required_branches"]),
                                tuple(fixture_manifest["required_routines"]))
            manifest = {
                "status": "complete", "fixture": fixture_manifest, "case": case, "mode": mode,
                "started": started, "finished": now(), "ghidra": props,
                "jdk_version_output": java_lines,
                "loader": {"name": "MzLoader", "processor": "x86:LE:16:Real Mode",
                           "compiler_spec": summary["load"]["summary"]["compiler_spec"],
                           "initial_segment": "1000", "analysis": "Ghidra defaults",
                           "fresh_project": True, "max_cpu": 2},
                "raw_audit_sha256": summary["private_raw_sha256"],
                "summary_sha256": sha256(output / "summary.json"),
            }
            (output / "run-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
            print(f"{name}: complete; private raw data retained at {work}", flush=True)
    (output_root / "synthetic-matrix.json").write_text(json.dumps({
        "run_id": args.run_id, "selections": selections, "finished": now()}, indent=2) + "\n")
    print(f"synthetic outputs: {output_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
