#!/usr/bin/env python3
"""Turn private E041 Ghidra tables into address-only, shareable measurements."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path

REQUIRED_BRANCHES = ("000E:054B", "0791:2581", "1771:9810")
REQUIRED_ROUTINES = ("000E:045D", "0791:A260", "1771:10E7", "2138:0000", "2139:0000")


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def branch_phase(items: list[dict[str, str]]) -> dict:
    decoded = [row for row in items if row["decoded"] == "true"]
    missing = [row for row in items if row["decoded"] != "true"]
    wrong = [row for row in decoded if row["flow_target_match"] != "true"]
    wrong_refs = [row for row in decoded if row["reference_target_match"] != "true"]
    calls = [row for row in items if row["opcode"].startswith("E8")]
    decoded_calls = [row for row in calls if row["decoded"] == "true"]
    wraps = [row for row in decoded if row["ip_wrap"] == "1"]
    return {
        "branches": len(items),
        "decoded": len(decoded),
        "missing_decode": len(missing),
        "missing_decode_sources": [row["listing_source"] for row in missing],
        "correct_flow_target": len(decoded) - len(wrong),
        "wrong_flow_target": len(wrong),
        "correct_flow_reference": len(decoded) - len(wrong_refs),
        "wrong_flow_reference": len(wrong_refs),
        "wrong_flow_by_segment": dict(sorted(collections.Counter(
            row["listing_source"].split(":")[0] for row in wrong).items())),
        "wrong_flow_by_mnemonic": dict(sorted(collections.Counter(
            row["mnemonic"] for row in wrong).items())),
        "near_calls": len(calls),
        "decoded_near_calls": len(decoded_calls),
        "wrong_near_calls": sum(row["flow_target_match"] != "true" for row in decoded_calls),
        "decoded_ip_wraps": len(wraps),
        "wrong_ip_wraps": sum(row["flow_target_match"] != "true" for row in wraps),
    }


def selected(row: dict[str, str]) -> dict[str, str]:
    keys = (
        "listing_source", "ghidra_source", "expected_listing", "expected_ghidra",
        "decoded", "instruction", "source_cs", "target_cs", "source_block", "target_block",
        "flows", "flow_linear", "flow_target_match", "flow_references", "reference_linear",
        "reference_target_match", "function_at_expected", "functions_at_flows",
        "containing_function", "ip_wrap",
    )
    return {key: row[key] for key in keys}


def summarize(raw: Path, output: Path, required_branches: tuple[str, ...] = REQUIRED_BRANCHES,
              required_routines: tuple[str, ...] = REQUIRED_ROUTINES) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    load_probes = []
    for row in rows(raw / "load-probes.tsv"):
        load_probes.append({key: row[key] for key in (
            "case", "listing", "ghidra", "block", "block_start", "block_end", "length",
            "bytes_equal")})
    load_blocks = rows(raw / "load-blocks.tsv")
    with (output / "segments.tsv").open("x", newline="") as stream:
        fields = ["name", "start", "end", "linear_start", "linear_end", "size", "initialized",
                  "permissions", "source"]
        writer = csv.DictWriter(stream, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows({key: row[key] or "-" for key in fields} for row in load_blocks)
    if (raw / "segmap.tsv").is_file():
        (output / "analysis-segmap.tsv").write_bytes((raw / "segmap.tsv").read_bytes())

    auto = rows(raw / "branches-auto.tsv")
    forced = rows(raw / "branches-forced.tsv")
    routines_auto = rows(raw / "routines-auto.tsv")
    routines_forced = rows(raw / "routines-forced.tsv")
    wrong_rows = []
    for phase, items in (("auto", auto), ("forced", forced)):
        for row in items:
            if row["decoded"] == "true" and row["flow_target_match"] != "true":
                wrong_rows.append({key: row[key] for key in (
                    "mnemonic", "listing_source", "expected_listing", "flows", "flow_references",
                    "function_at_expected", "functions_at_flows", "ip_wrap")} | {"phase": phase})
    with (output / "wrong-targets.tsv").open("x", newline="") as stream:
        fields = ["phase", "mnemonic", "listing_source", "expected_listing", "flows",
                  "flow_references", "function_at_expected", "functions_at_flows", "ip_wrap"]
        writer = csv.DictWriter(stream, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(wrong_rows)

    log = (raw.parent / "ghidra.log").read_text(errors="replace")
    setup_lines = [line.strip() for line in log.splitlines() if "GOALSETUP" in line]
    raw_digests = {path.name: digest(path) for path in sorted(raw.glob("*.tsv"))}
    raw_digests["ghidra.log"] = digest(raw.parent / "ghidra.log")
    result = {
        "load": {
            "summary": {row["key"]: row["value"] for row in rows(raw / "load-summary.tsv")},
            "probes": load_probes,
            "all_probe_bytes_equal_unpacked_file": all(
                row["bytes_equal"] == "true" for row in load_probes),
            "blocks": len(load_blocks),
        },
        "branches": {"auto": branch_phase(auto), "forced": branch_phase(forced)},
        "required_branch_cases": {
            key: {"auto": selected(next(row for row in auto if row["listing_source"] == key)),
                  "forced": selected(next(row for row in forced if row["listing_source"] == key))}
            for key in required_branches
        },
        "routines": {
            "total": len(routines_auto),
            "auto_function_entries": sum(bool(row["function_at_entry"]) for row in routines_auto),
            "forced_function_entries": sum(bool(row["function_at_entry"]) for row in routines_forced),
            "required_entries": {
                key: {"auto": next(row for row in routines_auto if row["listing"] == key),
                      "forced": next(row for row in routines_forced if row["listing"] == key)}
                for key in required_routines
            },
        },
        "goalsetup_log_lines": setup_lines,
        "private_raw_sha256": raw_digests,
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = summarize(args.raw, args.output)
    print(json.dumps({"load": result["load"], "branches": result["branches"],
                      "routines": {key: value for key, value in result["routines"].items()
                                   if key != "required_entries"}}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
