"""E044 (T146): the fixture list's edits, the sealed port against the original under Unicorn.

The player's edits of the original's fixture list `1771:7BA2` country_fixture_list (the list of one country's fixtures, S11):

  * Enter on a pending fixture with no managed side: the first byte 0xFF (auto result) <-> 0xFE (to be watched);
  * Enter on a pending friendly (kind 1) with a managed side, in the managed country's own list: kind := 0 (cancelled);
  * Enter on a cancelled one (kind 0): `1771:7A9A` rearrange_friendly, whose picker is `1771:26B9` country_list_screen(4).

One run of either backend is one far call of `1771:7BA2(country)` from a private frame (goal2's `far_menu_call`), with a
key script served at the two key sites 214B:08DD (a read) and 214B:0723 (a poll): on the original under Unicorn
(`machine.Machine`, no port installed) and on the sealed port (`PortMachine`, every port of the engine, no stub: goal2's
`install_menu_ports`). The two backends then hold the same memory outside the code the port replaces; `compare` says
which bytes differ and classifies them. The functions are used by tests/test_friendly_edit_t146.py and run.py.

[confirmed: static/goal-exe/named/seg_1771_06.c 1771:7BA2, 7A9A, 78BA, 793F; seg_1771_02.c 1771:26B9; seg_214B_02.c 15B1;
seg_1771_11.asm 7DDD-7E3B; F030, F031] The key model below is read from those listings and then checked by the runs.
"""
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "runtime"), str(ROOT / "tools")]
from original_match.image import Image, FIXTURES_PTR, GAME_PTR       # noqa: E402
from original_match.machine import MEM_SIZE, REGS                    # noqa: E402
from original_match.port.tables import DS_PARAGRAPH, MODULE_SIZE     # noqa: E402

LISTS_PTR = 0xA92F                  # [confirmed: globals.tsv, F023] far pointer to 128 lists of 36 words (0x48 bytes each)
LIST_WORDS = 36
KEY_ADDRESS = 0xA976                # DS:A976 the key, DS:A977 the last key (08DD)
OPPONENT = 0x9B66                   # [confirmed: 7A9A] the picker's answer
CURSOR_PAGE, CURSOR_ROW = 0x0DB4, 0x0DB6        # [confirmed: 26B9] the picker's page start (1, 17, ..) and row (1..16)
ORDER_BY_CONTINENT, ORDER_BY_WORLD = 0x9C7E, 0x9BFD   # [confirmed: 26B9] the picker's country order, 1-based
UP, DOWN, HOME, END = 0xAC, 0xB1, 0xAB, 0xB0    # [confirmed: 214B:08DD's key map; 26B9 and 15B1 compare them as signed bytes]
ENTER, ESC = 0x0D, 0x1B
STACK_SEGMENT, STACK_POINTER = 0x3052, 0x3000   # goal2 native_squad_menu.far_menu_call's private frame
LIST_CALL = "1771:7BA2"
RETURN_TO = "1771:2CE5"             # [confirmed: 26B9 mode 1 calls 7BA2 here] a return address the call never executes


# -- the state's view ---------------------------------------------------------------------------------------------------
class View:
    """Reads of a memory (bytes-like) of a state, by the DS far pointers."""

    def __init__(self, memory, ds):
        self.memory, self.ds = memory, ds * 16

    def u8(self, linear):
        return self.memory[linear]

    def u16(self, linear):
        return int.from_bytes(self.memory[linear:linear + 2], "little")

    def ds8(self, off):
        return self.memory[self.ds + off]

    def ds16(self, off):
        return self.u16(self.ds + off)

    def far(self, off):
        return self.ds16(off + 2) * 16 + self.ds16(off)

    def fixture_at(self, n):
        return self.far(FIXTURES_PTR) + 8 * n - 8

    def refusal_byte_at(self, word0):
        """[confirmed: 1771:7ADC `cmp byte ptr es:[di - 8], 0xfe` with di = [A92B] + 8 * word0, a 16-bit offset] where the
        refusal test of 7A9A reads, for an opponent list whose first word is `word0`: the offset wraps inside the
        fixtures' segment, so word0 = 0 reads ES:[off - 8 mod 64K], not the heap bytes before fixture 1."""
        seg, off = self.ds16(FIXTURES_PTR + 2), self.ds16(FIXTURES_PTR)
        return seg * 16 + ((off + 8 * word0 - 8) & 0xFFFF)

    def fixture(self, n):
        at = self.fixture_at(n)
        return bytes(self.memory[at:at + 8])

    def list_of(self, country):
        at = self.far(LISTS_PTR) + 2 * LIST_WORDS * country
        return [self.u16(at + 2 * i) for i in range(LIST_WORDS)]

    def list_at(self, country):
        return self.far(LISTS_PTR) + 2 * LIST_WORDS * country

    def order(self):
        """The picker's country order (1-based: index 0 is unused), the one `[game + 0x40]` selects."""
        by_world = self.memory[self.far(GAME_PTR) + 0x40]
        base = self.ds + (ORDER_BY_WORLD if by_world else ORDER_BY_CONTINENT)
        return bytes(self.memory[base:base + 129])


