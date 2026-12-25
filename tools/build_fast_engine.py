#!/usr/bin/env python3
"""T151: build the plain engine's optional compiled part, port/_fast.pyx.

    python3 tools/build_fast_engine.py [--package DIR]                          for this Python, beside the source
    python3 tools/build_fast_engine.py --wasm --python-include DIR [--package DIR]   for Pyodide, with emcc on the PATH

DIR of --package is an `original_match` folder (default: runtime/original_match). The result is one file in its port/ folder, which
port/_compiled.py loads when it is there. Nothing of it is committed. The versions a build was proved with: Cython 3.3.2; for the
browser Pyodide 314.0.8 (Python 3.14.2) and its own Emscripten, 5.0.3, with the headers of its cross-build environment
(xbuildenv-314.0.8.tar.bz2 of the pyodide release: xbuildenv/pyodide-root/cpython/installs/python-3.14.2/include/python3.14)."""
import argparse
from pathlib import Path
import re
import shlex
import subprocess
import sys
import sysconfig
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CYTHON = "3.3.2"


def build(package, wasm=False, include=None):
    """Compile `package`/port/_fast.pyx; returns the path of the module made."""
    import Cython
    if Cython.__version__ != CYTHON:
        raise SystemExit(f"Cython {CYTHON} is needed; this is {Cython.__version__}")
    source = Path(package) / "port" / "_fast.pyx"
    with tempfile.TemporaryDirectory(prefix="fast-engine-") as folder:
        c, o = Path(folder) / "_fast.c", Path(folder) / "_fast.o"
        subprocess.run([sys.executable, "-m", "cython", "-3", "--module-name", f"{Path(package).name}.port._fast", str(source), "-o", str(c)],
                       check=True)
        if wasm:
            minor = re.search(r'#define PY_VERSION\s+"(\d+)\.(\d+)', (Path(include) / "patchlevel.h").read_text())
            suffix = f".cpython-{minor[1]}{minor[2]}-wasm32-emscripten.so"
            compiler, link = ["emcc"], ["emcc", "-O2", "-sSIDE_MODULE=1"]
        else:
            suffix, include = sysconfig.get_config_var("EXT_SUFFIX"), sysconfig.get_path("include")
            compiler = shlex.split(sysconfig.get_config_var("CC") or "cc")[:1]
            link = [*compiler, "-shared"]
        made = source.with_name("_fast" + suffix)
        subprocess.run([*compiler, "-O2", "-fPIC", "-DNDEBUG", f"-I{include}", "-c", str(c), "-o", str(o)], check=True)
        subprocess.run([*link, str(o), "-o", str(made)], check=True)
    return made


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--package", default=ROOT / "runtime" / "original_match")
    parser.add_argument("--wasm", action="store_true")
    parser.add_argument("--python-include")
    args = parser.parse_args()
    if args.wasm != bool(args.python_include):
        parser.error("--wasm and --python-include go together")
    print(build(args.package, args.wasm, args.python_include))


if __name__ == "__main__":
    main()
