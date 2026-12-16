#!/usr/bin/env python3
"""Compare the installed Ghidra 12.1.4 and 12.2 decoder/loader source facts."""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
from pathlib import Path
import re
import zipfile


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def mz_source(home: Path) -> str:
    with zipfile.ZipFile(home / "Ghidra/Features/Base/lib/Base-src.zip") as archive:
        return archive.read("ghidra/app/util/opinion/MzLoader.java").decode()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tools", type=Path, default=Path.home() / "tools")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"output exists: {args.output}")
    args.output.mkdir(parents=True)
    sources = {}
    for version in ("12.1.4", "12.2"):
        home = args.tools / f"ghidra_{version}_PUBLIC"
        ia = (home / "Ghidra/Processors/x86/data/languages/ia.sinc").read_text()
        mz = mz_source(home)
        rel16 = next(line for line in ia.splitlines() if line.startswith("rel16: reloc"))
        adjust = re.search(r"\tprivate void adjustSegmentStarts.*?\n\t\}\n", mz, re.S)
        if not adjust:
            raise RuntimeError(f"adjustSegmentStarts not found in {version}")
        sources[version] = {
            "ia_sinc": ia,
            "mz": mz,
            "rel16": rel16,
            "adjust": adjust.group(0),
            "application": dict(
                line.split("=", 1) for line in
                (home / "Ghidra/application.properties").read_text().splitlines()
                if "=" in line and not line.startswith("#")),
        }
    changes = list(difflib.unified_diff(
        sources["12.1.4"]["mz"].splitlines(),
        sources["12.2"]["mz"].splitlines(),
        fromfile="MzLoader-12.1.4.java", tofile="MzLoader-12.2.java"))
    (args.output / "MzLoader-12.1.4-12.2-changes.json").write_text(
        json.dumps(changes, indent=2) + "\n")
    result = {}
    for version, source in sources.items():
        result[version] = {
            "application.version": source["application"]["application.version"],
            "application.revision.ghidra": source["application"]["application.revision.ghidra"],
            "ia.sinc_sha256": digest(source["ia_sinc"]),
            "MzLoader.java_sha256": digest(source["mz"]),
            "rel16": source["rel16"],
            "rel16_sha256": digest(source["rel16"]),
            "adjustSegmentStarts_sha256": digest(source["adjust"]),
        }
    result["comparison"] = {
        "rel16_identical": sources["12.1.4"]["rel16"] == sources["12.2"]["rel16"],
        "adjustSegmentStarts_identical": sources["12.1.4"]["adjust"] == sources["12.2"]["adjust"],
        "MzLoader_unified_diff_lines": "MzLoader-12.1.4-12.2-changes.json",
        "note": "The complete MZ loader diff changes PE/NE recognition, not adjustSegmentStarts.",
    }
    (args.output / "source-summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["comparison"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
