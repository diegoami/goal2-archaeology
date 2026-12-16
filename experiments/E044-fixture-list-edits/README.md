# E044 fixture list edits (T146: watching another country's match, cancelling and rearranging one's own friendly)

Copied from the task's contract when the experiment is created. After the first record this file is append-only.

- **Task**: T146 (goal2's request for v0.2: #570 watch another country's match, #571 cancel or rearrange your own friendly; the
  owner's decisions of 2026-12-16: the tick on the fixture list is the choice for watching, cancel and rearrange are required).
- **Questions**:
  1. (Part A) On the sealed route, a fixture ticked on the fixture list (first byte 0xFE) with no managed side: is it asked once,
     and does `Y` at the route's own question (`214B:157C<0791:E86E`) give a Match with `side is None` that plays with no decision,
     resumes, and ends in the same state on a second run? What does an N, Esc or Enter do, which fixtures can a player tick, which
     kinds re-ask whatever the mark, and what happens to a ticked managed fixture and a ticked fixture of the unplayed class
     (kind 0)? Is writing the mark byte the same as the original's tick?
  2. (Part B) One far call of `1771:7BA2` country_fixture_list on the sealed port (`PortMachine`, every real port, goal2's
     `install_menu_ports`) against the original under Unicorn with one key script: for ticks, cancels, rearranges to chosen
     opponents (the picker's first and last positions, world order, the old opponent, the own country, Esc), the refusal
     (an opponent list whose oldest entry is pending, the C29 byte), a chain of edits, and the same after press 1: is every
     byte of memory and both seeds equal, and which bytes does a visit change? What does the next Play do with the changed state?
  3. F031 C29, C-FRI-12, the picker's key sequence, what a player can cancel.
- **Static first** (rule 22): `named/seg_1771_06.c` (7BA2, 7A9A, 78BA, 793F), `named/seg_1771_02.c` (26B9),
  `named/seg_214B_02.c` (15B1), `code/seg_1771_11.asm` 7A9A-7B9C and 7DDD-7E3B, `named/seg_000E_05.c` (6C21, 6CA7),
  `named/seg_0791_13.c` (E80D), `calls.tsv` (the callers). The runs check what the reading says.
- **Oracles**: the sealed port on PyPy 3.11 (`PortMachine`, `install_menu_ports`), the original's code under Unicorn
  (`machine.Machine`, no port), `route.Route(entry="play_action")` for the next press.
- **Inputs**: the manager-menu state `E006-r0001` (asset `e0afff6751747233-e006-1000-r0001.sav`, sha256
  `e0afff6751747233f6ab8b9ba73dab0790b7509f15257ed7ae24f528b935657d`, the one tests/test_play_action_sealed.py uses; Denmark,
  country 7, managed; fixture 1 its friendly with 27, fixture 2 the round's first computer match 6 v 32, fixture 5 its kind-2
  match), the entry state `f8b22081eeb072e5-e006-1337-r0004.sav` (only for the C29 byte), and the state after press 1 made by
  the sealed route. Declared changes of a case are edits of the original's image (fixture records, list words, one byte).
- **Design**: `fixture_list.py` (the key scripts from the state's memory, the two backends, `compare`, `classify`, the cases,
  `toggle_watch`), `run.py` (the records), tests/test_watch_other_match_t146.py (`headline`, `variants_all`, the checks) and
  tests/test_friendly_edit_t146.py (`Matrix`, `Effects`, `ToggleEquivalence`). A run writes a new `out/T146/<name>-<run>.json`,
  never over an existing file.
- **Key scripts** (the rig builds them from the memory; the codes are `214B:08DD`'s): UP 0xAC, DOWN 0xB1, HOME 0xAB, ENTER 0x0D,
  ESC 0x1B. In the list: DOWN or UP `position - top` times (`top` is 21, or the first non-empty entry after it; the list shows
  entry `top` in its first row), then ENTER. A tick or a cancel is `[moves] ENTER ESC`. A rearrange is `[moves] ENTER ENTER
  HOME DOWN*(i-1) ENTER ESC` with `i` the 1-based position of the country in the picker's order (`DS:9C7E`, or `DS:9BFD` when
  `[game+0x40]` is non-zero), one more ENTER before the last ESC for the refusal's message, ESC alone instead of the picker's
  HOME .. ENTER to leave it, and the first ENTER pair repeated for a second edit.

## Records (append-only)

- `out/T146/watch-variants-r0001.json`: from the state after press 1, the ask table (fixture 2 of each kind 1, 2, 8, 200, 201,
  203, 101, 103 at 0xFE and 0xFF, answered N), the answers (y, Y, Enter, n, Esc), a ticked managed fixture, a managed fixture
  at 0xFF, a ticked and an unticked fixture of kind 0, a tick one round later.
- `out/T146/watch-y1-r0001.json`, `watch-y2-r0001.json`, `watch-n-r0001.json`, `watch-unticked-r0001.json`: two presses from
  the entry state with fixture 2 ticked and Y (twice), ticked and N, unticked and Y. The probe of goal2 #570 on this repository's
  sealed route: `Y` 1002 events for fixture 2, final hash `1f0afbdb4633c9d0...`, seeds (9809, 19670); `N` seeds (9809, 61501).
- `out/T146/refusal-byte-r0001.json`, `refusal-byte-r0002.json`: C29: where the refusal test reads for an empty opponent list (ES:FFFE of the
  fixtures' segment, linear 0x6DB3E), what is there (0), and that every byte of the free heap above the sixteen blocks is zero, in both
  states. r0001 did not name the second state's hash; r0002 adds the `sha256` of each state file (r0001 is kept as it is).
- `out/T146/friendly-r0001.json`: every visit of the list on both backends: keys, sites, differing spans and their class,
  display stubs reached, fixture and list changes, seeds, hashes.
- `out/T146/effects-r0001.json`: the next press after a cancel and after a rearrange, sealed against the original's route.
- `out/T146/toggle-equivalence-r0001.json`: a ticked fixture by the ported list and by writing the byte, pressed on with Y: the
  states at the Match's stop and after it is played.
