# F040 A new game builds its memory from GOAL.DAT in sixteen heap blocks and DS, and touches no DOS memory

- **Status**: proposed (T143a, T143b, T143c1, T143c2, T143d; #743). What is not yet read is listed under Open.
- **Question**: T143 (#743, from goal2 #509). For a one-manager new game, from the DOS date call (F033) to the first
  manager menu: which memory the original changes and which routine changes it. Also, which memory outside that the
  sealed port reads, so that a port can build the menu's memory without an image of the original.
- **Artifact**: goal2-a949da2f listings (`static/goal-exe/code/`, unpacked sha256 6fd8c5ef…3188); for the runs, the
  E039 date-call state `e039-date-call-r0005.sav` (sha256 0d9c6830…494b) and GOAL.DAT of goal2-67cf27d6 (sha256
  bc5e5c04…60ca).
- **Method**: static first (rule 22): the main program `0000:0000`, `u2139_alloc_arrays` `2139:0000`, the loader
  `f_1771_018A`, `load_countries` `1771:9A40` and `init_new_game` `1771:9B85`, read in the listings and the named
  view, with `datarefs.tsv` for the DS ranges. The listing cannot say which bytes end up different, nor give the
  heap's addresses, so E041 runs E039's oracle (Unicorn, no DOSBox-X) from the date call to the menu on two dates
  and counts every changed byte by region (`writeset.py`), by heap block (`objects.py`) and against the file
  (`goaldat_map.py`).
- **Intervention**: none.

## Answer

- **The main program is a fixed sequence.** After the unit start-ups (`23E4:0000`, `2382:0000`, `214B:206A` with the
  date call, `2139:0000`, `2138:0000`, `0791:F3F2`), it calls the title `1771:080C`. A non-zero return (a loaded
  game) skips to `main_menu_loop 000E:7439`. Otherwise it calls `214B:179C`, `init_new_game 1771:9B85`,
  `set_managed_countries 1771:2D15`, `welcome_new_manager 000E:68A4` for each manager m (with `[A91F] + 3(0x80+m)`),
  `run_stage 1771:76B1`, `announce_stage_to_manager 000E:60CB` for each manager, then `main_menu_loop`. The loop
  variable is DS:7B68. static:static/goal-exe/code/seg_0000_01.asm:1
- **The arrays are sixteen heap blocks, allocated once at start-up.** `u2139_alloc_arrays` asks `214B:0A62` for, in
  order: DS:9B68 0x810, 9B6C 0x8387, 9B70 0xBF5, 9B74 0x6DB, 9B78 0x87, A917 0x603F (countries), A91B 0xEF24
  (players), A91F 0x195 (managers), A923 0x10E (game), A927 0x3C2 (pool), A92B 0x4B48 (fixtures), A92F 0x2448, A933
  0x1C00, A937 0x348, A93B 0x348, A93F 0x1E0. It then copies a 32-byte constant from DS:695A to DS:A943.
  static:static/goal-exe/code/seg_2139_01.asm:1 At the date call the sixteen pointers are still zero. At the
  menu the blocks lie one after another from 3E69:0000 (load 0823), each pointer normalised (offset below 16).
  static:experiments/E041-new-game-port/out/objects-1990-v2.json:1
- **GOAL.DAT is read whole and verbatim into ten places.** `f_1771_018A` (called by the title) opens `goal.dat`
  (`1771:0181`) and reads, in order, the five first blocks above (0x810, 0x8387, 0xBF5, 0x6DB, 0x87 bytes), then
  DS:9D80 0x183, DS:9B7C 0x81, DS:9BFD 0x81, DS:9C7E 0x81 and DS:9F03 0xA14: 44,040 bytes, the file's size.
  static:static/goal-exe/named/seg_1771_01.c:85 At the menu, 44,031 of them still equal the file on both dates.
  The other nine are the human manager's slot 129: the 13-byte name at DS:9B74 + 13·129 becomes length 2, "Ob",
  followed by "ayer" (the surname written over the default "Player"), and the initial at DS:9B78 + 129 becomes 'B'.
  static:experiments/E041-new-game-port/out/goaldat-1990.json:1 static:experiments/E041-new-game-port/out/goaldat-1992.json:1
- **What changes from the date call to the menu.** On DOS dates 1990-10-04 and 1992-10-04, keys n, Enter, Enter,
  `bob`, Enter, Enter, Enter, the changed bytes (1990 / 1992) are: heap 78,075 / 77,651; the stack (SS:0000..3FFF,
  SS = load + 0x3052) 1,416 / 1,400; `214B`'s first screen buffer (SS:4000..4F9F, DS:A96E) 4,000 / 4,000; DS:7B70 up
  to SS:0000 3,292 / 3,293; the colour text screen 3,199 / 3,097; the load module 10 / 10; the IVT, the BIOS data
  area, DOS and the PSP **0** / **0**. Every changed heap byte is inside one of the sixteen blocks. (The first records labelled a range by its start, so
  the screen buffer, contiguous with the stack's last changed bytes, was counted as 5,416/5,400 bytes of stack: E041
  Amendment 5.) The ten in the load module are DS:7966, 7968
  (`1771:06F3` the title tune, `214B:1EF1`), 7B44, 7B46..47 (System `23E4`'s heap variables), 7B62..65 (the two RNG
  words, `23E4:11D7`) and 7B68 (the main program's loop). static:experiments/E041-new-game-port/out/writeset-1990-v2.json:1
  static:experiments/E041-new-game-port/out/writeset-1992-v2.json:1 static:experiments/E041-new-game-port/out/check-f040-1990.json:1 static:static/goal-exe/datarefs.tsv
- **load_countries writes the countries, the managers' table and the squads from the DS pieces.** World rank from
  DS:9BFD (block 8), continent and rank from DS:9C7E (block 9), the manager byte c, `[A91F] + 3c` = c, the default
  tactics from DS:9B7C (block 7), squad words 20(c−1)+1..20c, then `make_squad 1771:97CC` for each country (F007).
  static:static/goal-exe/named/seg_1771_07.c:592

- **214B's start-up ends with the date call, and its two screen buffers sit below the sixteen blocks.**
  `u214b_unit_init 214B:206A` in order: compares ParamStr(1), upper-cased, with the string at `214B:2067` and sets
  DS:A9FC (the sound flag); `u214b_video_mode_setup 0755`; `u214b_calibrate_delay 1DA7` (DS:A9FF, host-dependent: E039
  fixes it with `cycles=30000`); two zeroed 4000-byte buffers (`214B:0A62`-style allocation) at DS:A96E and DS:A972;
  hides the cursor; the RNG pointer DS:A978 := DS:7B62; ExitProc DS:7B52 := 214B:136B; then `u214b_get_date 1C63`,
  which keeps only the year, in DS:A9FD. static:static/goal-exe/named/seg_214B_02.c:1027 The two buffers are the
  0x1F40 bytes between SS:4000 and the first block (3C750 + 8000 = 3E690). At the menu all 4,000 bytes of the first
  (DS:A96E) differ from the date call; the second does not change.
  static:experiments/E041-new-game-port/out/objects-1990-v2.json:1 static:experiments/E041-new-game-port/out/check-f040-1990.json:1 static:experiments/E041-new-game-port/out/check-f040-1992.json:1
- **The second RNG word DS:8336 comes from the BIOS tick, at a start-up after the date call.** `unit_0791_init
  0791:F3F2` sets it (`runtime/original_match/route.py` SPEAKER_SEED, F006). Like the DOS clock, a port takes it as an
  input. static:static/goal-exe/datarefs.tsv

- **Above the load module, DS:7B70..8655 starts out holding the packed GOAL.EXE's tail.** The unpacked image is
  0x2D380 bytes, exactly the load module, so nothing of the file's image lies above DS:7B6F. Yet at the date call 172
  of the 174 nonzero 16-byte chunks there are the packed file's bytes 0x15E00..0x168DF, in one contiguous run: LZEXE's
  leftovers from decompressing in memory. static:experiments/E041-new-game-port/out/leftovers.json:1 The new game
  changes only DS:7C16..7C29 of that range (above), so at the menu the rest still holds them. A port cannot write
  them without carrying GOAL.EXE's bytes (goal2 CLAUDE.md rule 14). They can be left out only if no routine the port
  runs reads one before writing it: the routines that reference DS:7B7E..85xx are the match engine's (`0791`,
  `000E`; `datarefs.tsv`), which suggests the match initialises them, but that is not yet shown.

- **The sealed port never touches DOS memory, and what it reads unwritten does not reach the game.** Through one
  sealed round from the menu (`play_action`, a match consumed to its end), with every access to PortMachine's memory
  recorded, the port neither reads nor writes the IVT, the BIOS data area, DOS, the PSP, the VGA planes or the ROMs.
  It reads before writing the whole text screen (a 4,000-byte save), 66 bytes of dead stack below the menu's SP 3EEA,
  and 109 bytes of DS:7B70..8655. static:experiments/E041-new-game-port/out/rbw-1990-p1.json:1 Played again from the
  same menu with DS:7B70..8655 (but for DS:7C16..7C29 and 8336..8337, which the new game writes), the stack below
  SP and the text screen set to zero, the states after each press differ only inside those three regions: the word
  DS:7C3C..7C3D (never written by the presses), the dead stack, and the screen's undrawn pages. Every other byte of
  memory, the initialised bytes and the code-data bytes are equal, press after press: six presses from DOS 1992,
  five from DOS 1990 (the sixth stops at the original's refusal of Denmark's eleven, which the season proofs
  repair). static:experiments/E041-new-game-port/out/diff-1992.json:1 static:experiments/E041-new-game-port/out/diff-1990.json:1

- **Of the start-up's own values, the port reads five: the screen segment, the two buffer pointers, the RNG pointer
  and the delay calibration.** Watched through two sealed presses: DS:A96C..A975 (B800 and the pointers to the two
  screen buffers), A978..A97B (DS:7B62) and A9FF..AA00 (the calibration, 0x10B7 under E039's fixed cycles) are read
  before any write. DS:86CC..86DF and the CRT variables are written first; the Input and Output TextRecs (DS:AAC0,
  ABC0) and the saved interrupt vectors (DS:ACC0..AD0F, DOSBox-X's values) are not touched.
  static:experiments/E041-new-game-port/out/rbw-1992-p2-startup.json:1 The initialised bytes the start-up changes are
  arithmetic on the load segment (the heap's origin SS + 0x400, ExitProc load + 214B:136B, PrefixSeg load − 0x10, the
  set-DS immediate load + 0x2581), except the top of DOS memory (DS:7B4A) and the RNG words.
  static:experiments/E041-new-game-port/README.md:1
- **The remaining DS ranges, by the routines that address them.** DS:7C16..7C29: every word is addressed by
  `0791:F3F2` (the unit start-up after the date call that also seeds 8336), several also by 0791's match routines.
  DS:9B43..9B67: 1771's title and new-game routines (`1771:0BC4`, `11E1`, `1289`, `13D0`, `157D`, `25EA`, `26B9`) and
  0791 (`B19D`). DS:A964/A965: `214B:0755` (the video-mode set-up) and 214B's screen routines, with `1771:0F58`,
  `0FB1`, `157D`. DS:AAA4: 214B's screen routines (`19F4`, `1A36`, `1AD1`, `1B47`); AAA6..AAAA: `235C:0136`, `0159`
  (the DOS unit) and `214B:0813`; AAB0: `2382:00E7`; AAB2: 24 routines, the main menu loop `000E:7439` among them.
  static:static/goal-exe/datarefs.tsv
- **The write set, as a range list.** `experiments/E041-new-game-port/f040-ranges.json` lists, relative to DS, SS, the
  far pointers DS:9B68..9B78, A917..A93F, A96E, A972 and the text screen, every range the new game changes: the DS
  ranges of the table above, the stack, the two screen buffers, the sixteen blocks at their allocated sizes, and the
  screen's page 0 (B8000..B8F9F). From the date call to the menu, on both dates, 0 changed bytes lie outside it; without
  the first screen buffer, 4,000 do (the control).
  static:experiments/E041-new-game-port/out/check-f040.log:1 static:experiments/E041-new-game-port/out/check-control-no-A96E-1992.log:1
- **Of System's variables, the port reads only the RNG word.** Over a press, of DS:7B30..7B6F only DS:7B62..7B63 is
  read before written; the top of DOS memory (7B4A) and the heap's origin, pointer and end (7B34..7B47) are never read,
  so a native start needs the DOS time (for the RNG) but not the emulator's memory size.
  static:experiments/E041-new-game-port/out/rbw-1992-p1-system.json:1

- **The memory at the title follows from the tables and five inputs.** At the title's first key read (the tune
  played to its end), outside nine excluded ranges (DOS's memory below and above the program, GOAL.EXE's code, the
  LZEXE leftovers, DS:86CC..86DF, DS:AAAC..AD0F, the stack, `214B`'s first screen buffer, A0000 and up) every byte
  follows from GOAL.EXE's tables, the load segment, the DOS year, the BIOS tick, the delay calibration and the top
  of DOS memory: the heap is zero; the allocations are 214B's two 4000-byte buffers, the sixteen blocks and
  `0791:F3F2`'s 4000-byte block (DS:7C1E), in that order, without rounding; DS:A943 is the union of the set
  constants DS:695A and 697A. static:static/goal-exe/named/seg_2139_01.c
  static:static/goal-exe/named/seg_0791_13.c static:static/goal-exe/named/seg_1771_01.c
  static:experiments/E041-new-game-port/out/t143b-title.log:1
- **From the title's key to the country selection, the memory follows from the title's and GOAL.DAT.** With the
  keys 'n' and Enter, the main program reaches `0000:003A` (its call of `1771:2D15`) after `1771:018A` reads GOAL.DAT
  whole (44,040 bytes, ten reads in file order), the manager-count menu `0021`, `214B:179C` and `init_new_game`
  `9B85`. Ported instruction by instruction from the title's memory, these leave every byte outside the nine excluded
  ranges equal to the original's on both dates; DOS's file calls answer with handle 5, error 0 and each read's count.
  static:static/goal-exe/code/seg_1771_01.asm:168 static:static/goal-exe/code/seg_1771_14.asm:386
  static:experiments/E041-new-game-port/out/t143c1-through-title.log:1
- **From the country selection to the first manager menu, the memory follows from that and the player's choices.**
  The country selection `1771:2D15` (its browser `26B9`), the manager's name `09A0`, `000E:68A4`, `1771:76B1`,
  `000E:60CB` and `main_menu_loop` `000E:7439` up to its first key read `000E:75D1`, ported from the listings by a
  generator, leave every byte outside the nine excluded ranges equal to the original's in twelve cases: both dates,
  three countries (Denmark, Brazil, Cameroon), two DOS clock minutes (Randomize reads the DOS time here, F032) and
  names of 1 and 14 characters. The browser lists the countries from DS:9BFD in a season with the flag [A923]+0x40
  and from DS:9C7E without, so a country's place differs between the two dates. The first screen buffer differs in
  no byte at the menu. static:static/goal-exe/code/seg_1771_04.asm:80
  static:experiments/E041-new-game-port/out/t143c2-menu-2.log:1

## Alternatives and limits

- The read map and the differential cover the presses they ran (six from DOS 1992, five from DOS 1990) and one
  sealed round; a routine a later round reaches could read what those did not. T143d's longer comparison is the
  wider check: from the native start (Denmark, both dates) the first three sealed presses equal those from the
  original's menu on the seven fields of goal2's season proofs; beyond the third press it is not compared.
  static:experiments/E041-new-game-port/out/t143d-presses-1992-1037.json:1
- At `0000:003A` the first screen buffer differs from the original's in 3,680 bytes: the native start draws no
  title, and the manager-count screen is unpacked over what was there. At the first manager menu it differs in none
  (T143c2): what the title left is overwritten before anything compared reads it.
- The twelve menu cases press keys the browser accepts (DOWN, Enter) and printable names; other browser keys (UP,
  the page keys, the squad view 'S'), Esc and an empty name are not compared.
- The title is measured with the tune played to its end (no key during it). A key pressed during the tune leaves
  other values at DS:7966 and 7968.
- The oracle is Unicorn from E039's date-call state, not DOSBox-X itself; the date call's own state was derived from
  a DOSBox-X savestate (F033).

## Inferences

- **A native new game needs no byte of GOAL.EXE beyond the vendored tables.** What the port reads before writing is
  either the tables, the inputs of a DOS start-up (the load segment, the DOS date and time, the BIOS tick, the delay
  calibration), or regions whose zeroing leaves its presses unchanged (the LZEXE leftovers, the dead stack, the text
  screen). static:experiments/E041-new-game-port/out/diff-1992.json:1
  static:experiments/E041-new-game-port/out/t143b-title.log:1

## Open (for T143c)

- What each of those DS variables means (T143b and T143c port the routines that write them); the stack's 1.4 KB (live
  frames at the menu or dead leftovers); the screen.
