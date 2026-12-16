# E041: Ghidra 12.2 DOS relative branches and MZ segment starts

## Answer

[confirmed] **Both 12.1.4 behaviors persist in Ghidra 12.2.** Stock 12.2 computes incorrect
16-bit relative destinations and assigns the first seven bytes of the `2138` routine to the
preceding `1771` block. The existing, unchanged `tools/static/ghidra/GoalSetup.java` corrects both
behaviors in every case measured here.

[designed] **Keep both workarounds for any future 12.2 analysis. Do not migrate the canonical
pipeline on the basis of this experiment.** The pinned 12.1.4/JDK 21 pipeline, its version guard,
and all committed decompilation evidence remain unchanged. No Ghidra or REA issue was filed.

[confirmed] REA 7.0.0, using a fresh Ghidra 12.2/JDK 25 import for each query, returns the same
correct ordinary destination and the same incorrect crossing/wrapping destinations as plain
Ghidra. It also exposes the same segment ownership. No REA-only decoder or loader discrepancy was
established.

## Inputs and installations

The normal pipeline supplied the packed executable from `.cache/goal2/GOAL.EXE`. Every original-game
run used a separately unpacked copy with these exact identities:

| input | bytes | SHA-256 |
| --- | ---: | --- |
| packed `GOAL.EXE` | 92,391 | `a6928b0bb7cda0303ac8daf8690efc56ef1792dddaccb5c6f3d85af1f68d3664` |
| unpacked `goal.exe` | 193,408 | `6fd8c5ef995358ff8e5e47d60de61dccd7bdf8e73f2f584018fcfe4c8c713188` |

[confirmed] The unpacked digest matched in all four configurations and in every original-game REA
response. No original executable, original byte dump, Ghidra project, or original REA JSON response
is committed. The public summaries contain addresses, counts, names, and hashes only.

The established tools were preserved and the new tools installed alongside them:

| tool | exact build | release archive SHA-256 |
| --- | --- | --- |
| Ghidra 12.1.4 | revision `8b6bbb857accdfa20dc5b2f5dea471178c2e9fbc`, 2026-09-21 | `ddac49f903da9d5bac833e5cc79395098b9c33cfd3279be5f31bd00387d2d4db` |
| Temurin JDK 21 | `21.0.12.1+1` | `ce79869e1307ed8ee1e2baa86a412b1eb5b75d10a01006d788a6f968bcfaee94` |
| Ghidra 12.2 | revision `8ca9077040cc43cd790babcfccf19475622a3e9a`, 2026-10-16 | `2c2cd776db3c1f6a097ba418922378ac3649cadd5e844a6f5f088ae628a7be67` |
| Temurin JDK 25 | `25.0.5.1+2` | `760f91b22c3efc9bd1b64ff950598231be82928cc807e30691a0e7a2995a62c0` |
| REA | 7.0.0, bridge sources `421293b926bfa9813211da076b29f501b53c382db659370dd71c812e1b7b2ead` | npm package selected as `rea-agents@7.0.0` |
| Node for REA | 24.22.1 | installed by `nvm`; its published checksum was verified by `nvm` |

[confirmed] REA's scoped Node/Ghidra/JDK checks were healthy. Its wider environment check remained
false because unrelated optional clients/providers were not configured; no registration or client
configuration was changed.

[confirmed] The canonical guard still rejects 12.2 before creating an output directory:

```text
decompile.sh: Ghidra 12.1.4 needed, /home/diego/tools/ghidra_12.2_PUBLIC is '12.2'
```

See `out/guard-v1/result.json`. `run_matrix.py` also checked the canonical `GoalSetup.java`,
`decompile.sh`, and decompiled README hashes before and after the matrix.

## Method

Each of the four original-game configurations used a new temporary project, the same unpacked
input, `MzLoader`, `x86:LE:16:Real Mode`, compiler spec `default`, initial segment `1000`, Ghidra's
default auto-analysis, and `-max-cpu 2`:

1. `12.1.4-stock`: 12.1.4/JDK 21, no project setup script.
2. `12.1.4-adjusted`: 12.1.4/JDK 21, the unchanged canonical `GoalSetup.java`.
3. `12.2-stock`: 12.2/JDK 25, no project setup script.
4. `12.2-adjusted`: 12.2/JDK 25, the unchanged canonical `GoalSetup.java`.

`E041Load.java` ran immediately after MZ loading and before any project repair. It recorded every
memory block, 1,916 relocations, register/language information, and file-versus-memory probe bytes.

After auto-analysis, `E041Analysis.java` recorded actual `Instruction.getFlows()`, flow references,
function entries, containing functions, block ownership, and CS values. A separate control then
forced only the branch sources missing from auto-analysis and recorded the tables again. This keeps
**missing decode** distinct from **wrong destination**. It does not create missing functions in a
stock import.

[derived] Expected relative targets were calculated independently from the tracked listing's bytes,
with CS unchanged:

```text
target IP = (instruction IP + instruction length + signed displacement) mod 65536
```

The census has 8,018 relative branches: 2,270 `E8` calls, 673 `E9` jumps, 1,455 `EB` jumps, and
3,620 conditional/loop branches. Fifty-nine have IP wraparound. `inputs/input-manifest.json` has the
opcode and segment breakdown.

[confirmed] The adjusted runs combine alignment, relocation updates, register context, and routine
seeding, as the canonical script does. Consequently, improved discovery is not attributed solely to
alignment. The independent fixtures below isolate the two defects themselves.

## Required cases: expected and observed

The following are **flow destinations**, not just Ghidra's rendered operand. Both stock versions
produced the same destinations; both adjusted versions produced the same destinations.

| case | independent calculation | 12.1.4 / 12.2 stock flow | 12.1.4 / 12.2 adjusted flow | result |
| --- | --- | --- | --- | --- |
| ordinary `000E:054B` | `054E + signed(FF0F) = 045D` | `100e:045d` | `1000:045d` | stock and adjusted correct |
| 64 KiB crossing `0791:2581` | `2584 + 7CDC = A260` | `100e:1a90` | `2000:a260` | stock wrong, adjusted correct |
| IP wrap `1771:9810` | `(9813 + 78D4) mod 10000 = 10E7` | `3581:2fe7` | `4000:10e7` | stock wrong, adjusted correct |

[confirmed] The flow reference from each source equals its flow destination in every cell. Stock
12.2's rendered instructions are respectively `CALL 0x1000:053d`, `CALL 0x1000:1b70`, and
`CALL 0x3000:87f7`. In particular, the ordinary call's rendered text must not be used in place of
its actual, correct flow `100e:045d`.

Function existence alone is not a target check: another caller can create the expected function even
when this source flows elsewhere. The reference counts show the recovered source edges:

| expected entry | stock 12.2 function / references | adjusted 12.2 function / references |
| --- | --- | --- |
| `000E:045D` | `FUN_100e_045d` / 2 | `f_000E_045D` / 2 |
| `0791:A260` | `FUN_1791_a260` / 1 | `f_0791_A260` / 2 |
| `1771:10E7` | `FUN_2771_10e7` / 15 | `f_1771_10E7` / 18 |

## Segment-start result

[confirmed] Both stock versions have byte-identical load tables. At `2138:0000`, all 16 probed
bytes equal the unpacked input. They are not lost or shifted. Their block and context are wrong:

| address | stock block ownership immediately after MZ load | stock post-analysis entry | adjusted post-analysis entry |
| --- | --- | --- | --- |
| `2138:0000` | `CODE_4`, whose start is `2771:0000`; seven bytes precede `CODE_5` at `3138:0007` | `FUN_2771_9c70`, CS `2771` | `f_2138_0000` at `5000:0000`, CS `5000` |
| unaffected `2139:0000` | own `CODE_6`, start `3139:0000` | `FUN_3139_0000`, CS `3139` | `f_2139_0000` at `6000:0000`, CS `6000` |