# -- the key scripts ------------------------------------------------------------------------------------------------------
def window_top(view, country):
    """[confirmed: 7BA2] The list screen starts at position 21 (1-based) and moves on to the first non-empty entry."""
    entries = view.list_of(country)
    top = 21
    while top <= LIST_WORDS and entries[top - 1] == 0:
        top += 1
    if top > LIST_WORDS:
        raise ValueError(f"country {country}'s list has no entry from position 21 on")
    return top


def cursor_to(view, country, fixture):
    """The keys that move the fixture list's cursor from its first row (position `top`) to `fixture`'s position."""
    entries = view.list_of(country)
    if fixture not in entries:
        raise ValueError(f"fixture {fixture} is not in country {country}'s list")
    position = entries.index(fixture) + 1
    top = window_top(view, country)
    return [DOWN] * (position - top) if position >= top else [UP] * (top - position)


def picker_to(view, opponent):
    """[confirmed: 26B9] Home puts the picker on position 1; each Down moves one position on (the next page at row 16)."""
    order = view.order()
    if opponent not in order[1:]:
        raise ValueError(f"country {opponent} is not in the picker's order")
    return [HOME] + [DOWN] * (order.index(opponent, 1) - 1) + [ENTER]


def tick_keys(view, country, fixture):
    """One Enter on the fixture, then Esc: 0xFF <-> 0xFE for a fixture with no managed side."""
    return cursor_to(view, country, fixture) + [ENTER, ESC]


def cancel_keys(view, country, fixture):
    return tick_keys(view, country, fixture)


def rearrange_keys(view, country, fixture, opponent, refused=False, escape=False):
    """Enter (cancel), Enter (rearrange), the picker (`opponent`, or Esc), a key for the refusal's message when it is
    refused, then Esc out of the list."""
    keys = cursor_to(view, country, fixture) + [ENTER, ENTER]
    keys += [ESC] if escape else picker_to(view, opponent)
    if refused:
        keys.append(ENTER)
    return keys + [ESC]


class Script:
    """The key service of both backends: the queue, and every site that asked."""

    def __init__(self, keys):
        self.queue = list(keys)
        self.sites = []             # (kind, site, key or None)
        self.machine = None

    def keypressed(self, site):
        self.sites.append(("poll", site, None))
        return bool(self.queue)

    def key(self, site):
        if not self.queue:
            raise RuntimeError(f"the key script is exhausted at the read from {site}")
        key = self.queue.pop(0)
        self.sites.append(("read", site, key))
        self.machine.wr(KEY_ADDRESS, key | (key << 8))
        self.machine.set_reg("ax", (self.machine.reg("ax") & 0xFF00) | key)
        return key


# -- the two backends -----------------------------------------------------------------------------------------------------
def far_menu_call(machine, target, args, return_to):
    """[derived: T183a, goal2 native_squad_menu.far_menu_call] A private far-call frame, run to its return."""
    ss, sp = machine.seg(STACK_SEGMENT), STACK_POINTER
    stop = machine.far_call(target, args, return_to, ss, sp)
    machine.set_reg("bp", 0x3456)
    machine.run(stop, fresh=True)
    if machine.frames or machine.pc() != stop or machine.reg("sp") != sp + 4 + 2 * len(args):
        raise RuntimeError(f"{target} did not return with its original ABI")


