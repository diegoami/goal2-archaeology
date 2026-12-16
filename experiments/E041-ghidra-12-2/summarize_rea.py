#!/usr/bin/env python3
"""Extract address-only E041 results from private REA 7.0.0 JSON responses."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

CASES = {
    "synthetic-ordinary": {"source": "0x18100", "listing": "0800:0100", "expected": "0800:0200"},
    "synthetic-crossing": {"source": "0x19000", "listing": "0800:1000", "expected": "0800:8F03"},
    "synthetic-wrap": {"source": "0x27ff0", "listing": "0800:FFF0", "expected": "0800:0013"},
    "original-ordinary": {"source": "0x1062b", "listing": "000E:054B", "expected": "000E:045D"},
    "original-crossing": {"source": "0x19e91", "listing": "0791:2581", "expected": "0791:A260"},
    "original-wrap": {"source": "0x30f20", "listing": "1771:9810", "expected": "1771:10E7"},
    "synthetic-mz-crossing": {"source": "0x19000", "listing": "0800:1000", "expected": "0800:8F03"},
}
PRIMARY_CASES = ("synthetic-ordinary", "synthetic-crossing", "synthetic-wrap",
                 "original-ordinary", "original-crossing", "original-wrap")
EXPECTED_INPUTS = {
    "synthetic": "303270ccb55b008762bb652d5213bf4ffe4bd40e1b87e6349ad967962802d651",
    "original": "6fd8c5ef995358ff8e5e47d60de61dccd7bdf8e73f2f584018fcfe4c8c713188",
    "segment-synthetic": "9420af187b2d5132718be0913e383db478a7b357ce218cb408948da4241543c6",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(raw: Path, name: str) -> dict:
    value = json.loads((raw / f"{name}.json").read_text())
    if value.get("error"):
        raise RuntimeError(f"{name}: {value['error']}")
    return value


def instruction(raw: Path, name: str) -> dict:
    value = load(raw, name)
    case = CASES[name]
    normalized = value["normalized_result"]
    selected = [line for line in normalized["instructions"] if line.startswith(case["source"] + ":")]
    if len(selected) != 1:
        raise RuntimeError(f"{name}: expected one instruction at {case['source']}, got {selected}")
    procedure = normalized["procedure"]
    return {
        **case,
        "input_sha256": value["subject"]["identity"]["sha256"],
        "provider": value["provider"],
        "loader": value["analysis_profile"]["parameters"]["loader"],
        "language": value["analysis_profile"]["parameters"]["language_id"],
        "compiler_spec": value["analysis_profile"]["parameters"]["compiler_spec_id"],
        "address_coordinates": value["analysis_profile"]["parameters"]["address_coordinates"],
        "procedure": {"address": procedure["address"], "name": procedure["name"],
                      "body": procedure["body"]},
        "observed_instruction": selected[0],
        "raw_response_sha256": sha256(raw / f"{name}.json"),
    }


def load_image(raw: Path, name: str, original: bool) -> dict:
    value = load(raw, name)
    normalized = value["normalized_result"]
    observations = normalized["observations"]
    mappings = observations["mappings"]
    if original:
        mappings = [mapping for mapping in mappings if mapping["block"] in {"CODE_4", "CODE_5", "CODE_6"}]
    return {
        "input_sha256": value["subject"]["identity"]["sha256"],
        "status": normalized["status"],
        "header_bytes": normalized["header_bytes"],
        "module_bytes": normalized["module_bytes"],
        "overlay_bytes": normalized["overlay_bytes"],
        "entry": normalized["entry"],
        "mappings": mappings,
        "relocation_count": len(observations["relocations"]),
        "entry_points": observations["entry_points"],
        "failed_checks": [check["name"] for check in normalized["checks"] if not check["matched"]],
        "raw_response_sha256": sha256(raw / f"{name}.json"),
    }


def byte_read(raw: Path, name: str, original: bool) -> dict:
    value = load(raw, name)
    normalized = value["normalized_result"]
    result = {
        "input_sha256": value["subject"]["identity"]["sha256"],
        "address": normalized["address"],
        "requested_bytes": normalized["requested_bytes"],
        "returned_bytes": normalized["returned_bytes"],
        "complete": normalized["complete"],
        "bytes_sha256": hashlib.sha256(bytes.fromhex(normalized["bytes_hex"])).hexdigest(),
        "raw_response_sha256": sha256(raw / f"{name}.json"),
    }
    if not original:
        result["bytes_hex"] = normalized["bytes_hex"]
    return result


def segment_instructions(raw: Path, name: str, original: bool) -> dict:
    value = load(raw, name)
    normalized = value["normalized_result"]
    procedure = normalized["procedure"]
    result = {
        "input_sha256": value["subject"]["identity"]["sha256"],
        "procedure": {"address": procedure["address"], "name": procedure["name"],
                      "body": procedure["body"]},
        "instruction_count": len(normalized["instructions"]),
        "raw_response_sha256": sha256(raw / f"{name}.json"),
    }
    if not original:
        result["instructions"] = normalized["instructions"]
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"output exists: {args.output}")
    args.output.mkdir(parents=True)
    doctor = json.loads((args.raw / "rea-doctor.json").read_text())
    node = next(check for check in doctor["scope_checks"] if check["name"] == "node")
    java = next(check for check in doctor["scope_checks"] if check["name"] == "ghidra-java")
    result = {
        "tool": {"rea": "7.0.0", "node": node["detail"], "ghidra": "12.2",
                 "java": java["detail"],
                 "provider_scope_healthy": all(check["ok"] for check in doctor["scope_checks"]),
                 "environment_healthy": doctor["environment_healthy"],
                 "environment_note": "Unrelated optional clients/providers are not configured; no registration was changed."},
        "branch_cases": {name: instruction(args.raw, name) for name in PRIMARY_CASES},
        "synthetic_segment": {
            "load_image": load_image(args.raw, "synthetic-segment-load", False),
            "byte_read": byte_read(args.raw, "synthetic-segment-bytes", False),
            "function": segment_instructions(args.raw, "synthetic-segment-instructions", False),
        },
        "original_segment": {
            "load_image": load_image(args.raw, "original-segment-load", True),
            "byte_read": byte_read(args.raw, "original-segment-bytes", True),
            "function": segment_instructions(args.raw, "original-segment-instructions", True),
        },
    }
    for name, case in result["branch_cases"].items():
        expected = EXPECTED_INPUTS["original" if name.startswith("original") else "synthetic"]
        if case["input_sha256"] != expected:
            raise RuntimeError(f"{name}: unexpected input digest {case['input_sha256']}")
    for group, expected in (("synthetic_segment", EXPECTED_INPUTS["segment-synthetic"]),
                            ("original_segment", EXPECTED_INPUTS["original"])):
        for observation in result[group].values():
            if observation["input_sha256"] != expected:
                raise RuntimeError(f"{group}: unexpected input digest")
    (args.output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    if (args.raw / "synthetic-mz-crossing.json").is_file():
        extension = {
            "crossing": instruction(args.raw, "synthetic-mz-crossing"),
            "segment_load": load_image(args.raw, "synthetic-mz-segment-load", False),
        }
        if extension["crossing"]["input_sha256"] != EXPECTED_INPUTS["synthetic"]:
            raise RuntimeError("mz crossing: unexpected input digest")
        if extension["segment_load"]["input_sha256"] != EXPECTED_INPUTS["segment-synthetic"]:
            raise RuntimeError("mz segment: unexpected input digest")
        (args.output / "mz-extension-control.json").write_text(json.dumps(extension, indent=2) + "\n")
    print(json.dumps({"tool": result["tool"],
                      "instructions": {name: case["observed_instruction"]
                                       for name, case in result["branch_cases"].items()},
                      "original_segment": result["original_segment"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
