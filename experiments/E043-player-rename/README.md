# E043 player rename (F2 at the held team menus)

Copied from the task's contract when the experiment is created. After the first record this file is append-only.

- **Task**: T145 (the sealed engine's `Match.answer(names=...)`, a request from goal2: the owner's 2026-12-16 decision
  that F2 (rename a player) is offered at the held pre-match bench, the half-time bench and during a match)
- **Question**: does F2, pressed through the original's own SELECT TEAM keys (`answer(edit_only=True, names={word: text})`),
  leave in the held match's memory exactly what the original's `1771:4859 edit_player_name` leaves on a private copy
  (T341's route in goal2: the same routine on a PortMachine, the typed text and Enter at the editor's key site
  `214B:112B`); which bytes besides the three regions (DS:9B70 + w, DS:9B6C + 11 w, DS:0C1A) does a rename visit
  change; and does a match with renames go on as the match without them, the name text apart?
- **Static first** (rule 22): `named/seg_0791_13.c` (E44F: the F2 case `cVar3 == -0x60` is ungated by pane, budget
  or `in_match_menu_used`; its call `edit_player_name(2, 8, word)` returns at `0791:E700`), `named/seg_1771_04.c`
  (4859), `named/seg_214B_02.c` (the editor 1086, its key read at `214B:112B`, its wait `0D90` polling `0723` at
  `214B:0DB9`). The runs only check what the reading says.
- **Oracles**: the sealed port on PyPy 3.11 (`Match` on `Image.from_state`), the original's code under Unicorn
  (`Match(engine='original')`), and T341's private route (`tests/test_player_rename_t145.py: reference_run`).
- **Inputs**: the entry state of `tests/test_route_sealed.py` (`E040-r0004`, asset
  `f8b22081eeb072e5-e006-1337-r0004.sav`, sha256 `f8b22081eeb072e5b371a5b36628a745cc359efcfdabf6dc2cdaab4ebc66263c`),
  the manager-menu state `E006-r0001` (asset `e0afff6751747233-e006-1000-r0001.sav`, sha256
  `e0afff6751747233f6ab8b9ba73dab0790b7509f15257ed7ae24f528b935657d`), and the decider match
  `Fixture(first=7, second=27, index=3, kind=8)` with seed 5 (level after 90 minutes).
- **Design** (`rename.py`): `bytes` (the changed bytes of a rename visit by class, both backends), `reference`
  (T341's whole script on the manager-menu state against the match's regions), `contexts` (the decider match through
  pre_match, half_time, pause, substitution and both extra_time menus with a rename at each, and the same match without
  them, both backends). Each run writes a new `out/T145/<name>-<run>.json`, never over an existing file.

## Records (append-only)

- `out/T145/reference-r0001.json`: T341's whole script (PREPARE 1771:52CC, 1771:4859 with the typed text and Enter at 214B:112B,
  EXIT 1771:5532) on the manager-menu state E006-r0001, the editor alone on the same state, the match's F2 on the entry state
  and the derived rule, for the ten texts of `tests/test_player_rename_t145.TEXTS`: all four equal for every text.
- `out/T145/bytes-r0001.json`, `bytes-r0002.json`: the first two revisions of `rename.py bytes`. r0001 compared the byte counts of the
  decision-to-rename difference across the backends, which differ by a byte of stack residue (T80: no raw cross-backend identity);
  r0002 still compared screen-cell counts, which differ by a few cells. Kept as they are; r0003/r0004 compare what is claimed.
- `out/T145/bytes-r0003.json`, `bytes-r0004.json`: the changed bytes of a rename visit against a visit that renames nothing
  (`noop_visit_to_rename`) and against the decision before it (`held_to_rename`), by class, for six cases, on the sealed port and on
  the original under Unicorn: identical per class for the first; the same classes for the others; unclassified bytes none.
  r0004 adds the regions (r0003 dropped them from the file).
- `out/T145/contexts-r0001.json`: the decider match (kind 8, seed 5, substitution_control) through pre_match, half_time, pause,
  substitution and both extra_time menus with a rename at each, and without; sealed port and original under Unicorn; a saved
  match replayed at each visit (the port at five, the original at six): every comparison true; the digests of the events and draws.
- Inputs' hashes are in each record (`inputs`): the entry state `f8b22081eeb072e5-e006-1337-r0004.sav`, the tables' sha256, and
  for `reference` the manager-menu state's own sha256.
