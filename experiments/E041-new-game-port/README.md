# E041 new-game port

Copied from the task's contract when the experiment is created. After the first record this file is append-only.

- **Task**: T143 (#743, a request from goal2 #509)
- **Question**: which bytes of the guest's memory the original's one-manager new game changes, from the DOS date call
  (E039's derived state, F033) through the title to the first manager menu, and where each lies; then (T143b, T143c)
  whether a port reproduces that memory without an image of the original.
- **Oracle**: E039's `DateTrace` (`experiments/E039-start-year/trace.py`) under Unicorn, from
  `e039-date-call-r0005.sav` (sha256 `0d9c683023c7327f17bfc29900f2eff4e703641d21d3f353693f09654688494b`), E039's
  1990 keys `6E,0D,0D,62,6F,62,0D,0D,0D` (n, Enter, Enter, `bob`, Enter, Enter, Enter), key poll `214B:0DB9`, DOS
  time 10:00:59.89, GOAL.DAT from the verified release copy in `.cache/goal2/`.
- **Static first** (rule 22): the runs here measure; the routines that write each range are read in the named view
  (T143a, finding F040). The runs corroborate the static reading and give the port its proof target.
- **Design**: `writeset.py` runs the oracle to the end of the keys and lists every linear byte of the first
  0x110000 that differs between the start and the end, as maximal ranges labelled by region (IVT, BIOS data, DOS and
  PSP, the load module, DS:7B70..FFFF, the heap, the colour text screen). `--check` counts the bytes outside a list.
  A byte written with the value it already held is not seen: this is a difference set, not a write trace.
- **Outputs**: `out/writeset-<year>.json` per DOS date; findings F040, status `proposed`.

## Records

- 2026-12-07, main cloud session, at `dc5eb1c9`: `out/writeset-1990.json` (DOS date 1990-10-04, start 1992, stage
  2) and `out/writeset-1992.json` (1992-10-04, start 1994, stage 5). Both stop at "keys done", load segment 0823.
  Bytes differing: 1990 module 10, DS:7B70.. 8708, heap 78075, screen 3199; 1992 module 10, DS 8693, heap 77651,
  screen 3097. **None** in the IVT, the BIOS data area, DOS or the PSP. The module's ten are DS:7966, 7968, 7B44,
  7B46..7B47, 7B62..7B65 (the two RNG words), 7B68.

## Amendment 1 (2026-12-07, after the first records)

The first records' region "ds-bss" ran to DS:FFFF, which overlaps the stack segment: at the date call SS = 3875
(load + 0x3052) and SP = 3DDA, so DS:E434..FCB0 is Turbo Pascal's 16 KB stack (SS:0000..3FFF) and the heap after
it, not DS data (no static reference falls there: `datarefs.tsv` lists none in DS:E434..FCB0). `writeset.py` now
labels by SS: "ds-bss" is DS:7B70 up to SS:0000, "stack" SS:0000..3FFF, "heap" from SS:4000 to A0000. The first
records stay as they were; the relabelled runs are `out/writeset-<year>-v2.json`.

## Records, continued

- 2026-12-07, at the relabelling: `out/writeset-1990-v2.json`, `out/writeset-1992-v2.json`: SS 3875 on both. 1990
  ds-bss 3292, stack 5416, heap 78075, screen 3199, module 10; 1992 ds-bss 3293, stack 5400, heap 77651, screen 3097,
  module 10.
- `out/objects-1990.json`: the first `objects.py`, which scanned DS for heap-looking pointers; ordinary data matched,
  so its object list is not a heap map (kept, not cited).
- `out/objects-1990-v2.json`, `out/objects-1992-v2.json`: the sixteen blocks `u2139_alloc_arrays` (2139:0000) asks
  `214B:0A62` for, at their pointers' values at the menu, laid out one after another from 3E69:0000 with normalised
  pointers. **Every changed heap byte is inside one of them** (`changed_outside_blocks` 0 on both dates). The
  first block starts 0x1F40 bytes above SS:4000 (3C750): an earlier allocation, before 2139:0000, to be read.
- `out/goaldat-1990.json`, `out/goaldat-1992.json` (`goaldat_map.py`): GOAL.DAT's 44,040 bytes are exactly the ten
  pieces `f_1771_018A` reads (static), and at the menu 44,031 of them still equal the file on both dates. The nine
  others are the human manager's slot 129: in the 13-byte name block at DS:9B74 the bytes 1677..1683 become
  `02 4F 62 61 79 65 72` (length 2, "Ob", then "ayer": the surname typed as "bob" written over the default
  "Player"), and in the initials block at DS:9B78 byte 129 becomes 'B'.
- `out/leftovers.json` (`leftovers.py`): GOAL.EXE's unpacked image is 0x2D380 bytes, exactly MODULE_SIZE, so the load
  module ends at DS:7B70. Yet at the date call DS:7B70..8655 holds 174 nonzero 16-byte chunks; 172 of them are the
  packed GOAL.EXE's bytes 0x15E00..0x168DF, in one contiguous run (the file is 0x168E7 bytes). They are LZEXE's
  leftovers from the decompression in memory. DS:7CA0 and the last, partial chunk DS:8650 are not found.

## Amendment 2 (2026-12-07): the port's read map

`rbw.py` asks whether the sealed port reads, before writing it, any byte a port of the new game could not give it.
`menu` builds goal2's state at the oracle's first manager menu (kept under `.cache/e041/`, never committed: it holds
GOAL.DAT and the LZEXE leftovers). `presses` wraps PortMachine's memory and records the first access to every
byte of the IVT, BIOS data, DOS and PSP, DS:7B70..8655, the stack segment, the VGA planes, the text screen and the
ROMs, through N presses of the sealed `play_action` (each match consumed with its default answers). `diff` plays the
same presses from the state and from the same state with DS:7B70..8655 (but for DS:7C16..7C29 and 8336, which the new
game writes), the stack below the menu's SP and the text screen zeroed, and compares the two states after each press.

- `out/rbw-1990-p1.json` (one press, PyPy 7.3.23, 141 s): a complete round with one match. **Never touched**: the IVT,
  the BIOS data area, DOS and the PSP, the VGA planes, the ROMs. Read first: the whole text screen (4,000 bytes, a
  save of the 80 x 25 screen), 66 bytes of dead stack (all below the menu's SP 3EEA), and 109 bytes of DS:7B70..8655:
  DS:7C16..7C25 and 8336..8337 (which the new game writes) and a stride-11 pattern DS:80EE..8329 plus 7B85, 7B8F.
- `out/diff-1992.json`, `out/diff-1992.log` (`diff`, six presses, DOS date 1992-10-04): after every press the state
  from the menu and the state with DS:7B70..8655 (but 7C16..7C29, 8336..8337), the dead stack and the text screen
  zeroed differ **only** inside those three regions: 2 bytes of DS:7B70..8655, 96 to 217 bytes of stack, 28,768 bytes
  of the screen (its pages beyond the first 4,000 bytes, never drawn). No other byte of memory differs
  (`other_ranges` empty on all six), and the initialised and code-data bytes are equal.
- `out/diff-1990-r1.log`: the first `diff` run for DOS date 1990-10-04 (renamed from `diff-1990.log`, not changed):
  five presses with the same result as 1992, then at press 6 the original refuses Denmark's eleven (an ineligible
  player, the refusal the T170 season proofs repair) and the run ended without writing its JSON. `rbw.py diff` now
  writes after each press and stops at a refusal; `out/diff-1990.json` and `.log` are its rerun.
- `out/diff-1990.json`, `out/diff-1990.log` (the rerun): presses 1..5 as in 1992 (`other_ranges` empty, initialised
  and code-data equal); the two differing bytes of DS:7B70..8655 are DS:7C3C..7C3D on every press, a word the
  presses never write; press 6 stops at the original's refusal of Denmark's eleven.

## Amendment 3 (2026-12-08): the start-up's own values

`rbw.py presses` also watches the DS values the start-up sets before the date call and the new game leaves alone:
DS:86CC..86DF, A96C..A97B, A9FF..AA00, the CRT variables AAAC..AABF, the Input and Output TextRecs (AAC0, ABC0) and
the System unit's saved interrupt vectors ACC0..AD0F (DOSBox-X's own vector values).

- `out/rbw-1992-p2-startup.json` (two presses, both complete with one match): read first, DS:A96C..A975 (the screen
  segment B800 and the pointers to `214B`'s two screen buffers), A978..A97B (the RNG pointer, DS:7B62) and A9FF..AA00
  (the delay calibration). Written first: DS:86CC..86DF, and the one CRT byte touched. Never touched: the
  TextRecs and the saved vectors. The other regions as in `rbw-1990-p1.json`.
- At the menu, on both dates, the state's 26 initialised bytes differing from the tables are the same: DS:7966,
  7968, 7B34..7B39 and 7B42..7B44 (3C75, the heap's origin SS + 0x400), 7B46..47 (67EE), 7B4A..4B (7851, the top of
  DOS memory), 7B52..55 (ExitProc 296E:136B = load + 214B), 7B5C..5D (PrefixSeg 0813 = load − 0x10), 7B62..65 (the RNG
  words) and 7B68. The two code-data bytes are the set-DS stub's relocated immediate 2DA4 (#638).

## Amendment 4 (2026-12-08): System's variables

`rbw.py presses` also watches DS:7B30..7B6F, the System unit's initialised variables (the heap's origin, pointer and
end, the top of DOS memory, ExitProc, PrefixSeg, the RNG words).

- `out/rbw-1992-p1-system.json` (one press, complete with one match): of the 64 bytes, read first only DS:7B62..7B63
  (the low RNG word the start-up set from the DOS time); six bytes are written first; the rest are not touched. The
  port does not read the top of DOS memory (7B4A) or the heap variables (7B34..7B47): a native start may hold them at
  any value, and the menu's values are kept for the full-memory comparison only.

## Amendment 5 (2026-12-08): F040's range list and `--check` (T143 Done-when 1)

`f040-ranges.json` is F040's write set as symbolic ranges (bases `ds`, `ss`, `linear` and `ptr:DS:xxxx`, the far
pointer at that DS offset in the menu state), so it holds for any load segment. `writeset.py --check` with no path
uses it, and with no `--date` replays both 1990-10-04 and 1992-10-04.