[confirmed] REA independently reports `CODE_4 = 0x27710..0x31386`,
`CODE_5 = 0x31387..0x3138f`, and the seven-byte function `FUN_2771_9c70`. Its read at `0x31380`
returns all 16 bytes completely. Its load-image status is `verified` with no failed checks: this
verifies the observed loader mapping, not the heuristic's claim about original segment ownership.

The adjusted segment map is preserved in both adjusted runs' `analysis-segmap.tsv`. Required rows:

| listing | stock Ghidra | adjusted Ghidra |
| --- | --- | --- |
| `000E` | `100E` | `1000` |
| `0791` | `1791` | `2000` |
| `1771` | `2771` | `4000` |
| `2138` | `3138` | `5000` |
| `2139` | `3139` | `6000` |

## Whole-listing coverage

The two stock versions agree exactly on these counts; the two adjusted versions also agree exactly:

| measurement | 12.1.4 / 12.2 stock, auto | 12.1.4 / 12.2 stock, forced control | 12.1.4 / 12.2 adjusted, auto and forced |
| --- | ---: | ---: | ---: |
| branches in census | 8,018 | 8,018 | 8,018 |
| decoded | 7,784 | 8,016 | 8,018 |
| missing decode | 234 | 2 | 0 |
| wrong flow destinations | 173 | 181 | 0 |
| wrong flow references | 173 | 181 | 0 |
| decoded near calls | 2,219 | 2,270 | 2,270 |
| wrong near calls | 172 | 180 | 0 |
| decoded IP wraps | 53 | 59 | 59 |
| wrong IP wraps | 52 | 58 | 0 |
| project routine entries present | 705 / 726 | 705 / 726 | 726 / 726 |

[confirmed] In the forced stock tables, the 181 wrong destinations comprise 180 calls and one jump;
142 sources are in `0791` and 39 in `1771`. Fifty-eight of 59 wraps are wrong. The exception,
`0791:862A -> 045D`, is correct, so a wrap alone is not a sufficient predictor.

[confirmed] The two sources still absent after the forced stock pass are `1771:0662` and
`1771:67FF`, where they lie inside conflicting Ghidra instructions. They remain **missing decode**,
not additional wrong targets.

[confirmed] Load blocks/probes and the 726 project routine-entry tables are byte-identical between
12.1.4 and 12.2. Decoded instruction text, flows, and flow references are also identical. The raw
branch tables differ only in incidental auto-analysis function fields: stock has 17 changed
expected-target/function fields and four containing-function fields; adjusted has three changed
expected-target/function fields. These discovery differences are not destination differences and
remain outside this experiment's workaround verdict.

## Independent synthetic MZ fixtures

`fixtures/mz/` contains two independently authored programs and their expected address tables.
`fixtures/make_fixtures.py` uses only a minimal MZ writer and hand-authored 8086 instructions; it
reads no original-game input. The fixtures include unaffected controls and are suitable for owner-
approved sharing with Ghidra and REA maintainers.

| fixture | bytes | SHA-256 |
| --- | ---: | --- |
| `relative-branches/fixture.mz` | 98,384 | `303270ccb55b008762bb652d5213bf4ffe4bd40e1b87e6349ad967962802d651` |
| `segment-start/fixture.mz` | 608 | `9420af187b2d5132718be0913e383db478a7b357ce218cb408948da4241543c6` |

### Relative fixture

[confirmed] Stock 12.1.4 and 12.2 produce identical results, and their adjusted runs produce
identical results:

