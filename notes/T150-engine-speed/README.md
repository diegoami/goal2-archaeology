# Engine speed trial (2026-12-24), for goal2's web app (goal2 #1130)

A trial on a scratch copy of goal2's vendored kit at goal2 `adfeacf` (upstream `eab86b08`). **Nothing here is adopted**; the kit is unchanged.

Over 80% of the port's time under CPython is the imitation of registers, memory and calls, not the rules [measured: cProfile]. Two versions of that
machinery, the rule modules untouched:

- `python-only.patch`: `Regs` as slots, direct memory access where no listener is, one loop in `PortMachine.run()`, a shorter `PortFrame`.
- `with-c-module.patch` and `_fast.pyx`: the same parts as C data (Cython 3.3.2), 279 lines; for the browser built with Emscripten 5.0.3 against
  Pyodide 314.0.8.

`bench.py`: a new career's first match up to 333 frames, processor seconds. Events, frames, all memory and the registers have the same hashes
in every row (`c76935f831a6`, `214ad2475330`, `0a013b1d01cc`).

| Engine | CPython 3.13 | PyPy 3.11 | Chromium 158 |
| --- | --- | --- | --- |
| Today | 31.2 | 17.5 | about 55 (from the full match) |
| Python only | 14.2 | 8.9 | 20.9 |
| With the C module | 5.2 to 6.1 | - | 9.6 |

The full career (new career, two rounds) in Chromium with the C module: own match 163 s against 741 s, new career 2.7 s against 11.1 s, all hashes those of
goal2's `measurements/T392-web-probe/results.json` (`results.json`). Other jobs ran beside these runs, so the times are rough.

What gained nothing: leaving out the frames (10 minutes of play: 45 s with, 50 s without for 11 minutes; the same with the C module), and compiling
the rule modules or the unchanged machinery as they are.

`play.html` and `stream.js`: the match drawn while it is computed. In batches of 32 frames, each batch drawn when it arrives, 1.3 pictures a second move and the longest
freeze is 1.4 s; in batches of 4, with a buffer and the positions interpolated, 60 a second move and the longest freeze is 83 ms, at 31 engine frames a second.

Before adoption: the prover and the original under Unicorn use the same classes, so upstream's whole suite decides; the trial covers one career's
two matches and no save, replay, shoot-out or extra time.