- `out/check-f040.log`, `out/check-f040-1990.json`, `out/check-f040-1992.json`: 0 changed bytes outside the list on
  both dates, exit 0.
- `out/check-control-no-A96E-1992.log` (the list without `214B`'s first screen buffer,
  `out/f040-ranges-control-no-A96E.json`): 4,000 bytes outside, exit 1.
- A correction to the earlier records: `ranges()` labels a range by its first byte, and the stack's last changed
  bytes run on into the first screen buffer at SS:4000, so `writeset-*-v2.json`'s "stack" (5,416 / 5,400) holds
  the buffer's 4,000 bytes. The stack itself changes 1,416 (1990) and 1,400 (1992) bytes. The records stay as they are.

## Amendment 6 (2026-12-08): the title (T143b)

`writeset.run(..., keys="")` stops the oracle at the title's first key read (`214B:08DD`, SS:SP 3875:3FF0, the title
tune `1771:06F3` played to its end). From the date call to there the heap does not change but for `214B`'s first
screen buffer (GOAL.DAT is read after the title's key). `runtime/original_match/port/startup.py` builds that memory
from the tables and five inputs (load segment, DOS year, BIOS tick, delay calibration, top of DOS memory), and
`tests/test_port_new_game.py -k title` compares it with the oracle's on both dates.

- `out/t143b-title.log`: outside F040's nine excluded ranges (DOS below the load segment, GOAL.EXE's code, the LZEXE
  leftovers, DS:86CC..86DF, DS:AAAC..AD0F, the stack, the first screen buffer, DOS above HeapEnd, A0000 and up) all
  293,660 bytes are equal on both dates; inside them 351,478 (1990) and 351,477 (1992) differ, reported. Changing
  the year, the tick, the calibration or the top of memory by one, or comparing with the other date's oracle, fails.