def install_menu_ports(machine, keys, stubs=True, reached=None, omit=()):
    """[goal2 native_squad_menu.install_menu_ports] Every real port of the engine. `stubs`: the declared display stubs
    (their body omitted: screen text and cards) are installed too, True for all, or a set of addresses as goal2's
    `display_stubs`; a stub not installed and reached is a PortError. `reached`: a list that gets the address of every
    stub that ran, so that a record says which display bodies the call went without."""
    from original_match import port
    from original_match.port import Entry
    specs = []
    for registry, variant in port.load(["all"]):
        real = port.Registry(registry.name, registry.doc)
        for entry in registry.entries.values():
            if entry.address in omit:       # a control: the routine's body left out, its return kept (as T123's falsifiers)
                real._add(Entry(entry.address, entry.ret, lambda mem, variant: None, "omitted-body"))
            elif entry.stub is None:
                real._add(entry)
            elif stubs is True or entry.address in stubs:
                def body(mem, variant, fn=entry.fn, address=entry.address):
                    if reached is not None:
                        reached.append(address)
                    return fn(mem, variant)
                real._add(Entry(entry.address, entry.ret, body, entry.name, entry.long, entry.stub, entry.return_stack_delta))
        specs.append((real, variant))
    return port.install(machine, specs, keys=keys)


def run_port(image, country, keys, call=LIST_CALL, stubs=True, omit=()):
    """The sealed port on a copy of `image` (an Image from a state, no original code): memory, registers, key sites, the
    display stubs it ran."""
    from original_match.port.engine import PortMachine
    machine = PortMachine(bytearray(image.memory), image.load)
    script = Script(keys)
    script.machine = machine
    reached = []
    install_menu_ports(machine, script, stubs, reached, omit)
    far_menu_call(machine, call, (country,), RETURN_TO)
    out = finish(machine, script)
    out["stubs"] = sorted(set(reached))
    return out


def run_original(image, country, keys, call=LIST_CALL):
    """The original's own code under Unicorn on a copy of `image` (an Image with the original's code in it)."""
    from original_match.machine import Machine
    machine = Machine(bytes(image.memory), image.load)
    script = Script(keys)
    script.machine = machine

    def poll(replay):
        site = machine.where(machine.stack_word(2), machine.stack_word(0))
        has = script.keypressed(site)
        machine.set_reg("ax", (machine.reg("ax") & 0xFF00) | int(has))
        machine.return_from(True, 0)

    def read(replay):
        site = machine.where(machine.stack_word(2), machine.stack_word(0))
        script.key(site)
        machine.return_from(True, 0)
    machine.at("214B:0723", poll)
    machine.at("214B:08DD", read)
    far_menu_call(machine, call, (country,), RETURN_TO)
    return finish(machine, script)


def finish(machine, script):
    if script.queue:
        raise RuntimeError(f"the call returned with keys left: {script.queue}")
    return dict(memory=machine.read(0, MEM_SIZE), regs={r: machine.reg(r) for r in REGS}, sites=script.sites,
                keys=[k for kind, site, k in script.sites if kind == "read"])


# -- the images -----------------------------------------------------------------------------------------------------------
def original_image(data, edits=()):
    """The published savestate as an Image holding the original's code, with the declared edits applied."""
    image = Image.from_savestate(data)
    for edit in edits:
        edit(image)
    return image


def sealed_image(original, tables):
    """The same memory as the sealed engine has it: through goal2's state, the code replaced by the tables."""
    return Image.from_state(original.state(tables), tables)


def code_range(image):
    """The load module's code, which the sealed engine's memory holds as the tables and the original's as code."""
    module = image.load * 16
    return module, module + DS_PARAGRAPH * 16


def compare(original_memory, port_memory, image, tables):
    """The differing byte ranges of the two final memories, outside the code, as (start, end) spans, and the count of
    differing bytes inside the code range (zero when the original did not change its code and the port did not
    write there)."""
    lo, hi = code_range(image)
    spans, inside = [], 0
    areas = sorted((lo + off, lo + off + len(raw)) for off, raw in tables.code_data)
    data = set()
    for a, b in areas:
        data.update(range(a, b))
    limit = len(original_memory)
    a = bytes(original_memory)
    b = bytes(port_memory)
    if a == b:
        return [], 0
    start = None
    for i in range(limit):
        differs = a[i] != b[i]
        if differs and lo <= i < hi and i not in data:
            inside += 1
            differs = False
        if differs and start is None:
            start = i
        elif not differs and start is not None:
            spans.append((start, i))
            start = None
    if start is not None:
        spans.append((start, limit))
    return spans, inside


