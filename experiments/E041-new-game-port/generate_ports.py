"""T143c2: generate runtime/original_match/port/newgame_ui.py, listing-faithful Python basic blocks, from the listings.

Build time only (python3 experiments/E041-new-game-port/generate_ports.py). After E036's out/m4-419/generate_ports_2.py
(the generator of port/_display_finals.py), with the arithmetic flags of every instruction modelled (CF, ZF, SF, OF, as
the 8086 sets them; AF and PF are read by no jump here) instead of the last comparison's, and the opcodes these routines
add (adc, and, not, shr, idiv, the conditional jumps jge, jl, jg). The output imports no listing and holds no opcode
dispatcher; every block names its original PCs. A call keeps its target, its argument words, its return site and its
near/far form (T59's guest calls); a call of a routine that never returns (System's Halt) stays a guest call, which a
sealed machine refuses (PortError) as it refuses any routine it does not have.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runtime/original_match/port/newgame_ui.py"
MAP = ROOT / "experiments/E041-new-game-port/out/newgame-ui-source-map.json"

# [confirmed: static/goal-exe/calls.tsv, port registries; T143c1's call tree] the unported routines from the country
# selection 1771:2D15 and welcome_new_manager 000E:68A4 to the first manager menu, but for System's halt and print
# routines (23E4:00D8 and what it reaches), which only a refused case (no country, Esc) calls.
TARGETS = ("1771:2D15 1771:09A0 1771:26B9 1771:98C4 1771:101A 1771:1934 1771:1A7D 1771:1D5C 1771:25EA 1771:7BA2 "
           "1771:9873 214B:1086 000E:715E 000E:721E 000E:724A 1771:1C85 1771:7A9A 214B:0D90 214B:0E41 214B:0FB5 "
           "1771:78BA 1771:793F 000E:68A4").split()

# [confirmed: port/display.py's stubs] routines the match's display registry holds only as stubs (a round never reaches
# them, so the sealed route installs none), which the new game does reach: generated into STUBBED, a registry only the
# new-game driver installs, so that a machine loading 'all' never has two ports at one address.
STUBBED_TARGETS = "1771:1527 1771:0AF8".split()
# [confirmed: static/goal-exe/code/seg_000E_*.asm; port/preplay.py enters 7439 only mid-routine, at its Play branch
# 772A] main_menu_loop 000E:7439, generated as far as its listing chunk goes: a new game runs it from its entry to its
# first key read (75CC), where the first manager menu waits. A jump out of the chunk (the menu's actions) is refused.
PARTIAL_TARGETS = {"000E:7439": ("retf", "")}


def listings():
    routines, files = {}, {}
    for p in sorted((ROOT / "static/goal-exe/code").glob("*.asm")):
        text = p.read_text()
        files[p.name] = hashlib.sha256(text.encode()).hexdigest()
        for part in re.split(r"(?=; ---- routine )", text):
            m = re.match(r"; ---- routine ([0-9A-F]{4}:[0-9A-F]{4}) ", part)
            if not m:
                continue
            ins = []
            for line in part.splitlines():
                x = re.match(r"^([0-9A-F]{4})\s+(?:[0-9A-F]{2}\s+)+(\w+)(?: (.*))?$", line)
                if x and x[2] not in ("db", "pstr"):
                    ins.append((int(x[1], 16), x[2], x[3] or ""))
            routines[m[1]] = ins
    return routines, files


ROUTINES, FILES = listings()


def ret_of(target):
    found = {(op, arg) for _, op, arg in ROUTINES.get(target, ()) if op in ("ret", "retf")}
    if not found:
        return None
    assert len(found) == 1, (target, found)
    return found.pop()


REGS = {"ax", "bx", "cx", "dx", "si", "di", "bp", "sp", "es"}
HALVES = {"al": ("ax", 0), "ah": ("ax", 8), "bl": ("bx", 0), "bh": ("bx", 8), "cl": ("cx", 0), "ch": ("cx", 8),
          "dl": ("dx", 0), "dh": ("dx", 8)}


def width(x):
    return 8 if x in HALVES or x.startswith("byte ") else 16


def offset(x):
    x = x[x.index("[") + 1:x.index("]")]
    return re.sub(r"\b(ax|bx|cx|dx|si|di|bp|sp)\b", r"r.\1", x)


def address(x):
    off = offset(x)
    assert "cs:" not in x and "ds:" not in x, x
    seg = "r.es" if "es:" in x else "r.ss" if "ss:" in x or "bp" in off else "mem.DS"
    return seg, f"(({off}) & 65535)"


def read(x, seg_const):
    if "[" in x:
        seg, off = address(x)
        return f"_read(mem,r,{seg},{off},{width(x)})"
    if x in REGS:
        return "r." + x
    if x in HALVES:
        reg, shift = HALVES[x]
        return f"((r.{reg} >> {shift}) & 255)"
    if x == "ds":
        return "mem.DS"
    if x == "ss":
        return "r.ss"
    if x == "cs":
        return f"mem.seg({seg_const})"
    return str(int(x, 0) & 0xFFFF)


def write(x, v, at):
    if "[" in x:
        seg, off = address(x)
        return f"_write(mem,r,{seg},{off},{width(x)},{v},{at!r})"
    if x in REGS:
        return f"r.{x}={v}"
    reg, shift = HALVES[x]
    mask = 0xFFFF ^ (0xFF << shift)
    return f"r.{reg}=(r.{reg} & {mask}) | ((({v}) & 255) << {shift})"


HEADER = '''"""T143c2 (#743): the country selection, the manager's name and welcome_new_manager, as listing-faithful Python
basic blocks.

Generated by experiments/E041-new-game-port/generate_ports.py from static/goal-exe/code/*.asm (their sha256 in
out/newgame-ui-source-map.json); every comment is an original PC and every write names its instruction. No listing or
instruction byte is loaded at runtime. The flags are the 8086's CF, ZF, SF and OF after each instruction that sets them
(f), read by the conditional jumps as the listing's; after a call they are the callee's (EFLAGS). Guest calls keep their
target, argument words, return site and near/far form (T59).
"""
from . import Registry
from .mem import PortError, s16
from .quick import _read, _write, _pop, _call
from .runtime import Regs

PORTS = Registry("newgame_ui", "the country selection 1771:2D15 and its screens, the manager's name, make_managed_pool, "
                              "the friendlies, and welcome_new_manager 000E:68A4: T143c2's {n} routines, generated")
STUBBED = Registry("newgame_ui-stubbed", "the routines port/display.py holds as stubs that the new game reaches, "
                                         "generated; installed only by the new-game driver (port/newgame.py)")

M = {8: 255, 16: 65535}
TOP = {8: 128, 16: 32768}


def _sub(a, b, w, c=0):
    """a - b - c: (result, CF, ZF, SF, OF)."""
    v = (a - b - c) & M[w]
    return v, int(a < b + c), int(v == 0), int(bool(v & TOP[w])), int(bool((a ^ b) & (a ^ v) & TOP[w]))


def _add(a, b, w, c=0):
    s = a + b + c
    v = s & M[w]
    return v, int(s > M[w]), int(v == 0), int(bool(v & TOP[w])), int(bool(~(a ^ b) & (a ^ v) & TOP[w]))


def _logic(v, w):
    return v, 0, int(v == 0), int(bool(v & TOP[w])), 0


def _eflags(mem):
    e = mem.reg("eflags")
    return [e & 1, int(bool(e & 0x40)), int(bool(e & 0x80)), int(bool(e & 0x800))]
'''

COND = {"je": "f[1]", "jne": "not f[1]", "ja": "not f[0] and not f[1]", "jae": "not f[0]", "jb": "f[0]",
        "jbe": "f[0] or f[1]", "jl": "f[2] != f[3]", "jge": "f[2] == f[3]", "jle": "f[1] or f[2] != f[3]",
        "jg": "not f[1] and f[2] == f[3]"}


def generate():
    source = HEADER.replace("{n}", str(len(TARGETS)))
    mapping = []
    for target in TARGETS + STUBBED_TARGETS + list(PARTIAL_TARGETS):
        registry = "PORTS" if target in TARGETS else "STUBBED"
        partial = target in PARTIAL_TARGETS
        seg, entry = target.split(":")
        ins = ROUTINES[target]
        seg_const = int(seg, 16)
        pcs = {pc for pc, _, _ in ins}
        skip, calls = set(), {}
        for i, (pc, op, arg) in enumerate(ins):
            if op != "call":
                continue
            far = arg.startswith("far ")
            dst = arg[4:] if far else f"{seg}:{int(arg, 0) & 0xFFFF:04X}"
            r = ret_of(dst)
            n = int(r[1], 0) // 2 if r and r[1] else 0
            if not far and i and ins[i - 1][1:] == ("push", "cs"):
                skip.add(ins[i - 1][0])
                far = True
            if r is not None:
                assert far == (r[0] == "retf"), (target, hex(pc), dst, far, r)
            calls[pc] = (dst, n, ins[i + 1][0], far)
        leaders = {ins[0][0]}
        for i, (pc, op, arg) in enumerate(ins):
            if op.startswith("j"):
                dest = int(arg, 0) & 0xFFFF
                assert dest in pcs or partial, (target, hex(pc), hex(dest))
                leaders.add(dest)
                if i + 1 < len(ins):
                    leaders.add(ins[i + 1][0])
            if op in ("ret", "retf") and i + 1 < len(ins):
                leaders.add(ins[i + 1][0])
        blocks = []
        for inst in ins:
            if inst[0] in leaders:
                blocks.append([])
            blocks[-1].append(inst)
        rop, rarg = PARTIAL_TARGETS[target] if partial else ret_of(target)
        rtext = rop + (" " + str(int(rarg, 0)) if rarg else "")
        source += (f"\n\n@{registry}.port({target!r}, ret={rtext!r})\ndef listing_{seg}_{entry}(mem, variant):\n"
                   f"    r = Regs(mem)\n    pc = 0x{entry}\n    f = [0, 0, 0, 0]\n    while True:\n")
        for bi, block in enumerate(blocks):
            source += f'        {"if" if bi == 0 else "elif"} pc == 0x{block[0][0]:04X}:\n'
            terminal = False
            for idx, (pc, op, arg) in enumerate(block):
                if pc in skip:
                    continue
                at = f"{seg}:{pc:04X}"
                parts = arg.split(", ")
                rd = lambda x: read(x, seg_const)
                if op in ("ret", "retf"):
                    out = ["r.store(stack=True)", "return None"]
                    terminal = True
                elif op == "mov":
                    out = [write(parts[0], rd(parts[1]), at)]
                elif op == "lea":
                    out = [write(parts[0], f"(({offset(parts[1])}) & 65535)", at)]
                elif op == "les":
                    a, b = address(parts[1])
                    out = [f"_off={b}", f"_seg={a}", f"r.{parts[0]}=_read(mem,r,_seg,_off,16)",
                           "r.es=_read(mem,r,_seg,(_off+2) & 65535,16)"]
                elif op == "push":
                    out = [f"r.push({rd(arg)})"]
                elif op == "pop":
                    out = [write(arg, "_pop(mem,r)", at)]
                elif op == "cmp":
                    w = width(parts[0])
                    out = [f"f = list(_sub({rd(parts[0])}, {rd(parts[1])}, {w})[1:])"]
                elif op in ("add", "sub", "adc"):
                    w = width(parts[0])
                    fn = "_add" if op in ("add", "adc") else "_sub"
                    carry = ", f[0]" if op == "adc" else ""
                    out = [f"_v, *f = {fn}({rd(parts[0])}, {rd(parts[1])}, {w}{carry})", write(parts[0], "_v", at)]
                elif op in ("xor", "or", "and"):
                    w = width(parts[0])
                    sym = {"xor": "^", "or": "|", "and": "&"}[op]
                    out = [f"_v, *f = _logic(({rd(parts[0])} {sym} {rd(parts[1])}) & {(1 << w) - 1}, {w})",
                           write(parts[0], "_v", at)]
                elif op in ("inc", "dec"):
                    w = width(arg)
                    fn = "_add" if op == "inc" else "_sub"
                    out = [f"_v, _cf, *_rest = {fn}({rd(arg)}, 1, {w})", "f = [f[0]] + _rest", write(arg, "_v", at)]
                elif op == "not":
                    w = width(arg)
                    out = [write(arg, f"{rd(arg)} ^ {(1 << w) - 1}", at)]
                elif op == "shl" and parts[1] == "1":
                    w = width(parts[0])
                    out = [f"_a = {rd(parts[0])}", f"_v = (_a << 1) & {(1 << w) - 1}",
                           f"f = [int(bool(_a & {1 << (w - 1)})), int(_v == 0), int(bool(_v & {1 << (w - 1)})), "
                           f"int(bool(_v & {1 << (w - 1)})) ^ int(bool(_a & {1 << (w - 1)}))]", write(parts[0], "_v", at)]
                elif op == "shl" and parts[1] == "cl":
                    # the count is CL & 31 (the 80286 and later, and the oracle's CPU); a count of 0 changes no flag
                    w = width(parts[0])
                    out = [f"_a = {rd(parts[0])}", "_n = (r.cx & 255) & 31", f"_v = (_a << _n) & {(1 << w) - 1}",
                           f"f = [((_a << _n) >> {w}) & 1, int(_v == 0), int(bool(_v & {1 << (w - 1)})), "
                           f"int(bool(_v & {1 << (w - 1)})) ^ (((_a << _n) >> {w}) & 1)] if _n else f",
                           write(parts[0], "_v", at)]
                elif op == "shr":
                    w = width(parts[0])
                    assert parts[1] == "1", (target, hex(pc))
                    out = [f"_a = {rd(parts[0])}", "_v = _a >> 1",
                           f"f = [_a & 1, int(_v == 0), 0, int(bool(_a & {1 << (w - 1)}))]", write(parts[0], "_v", at)]
                elif op == "cwde":          # 16-bit: cbw
                    out = ["r.ax = (((r.ax & 255) ^ 128) - 128) & 65535"]
                elif op == "cdq":           # 16-bit: cwd
                    out = ["r.dx = 65535 if r.ax & 32768 else 0"]
                elif op in ("mul", "imul"):
                    a = "r.ax" if op == "mul" else "s16(r.ax)"
                    b = rd(arg) if op == "mul" else f"s16({rd(arg)})"
                    out = [f"_v = ({a} * {b}) & 0xFFFFFFFF", "r.ax = _v & 65535", "r.dx = _v >> 16",
                           "f[0] = f[3] = int(r.dx != 0)" if op == "mul" else "pass"]
                elif op in ("div", "idiv"):
                    assert width(arg) == 16, (target, hex(pc))
                    out = ["_v = (r.dx << 16) | r.ax", f"_d = {rd(arg)}"]
                    if op == "idiv":
                        out += ["_v = (_v ^ 2147483648) - 2147483648", "_d = s16(_d)",
                                "_q = abs(_v) // abs(_d)", "_q = -_q if (_v < 0) != (_d < 0) else _q",
                                "r.ax = _q & 65535", "r.dx = (_v - _q * _d) & 65535"]
                    else:
                        out += ["r.ax, r.dx = divmod(_v, _d)"]
                elif op == "xchg":
                    out = [f"_v = {rd(parts[0])}", write(parts[0], rd(parts[1]), at), write(parts[1], "_v", at)]
                elif op == "call":
                    dst, n, after, far = calls[pc]
                    out = [f"r = yield from _call(mem, r, {dst!r}, {n}, {seg + ':' + format(after, '04X')!r}, {far!r})",
                           "f = _eflags(mem)"]
                elif op.startswith("j"):
                    dest = int(arg, 0) & 0xFFFF
                    if op == "jmp":
                        out = [f"pc = 0x{dest:04X}", "continue"]
                    else:
                        nxt = ins[ins.index((pc, op, arg)) + 1][0]
                        out = [f"pc = 0x{dest:04X} if {COND[op]} else 0x{nxt:04X}", "continue"]
                    terminal = True
                else:
                    raise ValueError((target, hex(pc), op, arg))
                source += f"            # {pc:04X} {op} {arg}\n" + "".join("            " + x + "\n" for x in out)
                mapping.append({"entry": target, "pc": at, "operation": (op + " " + arg).strip()})
            if not terminal:
                source += (f"            pc = 0x{blocks[bi + 1][0][0]:04X}\n            continue\n" if bi + 1 < len(blocks)
                           else '            raise AssertionError("fell past the listing")\n')
        source += ("        else:\n            raise PortError(f'%s: {pc:#06x} is outside the generated chunk')\n" % target
                   if partial else "        else:\n            raise AssertionError(hex(pc))\n")
    return source, mapping


def main():
    source, mapping = generate()
    if "--check" in sys.argv:
        if OUT.read_text() != source:
            print(f"{OUT} differs from the generator's output")
            return 1
        print("ok: generated module is current")
        return 0
    OUT.write_text(source)
    MAP.parent.mkdir(parents=True, exist_ok=True)
    MAP.write_text(json.dumps({"listings_sha256": FILES, "targets": TARGETS, "stubbed": STUBBED_TARGETS, "instructions": mapping}, indent=1) + "\n")
    print(f"wrote {OUT} ({len(mapping)} instructions in {len(TARGETS)} routines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