- The title's values, by routine: System's heap variables (HeapOrg SS + 0x400, HeapPtr after the 19 allocations
  without rounding, HeapEnd, ExitProc, PrefixSeg); `214B:206A`'s screen and buffer pointers, RNG pointer, year and
  calibration; `2139:0000`'s sixteen pointers and the set DS:A943 = DS:695A ∪ DS:697A (`23E4:0831/0900/08BF`);
  `0791:F3F2`'s pointers, its 4000-byte block at DS:7C1E, DS:8336 = the tick's low word; the tune's end DS:7966 = 0x19,
  7968 = 0x0D.

## Amendment 7 (2026-12-08): the title's key to 0000:003A (T143c1)

`writeset.run(..., stop_at=0x3A)` stops the oracle when the main program reaches `0000:003A`, its call of the country
selection `1771:2D15`, after the keys 'n' (the title) and Enter (the manager count, one manager).
`runtime/original_match/port/newgame.py` ports the routines between the two, instruction by instruction: the title's
GOAL.DAT load `1771:018A` (with `011B`), the manager-count menu `0021`, `214B:179C`, `init_new_game` `9B85` with
`load_countries` `9A40` and `make_squad` `97CC`; `through_title` drives them from `startup.title` as the title and
the main program call them. GOAL.EXE's DOS file library (`214B:1BF5`, `1B47`, `1A36`) is the host's, in a registry
of its own that only the driver installs; GOAL.DAT is the caller's input.