| source | expected stock destination | stock flow | adjusted flow | verdict |
| --- | --- | --- | --- | --- |
| ordinary `0800:0100 -> 0200` | `1800:0200` | `1800:0200` | `1000:0200` | ordinary control correct |
| crossing `0800:1000 -> 8F03` | `1800:8f03` | `1000:0f03` | `1000:8f03` | stock wrong, adjusted correct |
| wrap `0800:FFF0 -> 0013` | `1800:0013` | `2800:0013` | `1000:0013` | stock wrong, adjusted correct |

The expected wrap destination is linear `0x18013`; the observed stock destination is linear
`0x28013`. A preliminary annotation omitted the segment base from that last calculation; the unit
test caught it before the fixture was used for the final report.

### Segment fixture

[confirmed] In both stock versions, the seven-byte `0010:0000` routine remains byte-complete but is
joined to `CODE_0` (`1000:0000..1000:0106`), and `CODE_1` starts at `1010:0007`. The stock entry is
`FUN_1000_0100` with CS `1000`. The `0020` neighbor has no `CB` in its first 16 bytes and keeps its
own block and correct ordinary near-call control. The adjusted entry is `synthetic_0010_0000` in
`CODE_1`, with the aligned CS `1000`.

[confirmed] Every synthetic TSV table, including all flows, references, routine entries, load
blocks, and segment maps, is identical between 12.1.4 and 12.2 in the corresponding mode. The final
`fixture.mz` filenames satisfy the repository's blanket `*.exe` artifact guard without changing the
binary hashes, any measurement, or any private raw TSV hash. REA recognizes both `.mz` files as
`dos-mz`; see `out/rea-v1/mz-extension-control.json`.

`tests/test_e041_ghidra.py` checks the MZ lengths and relocations, instruction bytes, independent
branch arithmetic, exact stock formula results, the seven-byte trigger and unaffected control,
deterministic generation, tracked fixture identity, and the original 8,018-branch census. The wrap
formula assertion failed before its annotation was corrected and passes now.

## REA comparison

Each REA query used a new ephemeral source-immutable import with `MzLoader`, real-mode x86, default
compiler spec, load segment `0x1000`, and Ghidra default analysis. REA returns linear addresses; the
segmented listing coordinates were retained alongside them in `out/rea-v1/summary.json`.

| case | REA 7.0.0 selected instruction | plain Ghidra flow conclusion |
| --- | --- | --- |
| synthetic ordinary | `0x18100: CALL 0x1000:8200` | correct `1800:0200` flow |
| synthetic crossing | `0x19000: CALL 0x1000:0f03` | wrong `1000:0f03` flow |
| synthetic wrap | `0x27ff0: CALL 0x2000:8013` | wrong `2800:0013` flow |
| original ordinary | `0x1062b: CALL 0x1000:053d` | correct `100e:045d` flow |
| original crossing | `0x19e91: CALL 0x1000:1b70` | wrong `100e:1a90` flow |
| original wrap | `0x30f20: CALL 0x3000:87f7` | wrong `3581:2fe7` flow |

[confirmed] REA's synthetic and original segment reads, mappings, and function aliases agree with
plain Ghidra. There is no evidence here for a separate REA decoder fix. [designed] If these results
are later reported upstream, give Ghidra the decoder and MZ-loader fixtures first. For REA, discuss
retaining segmented coordinates beside linear addresses and documenting alias/mapping uncertainty;
do not present Ghidra's inherited defects as REA-specific defects.

## Source check

[derived] The installed sources support the dynamic result without replacing it:

- The complete `rel16` constructor line is byte-identical in 12.1.4 and 12.2:
  `((inst_next >> 16) << 16) | ((inst_next + simm16) & 0xFFFF)`.
- `MzLoader.adjustSegmentStarts` is byte-identical (SHA-256
  `f1b104b4aa31e27494d3e6f983d1604509c49dd0ffa295ac65c0da65934a7457` in both).
- The complete MZ loader diff changes PE/NE recognition, not that heuristic. The `ia.sinc` files
  differ elsewhere, so this is not a claim that either complete file is identical.

