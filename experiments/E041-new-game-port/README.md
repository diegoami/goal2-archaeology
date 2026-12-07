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