def classify(spans, image):
    """The differing spans of two final memories by what they are: the dead stack of the call (its frame and below the entry SP; the frames
    the two backends leave under it differ by their residue: T80, no raw cross-backend identity is claimed there) and
    everything else, which must be empty."""
    ss = (image.load + STACK_SEGMENT) * 16
    # the private frame's three words (the return address and the country) at the entry SP, and the frames below it
    dead_lo, dead_hi = ss + STACK_POINTER - 0x1000, ss + STACK_POINTER + 6
    dead, other = 0, []
    for a, b in spans:
        if dead_lo <= a and b <= dead_hi:
            dead += b - a
        else:
            other.append((a, b))
    return dict(dead_stack_bytes=dead, unclassified=[(hex(a), b - a) for a, b in other],
                unclassified_count=sum(b - a for a, b in other))


def original_from_state(state, tables, data):
    """A state's memory with the original's code in it, for the original to run on: the state's bytes everywhere but the
    load module's code, which is the savestate `data`'s (the code outside the tables' code-data areas)."""
    image = Image.from_state(state, tables)
    original = Image.from_savestate(data)
    if original.load != image.load:
        raise ValueError("the savestate and the state have different load segments")
    lo, hi = code_range(image)
    at = lo
    for a, b in sorted((lo + off, lo + off + len(raw)) for off, raw in tables.code_data) + [(hi, hi)]:
        if at < a:
            image.memory[at:a] = original.memory[at:a]
        at = max(at, b)
    return image


# -- the declared edits (a case's input changes, applied to the original's image before its state is made) ---------------
def set_bytes(linear_of):
    """An edit of the bytes at `linear_of(view)`: the callable returns (linear, bytes)."""
    def edit(image):
        view = View(image.memory, image.DS)
        for linear, data in linear_of(view):
            image.memory[linear:linear + len(data)] = data
    return edit


def fixture_edit(n, **fields):
    """The fixture record's fields: first byte `mark`, `score_a`, `kind`, `result`, `first`, `second` (words)."""
    offsets = dict(mark=(0, 1), score_a=(1, 1), kind=(2, 1), result=(3, 1), first=(4, 2), second=(6, 2))

    def edits(view):
        base = view.fixture_at(n)
        return [(base + offsets[k][0], v.to_bytes(offsets[k][1], "little")) for k, v in fields.items()]
    return set_bytes(edits)


def list_edit(country, words):
    """The list's words from the end: `words` replaces the last len(words) entries (zeros before are kept), or a dict
    {position (0-based): word}."""
    def edits(view):
        base = view.list_at(country)
        if isinstance(words, dict):
            return [(base + 2 * i, w.to_bytes(2, "little")) for i, w in words.items()]
        start = LIST_WORDS - len(words)
        return [(base + 2 * start, b"".join(w.to_bytes(2, "little") for w in words))]
    return set_bytes(edits)


def memory_edit(off, data):
    """DS:off := data."""
    return set_bytes(lambda view: [(view.ds + off, bytes(data))])


def record_zero_edit(value):
    """The byte the refusal test reads for a list whose first word is zero (View.refusal_byte_at(0))."""
    return set_bytes(lambda view: [(view.refusal_byte_at(0), bytes([value]))])


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


# -- the cases ------------------------------------------------------------------------------------------------------------
class Case:
    """One visit of the fixture list: the country whose list is opened, the declared edits of the input (applied to the
    original's image before its state is made), the key script as a function of the edited memory's view, and what the
    visit must leave (checked by the tests against both backends)."""

    def __init__(self, name, country, keys, edits=(), why="", base="entry"):
        self.name, self.country, self.keys, self.edits, self.why, self.base = name, country, keys, tuple(edits), why, base