See `out/source-v1/source-summary.json` and `MzLoader-12.1.4-12.2-changes.json`.

## Recommendations

1. **64 KiB remapping — keep, required on 12.2.** [confirmed] Stock 12.2 retains the same wrong
   `rel16` behavior; the unchanged remap corrects all 8,018 measured flow destinations and
   references. [designed] Do not infer safety from an ordinary call or from a `verified` load image.
2. **MZ segment-start repair — keep, required on 12.2.** [confirmed] The seven bytes are present
   but assigned to the preceding block, with the wrong CS/function alias. The unchanged repair
   restores their segment and context; the neighbor remains unaffected.
3. **Canonical pipeline — no migration here.** [designed] A future migration needs its own owner
   decision, complete decompile/named-view comparison, and review of incidental function-discovery
   differences. This experiment deliberately leaves the 12.1.4 pin and evidence untouched.
4. **Upstream material — hold for owner approval.** [designed] Use only `fixtures/mz/` and the
   synthetic summaries for a minimal Ghidra reproduction. Keep original-game REA JSON and private
   Ghidra dumps local. No issue was filed by this task.

## Limitations

- The census covers relative instructions in the tracked Capstone recursive-descent listing, not
  unreachable code, computed-only paths, runtime overlays, or self-modifying code. No game execution
  was needed or performed.
- Forced disassembly is a diagnostic second phase, not part of stock auto-analysis. The two
  overlapping stock sources remain unclassified rather than being counted as correct or incorrect.
- Function seeding in `GoalSetup.java` affects discovery; the experiment does not attribute all
  discovery improvements to segment alignment. Auto-added functions outside the 726 project routines
  can differ between Ghidra versions.
- Results cover the stated Linux x64 builds, this exact unpacked input, and the authored fixtures.
  They are not a proof for other processors, loaders, JDKs, operating systems, or future releases.
- REA was queried through fresh one-shot CLI imports, not a persistent MCP session. Its wider client
  registration state was irrelevant and unchanged.

## Reproduction and evidence map

Run from the repository root with a new run ID; outputs are never intentionally overwritten:

```bash
python3 -m unittest tests.test_e041_ghidra -v

tools/heavy.sh --weight 2 ghidra-12-2-matrix -- \
  python3 experiments/E041-ghidra-12-2/run_matrix.py --run-id <new-matrix-id>

python3 experiments/E041-ghidra-12-2/fixtures/make_fixtures.py \
  --output /tmp/opencode/e041-fixtures

tools/heavy.sh --weight 2 ghidra-12-2-synthetic -- \
  python3 experiments/E041-ghidra-12-2/run_synthetic.py --run-id <new-synthetic-id>

python3 experiments/E041-ghidra-12-2/source_checks.py \
  --output experiments/E041-ghidra-12-2/out/<new-source-id>
```

- `build_inputs.py`, `inputs/`: independent original-listing census.
- `run_matrix.py`, `ghidra/E041Load.java`, `ghidra/E041Analysis.java`: isolated four-run harness.
- `run_synthetic.py`, `ghidra/E041SyntheticSetup.java`: stock/adjusted synthetic harness.
- `out/matrix-v1/`: final original-game address-only summaries, segment maps, wrong-target tables,
  exact run manifests, and private-raw SHA-256 values.
- `out/synthetic-v3/`: final synthetic matrix and exact run manifests.
- `out/rea-v1/summary.json`: sanitized REA results and hashes of the private raw responses.
- `out/source-v1/`: installed-source comparison.
- `out/guard-v1/result.json`: canonical version-guard control.

Private raw Ghidra tables/logs and original REA responses remain under the local Ghidra work area or
`/tmp/opencode/rea-e041`; their hashes are recorded in the public summaries. Superseded development
runs are preserved separately in private scratch and are not evidence for the final conclusions.