- `out/t143c1-through-title.log` (`tests/test_port_new_game.py`, all 8 tests): outside F040's nine excluded ranges
  all 293,660 bytes equal the oracle's on both dates. The ten reads take GOAL.DAT's 44,040 bytes whole and in order.
  Inside the ranges the stack differs in 244 (1990) and 243 (1992) bytes, all in dead frames below SP 3FF0 (the
  title's drawing, which the native start does not make, and the frames of DOS's library under the host) and the
  main program's uninitialised local SS:3FFC; the first screen buffer differs in 3,680 bytes because the native
  start draws no title before the manager-count screen is unpacked over it (T143c2 must show the country selection
  does not read what is left there). One changed GOAL.DAT byte (in the first block, in the squad table DS:9F03, and
  the last), the year, the manager key '2' and the other date's oracle each fail the comparison; a missing GOAL.DAT
  is refused (the original halts with 'Cannot load file').

## Amendment 8 (2026-12-09): from the country selection to the first manager menu (T143c2)

The rest of the new game, from `0000:003A` to the first manager menu's key read `000E:75D1` (in `main_menu_loop`
`000E:7439`), is ported from the listings by a generator, `generate_ports.py`, which writes
`runtime/original_match/port/newgame_ui.py` (listing-faithful basic blocks, the 8086's CF, ZF, SF and OF after each
instruction; `--check` compares the module with a fresh generation, and `out/newgame-ui-source-map.json` holds the
listings' sha256 and every block's original PCs). It holds 23 routines in `PORTS`: the country selection `1771:2D15`
with its browser `26B9` and screens, the manager's name `09A0` (`214B:1086`, at most 14 characters), the managed pool
`98C4`/`9873`, the friendlies, the routines `000E:715E`, `721E`, `724A` and `welcome_new_manager` `000E:68A4`. A
second registry, `STUBBED`, holds what only the new-game driver installs: `1771:1527` and `0AF8` (stubs in
`port/display.py`, which a round never reaches, but the country screens draw with) and `7439` as far as its first
key read (a jump out of that chunk, a menu action, is refused). `newgame.to_menu` drives them as the main program
does: `2D15` (returning to `003F`), the manager loop of `68A4` with DS:7B68, `1771:76B1`, the loop of `60CB`, and
`7439` until a key read finds no key left. Randomize (`23E4:11D7`) asks the host for the DOS time (`port/stages.py`:
a host with `dos_time` answers INT 21h AH=2Ch; the match routes' kits have none and are unchanged).

`route.new_game(goal_dat, tables, *, date, time, country, manager_name, load=None)` returns the menu's memory as a
`state/2`. Its keys are the host's: `newgame.Choose(country)` presses DOWN until the browser's highlighted entry
(the list at DS:9B56's pointer, at [0DB4] + [0DB6] - 1) is the country, then Enter; the name's characters and Enter;
`newgame.Pauses()` answers each 'press a key' pause (`000E:05F6`, its read at `0629`) with Enter until another read.
[designed] Not given, the BIOS tick follows `time` (18.2065 ticks a second), the load segment is the oracle's 0x823,
and the state's DOSBox-X header (the sealed engine only carries it) is 0x78 zero bytes.

- `out/t143c2-menu.log` (first run): the six 1992 cases equal the oracle; the six 1990 cases fail, because the
  oracle's DOWN counts were 1992's. The browser's list is DS:9BFD in a season with the flag [A923]+0x40 (DOS 1990,
  season 1992) and DS:9C7E without (`26B9` at 2726..2746): Denmark is the first entry in 1990, the 29th in 1992.
  The test's counts are now per year: 1990 Denmark 0, Brazil 33, Cameroon 66; 1992 Denmark 28, Brazil 8, Cameroon 4.
- `out/t143c2-menu-2.log` (`-k menu`, all tests): the 12 cases (both dates; Denmark, Brazil, Cameroon; 10:00:59.89
  with the name 'b' and 10:37:12.34 with 'Abcdefghijklmn') equal the oracle outside F040's nine excluded ranges, on
  all 293,660 bytes. The first screen buffer now differs in no byte (the menu screen overwrites all of it: the title
  the native start does not draw leaves nothing the country selection reads); inside the stack range 34 to 46 bytes
  differ (which frames they are is not read here; T143d's presses are the check). A changed country (Brazil for Denmark), minute (10:01) or name ('c') each fail the comparison.

## Amendment 9 (2026-12-09): the sealed Play action from the native start (T143d)

`presses.py oracle` runs E039's oracle (Unicorn) to the first manager menu of a new game with Denmark and the name
'b' at a given DOS time and keeps its memory as goal2's state under `.cache/e041/` (never committed). `presses.py
compare`, under PyPy 3.11.13 (PyPy 7.3.20), first denies itself Unicorn and every open of a file named GOAL.EXE,
builds `route.new_game`'s state for the same inputs, and presses the sealed Play action three times from both
states (`route.DEFAULT_KEYS`, each match consumed with its default answers). After each press it compares the seven
fields of goal2's season proofs (`goal2/tests/season_oracle.py` FIELD_SPECS: the countries, the players, the
fixtures, the game block, the manager slots at [A91F], DS:7B62 and DS:8336) and the press's status. A control then
presses once from `new_game`'s state a minute later, against the first press from the oracle's menu.

- `out/t143d-presses-1990-1037.json` and `out/t143d-presses-1992-1037.json` (10:37:12.34, the proof of Done-when 4):
  at the menu and after each of the three presses (each a complete round with one match) the seven fields and the
  status are equal; the control a minute later differs in the countries, players, fixtures, game block and both RNG
  words (1992 also [A91F]). `new_game` took 3 to 4 s and opened no GOAL.EXE; Unicorn could not be imported.
- `out/t143d-presses-1990.json` (10:00:59.89): equal on all three presses; its control differs likewise.
- `out/t143d-presses-1992.json` and `.log` (10:00:59.89, the first run): presses 1 and 2 equal; at press 3 the
  original refuses Denmark's eleven ("Denmark has an ineligible player in the first team", the refusal E041's
  Amendment 2 met at 1990's sixth press and goal2's season proofs repair by a squad swap), and the script, which then
  had no handler, stopped. `presses.py` now records a refusal per side and ends the run there (not `equal`):
  `out/t143d-presses-1992-r2.json` is the rerun, both sides refusing press 3 with the same message after two equal
  presses. The time 10:37:12.34 is the other clock of the menu cases (Amendment 8), not chosen by trying others.
- `tests/test_port_new_game.py -k presses` checks these records' verdicts and runs `new_game` in a child that has
  denied itself Unicorn and GOAL.EXE.