def _pending_numbers(count, skip=()):
    return [n for n in range(2, 80) if n not in skip][:count]


def cases():
    """[designed: T146] The matrix of E044: the managed country is 7 (Denmark); fixture 1 is its friendly with 27 (kind 1, the
    first row of its list), 104 (with 20), 193 (with 2), 306, 385 and 500 its other friendlies, fixture 5 its kind-2 match,
    fixture 2 the first computer match (6 against 32) of the round."""
    R = rearrange_keys
    return [
        # ticks: the watch mark of a fixture with no managed side
        Case("tick-f2-list-of-6", 6, lambda v: tick_keys(v, 6, 2), why="0xFF -> 0xFE"),
        Case("tick-f2-twice", 6, lambda v: cursor_to(v, 6, 2) + [ENTER, ENTER, ESC], why="0xFF -> 0xFE -> 0xFF"),
        Case("tick-f2-list-of-32", 32, lambda v: tick_keys(v, 32, 2), why="the same fixture from the other side's list"),
        Case("tick-f100-later-round", 6, lambda v: tick_keys(v, 6, 100), why="a fixture three rounds on"),
        Case("tick-played-f2", 6, lambda v: tick_keys(v, 6, 2), [fixture_edit(2, mark=1)], "a played fixture: no change"),
        Case("tick-cancelled-f2", 6, lambda v: tick_keys(v, 6, 2), [fixture_edit(2, kind=0)], "a cancelled one: ticked all the same"),
        Case("enter-managed-kind2-f5-own-list", 7, lambda v: tick_keys(v, 7, 5), why="a managed fixture, not a friendly: no change"),
        Case("enter-managed-kind2-f5-other-list", 5, lambda v: tick_keys(v, 5, 5), why="from the opponent's list: no change"),
        Case("enter-managed-friendly-f1-other-list", 27, lambda v: tick_keys(v, 27, 1), why="cancel needs the managed list: no change"),
        # cancel
        Case("cancel-f1", 7, lambda v: cancel_keys(v, 7, 1), why="kind 1 -> 0, nothing else"),
        Case("cancel-f104", 7, lambda v: cancel_keys(v, 7, 104), why="a friendly four rows down"),
        Case("cancel-f1-and-f104", 7, lambda v: cursor_to(v, 7, 1) + [ENTER] + [DOWN] * 2 + [ENTER, ESC], why="two cancels in one visit"),
        Case("cancel-played-friendly", 7, lambda v: cancel_keys(v, 7, 1), [fixture_edit(1, mark=1, score_a=2, result=1)], "a played friendly: no change"),
        # rearrange
        Case("rearrange-f1-to-3", 7, lambda v: R(v, 7, 1, 3), why="kind 0 -> 1, the opponent 27 -> 3, mark 0xFE; lists 27 and 3"),
        Case("rearrange-f1-to-old-opponent-27", 7, lambda v: R(v, 7, 1, 27), why="back to the same opponent"),
        Case("rearrange-f1-to-own-country-7", 7, lambda v: cursor_to(v, 7, 1) + [ENTER, ENTER] + picker_to(v, 7) + [ESC],
             why="the list's own country is not an opponent: stays cancelled"),
        Case("rearrange-f1-escape-in-picker", 7, lambda v: R(v, 7, 1, 3, escape=True), why="Esc: stays cancelled"),
        Case("rearrange-f104-to-3", 7, lambda v: R(v, 7, 104, 3), why="the managed side first: the second side is replaced"),
        Case("rearrange-f193-to-3", 7, lambda v: R(v, 7, 193, 3), why="the managed side second: the first side is replaced"),
        Case("rearrange-f1-to-last-in-picker", 7, lambda v: R(v, 7, 1, v.order()[128]), why="the picker's last position, eight pages down"),
        Case("rearrange-f1-to-first-in-picker", 7, lambda v: R(v, 7, 1, v.order()[1]), why="the picker's first position"),
        Case("rearrange-f1-to-6-the-other-matchs-country", 7, lambda v: R(v, 7, 1, 6), why="a country that plays fixture 2 this round"),
        Case("rearrange-f1-world-order-picker", 7, lambda v: R(v, 7, 1, 3),
             [memory_edit_game(0x40, 1)], "[game + 0x40] = 1: the picker's world order"),
        Case("rearrange-f1-then-cancel-and-rearrange-again", 7,
             lambda v: cursor_to(v, 7, 1) + [ENTER, ENTER] + picker_to(v, 3) + [ENTER, ENTER] + picker_to(v, 4) + [ESC],
             why="cancel, rearrange to 3, cancel the rearranged one, rearrange to 4"),
        Case("rearrange-refused-opponent-list-full-of-pending", 7, lambda v: R(v, 7, 1, 3, refused=True),
             [list_edit(3, _pending_numbers(36, (5,)))], "word 0 of country 3's list is pending: the refusal; stays cancelled"),
        Case("rearrange-refused-oldest-entry-pending", 7, lambda v: R(v, 7, 1, 3, refused=True),
             [list_edit(3, {0: 2})], "only word 0 pending"),
        Case("rearrange-not-refused-oldest-entry-played", 7, lambda v: R(v, 7, 1, 3),
             [fixture_edit(2, mark=1), list_edit(3, {0: 2})], "word 0 played: no refusal"),
        Case("rearrange-full-list-oldest-played-drops-it", 7, lambda v: R(v, 7, 1, 3),
             [fixture_edit(100, mark=1), list_edit(3, list(range(100, 136)))], "a list of 36: the appended number pushes the oldest out"),
        Case("rearrange-c29-record0-byte-0xFE-refuses", 7, lambda v: R(v, 7, 1, 3, refused=True),
             [record_zero_edit(0xFE)], "list word 0 zero: the test reads ES:[FFFE]; 0xFE refuses"),
        Case("rearrange-c29-record0-byte-0xFD-passes", 7, lambda v: R(v, 7, 1, 3),
             [record_zero_edit(0xFD)], "0xFD does not"),
    ]


