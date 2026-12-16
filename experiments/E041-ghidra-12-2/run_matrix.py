#!/usr/bin/env python3
"""Run the four isolated Ghidra/JDK configurations without changing the canonical pipeline."""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys

from summarize import summarize

ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = ROOT / "experiments/E041-ghidra-12-2"
PACKED_SHA256 = "a6928b0bb7cda0303ac8daf8690efc56ef1792dddaccb5c6f3d85af1f68d3664"
UNPACKED_SHA256 = "6fd8c5ef995358ff8e5e47d60de61dccd7bdf8e73f2f584018fcfe4c8c713188"
CANONICAL_SHA256 = {
    "tools/static/ghidra/GoalSetup.java": "68e7e5d77c918633a860048e93b88cf9d8f76e6303125d53e213cd7b075b3971",
    "tools/static/decompile.sh": "d534bff23dcd9bb7169749daac3ebd38d3d4a33d9ef19d7453641c5c6b4b25a0",
    "static/goal-exe/decompiled/README.md": "2d0c51fe668d488293a5eee581fa2083e9df4100f19d6d2f04424f84e37673eb",
}
CONFIGS = {
    "12.1.4-stock": ("12.1.4", "ghidra_12.1.4_PUBLIC", "jdk-21.0.12.1+1", "21.0.12.1", "stock"),
    "12.1.4-adjusted": ("12.1.4", "ghidra_12.1.4_PUBLIC", "jdk-21.0.12.1+1", "21.0.12.1", "adjusted"),
    "12.2-stock": ("12.2", "ghidra_12.2_PUBLIC", "jdk-25.0.5.1+2", "25.0.5.1", "stock"),
    "12.2-adjusted": ("12.2", "ghidra_12.2_PUBLIC", "jdk-25.0.5.1+2", "25.0.5.1", "adjusted"),
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def properties(path: Path) -> dict[str, str]:
    result = {}
    for line in path.read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            result[key] = value
    return result


def new_work(unit: str) -> Path:
    value = subprocess.check_output(
        [sys.executable, str(ROOT / "tools/static/ghidra_work.py"), "new", unit], text=True)
    return Path(value.strip())


def run_case(name: str, packed: Path, output_root: Path) -> None:
    version, ghidra_dir, jdk_dir, java_expected, mode = CONFIGS[name]
    ghidra = Path.home() / "tools" / ghidra_dir
    java_home = Path.home() / "tools" / jdk_dir
    props = properties(ghidra / "Ghidra/application.properties")
    if props["application.version"] != version:
        raise RuntimeError(f"{ghidra} is not Ghidra {version}")
    java_version = subprocess.run(
        [str(java_home / "bin/java"), "-version"], text=True, capture_output=True, check=True)
    java_lines = (java_version.stderr + java_version.stdout).strip().splitlines()
    if f'"{java_expected}"' not in java_lines[0]:
        raise RuntimeError(f"{java_home} is not JDK {java_expected}: {java_lines[0]}")

    output = output_root / name
    output.mkdir(parents=True)
    work = new_work("E041-" + output_root.name + "-" + name)
    raw = work / "raw"
    project = work / "project"
    temporary = work / "tmp"
    for directory in (raw, project, temporary):
        directory.mkdir()
    unpacked = work / "goal.exe"
    with (work / "unpack.log").open("w") as log:
        subprocess.run([sys.executable, str(ROOT / "tools/static/unlzexe.py"), str(packed),
                        str(unpacked)], stdout=log, stderr=subprocess.STDOUT, check=True)
    if sha256(unpacked) != UNPACKED_SHA256:
        raise RuntimeError(f"unpacked digest mismatch for {name}: {sha256(unpacked)}")

    census = EXPERIMENT / "inputs/branch-census.tsv"
    routines = ROOT / "static/goal-exe/routines.tsv"
    scripts = f"{EXPERIMENT / 'ghidra'};{ROOT / 'tools/static/ghidra'}"
    command = [str(ghidra / "support/analyzeHeadless"), str(project), "goal",
               "-import", str(unpacked), "-loader", "MzLoader",
               "-processor", "x86:LE:16:Real Mode", "-scriptPath", scripts,
               "-preScript", "E041Load.java", str(raw), str(unpacked), "8192"]
    if mode == "adjusted":
        command += ["-preScript", "GoalSetup.java", str(routines), str(raw / "segmap.tsv")]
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
    script_errors = [line for line in log_text.splitlines() if "SCRIPT ERROR" in line]
    if completed.returncode != 0 or script_errors:
        failure = {"status": "failed", "case": name, "started": started, "finished": now(),
                   "exit_code": completed.returncode, "script_errors": script_errors,
                   "private_work_directory": str(work)}
        (output / "failure.json").write_text(json.dumps(failure, indent=2) + "\n")
        raise RuntimeError(f"{name} failed; private log: {work / 'ghidra.log'}")
    required = ["load-blocks.tsv", "load-probes.tsv", "load-summary.tsv", "branches-auto.tsv",
                "branches-forced.tsv", "routines-auto.tsv", "routines-forced.tsv"]
    missing = [filename for filename in required if not (raw / filename).is_file()]
    if missing:
        raise RuntimeError(f"{name} lacks audit outputs: {missing}")

    summary = summarize(raw, output)
    manifest = {
        "status": "complete",
        "case": name,
        "mode": mode,
        "started": started,
        "finished": now(),
        "platform": platform.platform(),
        "ghidra": {
            "home": str(ghidra),
            "version": props["application.version"],
            "revision": props["application.revision.ghidra"],
            "build_date": props["application.build.date"],
            "archive": "ghidra_12.1.4_PUBLIC_20260921.zip" if version == "12.1.4"
                       else "ghidra_12.2_PUBLIC_20261016.zip",
            "archive_sha256": "ddac49f903da9d5bac833e5cc79395098b9c33cfd3279be5f31bd00387d2d4db"
                              if version == "12.1.4" else
                              "2c2cd776db3c1f6a097ba418922378ac3649cadd5e844a6f5f088ae628a7be67",
        },
        "jdk": {"home": str(java_home), "version_output": java_lines,
                "archive_sha256": "ce79869e1307ed8ee1e2baa86a412b1eb5b75d10a01006d788a6f968bcfaee94"
                                  if version == "12.1.4" else
                                  "760f91b22c3efc9bd1b64ff950598231be82928cc807e30691a0e7a2995a62c0"},
        "input": {"packed_sha256": sha256(packed), "packed_bytes": packed.stat().st_size,
                  "unpacked_sha256": sha256(unpacked), "unpacked_bytes": unpacked.stat().st_size},
        "loader": {"name": "MzLoader", "processor": "x86:LE:16:Real Mode",
                   "compiler_spec": summary["load"]["summary"]["compiler_spec"],
                   "initial_segment": "1000", "analysis": "Ghidra defaults",
                   "max_cpu": 2, "fresh_project": True, "delete_project": True},
        "scripts": {
            "pre": ["E041Load.java"] + (["GoalSetup.java"] if mode == "adjusted" else []),
            "post": ["E041Analysis.java (auto audit, then force only missing sources)"],
            "canonical_sha256": {path: sha256(ROOT / path) for path in CANONICAL_SHA256},
        },
        "raw_audit_sha256": summary["private_raw_sha256"],
        "summary_sha256": sha256(output / "summary.json"),
    }
    (output / "run-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"{name}: complete; private raw data retained at {work}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True, help="new output name under experiments/E041.../out")
    parser.add_argument("--input", type=Path, default=ROOT / ".cache/goal2/GOAL.EXE")
    parser.add_argument("--cases", choices=list(CONFIGS), nargs="+", default=list(CONFIGS))
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.run_id):
        parser.error("invalid run id")
    packed = args.input.resolve()
    if sha256(packed) != PACKED_SHA256:
        parser.error(f"packed input digest mismatch: {sha256(packed)}")
    for path, expected in CANONICAL_SHA256.items():
        if sha256(ROOT / path) != expected:
            parser.error(f"canonical file changed before run: {path}")

    output_root = EXPERIMENT / "out" / args.run_id
    if output_root.exists() and not args.resume:
        parser.error(f"output exists (use --resume or a new run id): {output_root}")
    output_root.mkdir(parents=True, exist_ok=True)
    lock_path = Path.home() / "goal2-ghidra-work" / "E041-matrix.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("another E041 matrix holds the Ghidra lock")
        for name in args.cases:
            if args.resume and (output_root / name / "run-manifest.json").is_file():
                print(f"{name}: already complete", flush=True)
                continue
            run_case(name, packed, output_root)
        for path, expected in CANONICAL_SHA256.items():
            if sha256(ROOT / path) != expected:
                raise RuntimeError(f"canonical file changed during run: {path}")
        matrix = {"run_id": args.run_id, "finished": now(), "cases": args.cases,
                  "input_packed_sha256": PACKED_SHA256, "input_unpacked_sha256": UNPACKED_SHA256,
                  "canonical_sha256": CANONICAL_SHA256}
        (output_root / "matrix.json").write_text(json.dumps(matrix, indent=2) + "\n")
    print(f"matrix outputs: {output_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