def memory_edit_game(off, value):
    """[game block + off] := value (a byte)."""
    return set_bytes(lambda view: [(view.far(GAME_PTR) + off, bytes([value]))])


def cases_after_press1():
    """The same visits on the state after press 1 (the managed match of fixture 1 played: its record is a result)."""
    R = rearrange_keys
    return [
        Case("p1-cancel-played-f1", 7, lambda v: cancel_keys(v, 7, 1), why="the friendly just played: no change", base="press1"),
        Case("p1-cancel-f104", 7, lambda v: cancel_keys(v, 7, 104), why="the next friendly", base="press1"),
        Case("p1-rearrange-f104-to-3", 7, lambda v: R(v, 7, 104, 3), why="the next friendly, a new opponent", base="press1"),
        Case("p1-tick-f2-list-of-6", 6, lambda v: tick_keys(v, 6, 2), why="the first computer match of the second press", base="press1"),
    ]


def toggle_watch(state, tables, fixture):
    """[designed: T146] Tick (0xFF -> 0xFE) or untick (0xFE -> 0xFF) the watch mark of `fixture` by the original's own list code
    on the sealed port, from the list of its first side's country: the new state. A fixture the original's list does not take
    (played, with a managed side, not in the list) is a ValueError, and nothing is written. Proved equal to the original under
    Unicorn by tests/test_friendly_edit_t146.py (the tick cases)."""
    if type(fixture) is not int or not 1 <= fixture <= 2400:       # [confirmed: globals.tsv DS:A92B] 1..2400 are fixtures
        raise ValueError(f"{fixture!r} is not a fixture number (1..2400)")
    image = Image.from_state(state, tables)
    view = View(image.memory, image.DS)
    at = view.fixture_at(fixture)
    record = bytes(image.memory[at:at + 8])
    country = int.from_bytes(record[4:6], "little")
    if record[0] < 0xFE:
        raise ValueError(f"fixture {fixture} is played: its mark cannot be ticked")
    try:
        keys = tick_keys(view, country, fixture)
    except ValueError as error:
        raise ValueError(f"fixture {fixture} is not in country {country}'s list: {error}") from None
    ran = run_port(image, country, keys, stubs=())
    after = bytes(ran["memory"][at:at + 8])
    if after[0] == record[0]:
        raise ValueError(f"fixture {fixture} has a managed side: the list does not take its mark")
    image.memory[:MEM_SIZE] = ran["memory"]
    return image.state(tables)
