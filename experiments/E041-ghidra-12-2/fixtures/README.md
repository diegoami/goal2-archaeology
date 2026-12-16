# Independent DOS MZ regression fixtures

These fixtures were authored for E041 from DOS MZ structure and 8086 instruction encodings. The
generator reads no original executable, listing, lookup table, or other game material. `mz/` contains
the generated binaries, expected addresses, probe definitions, and SHA-256 manifests. No proprietary
material is needed to inspect or regenerate them. The `.mz` suffix is intentional: the files are
MZ executables recognized by content, and the repository's artifact guard rejects every tracked
`*.exe` regardless of authorship.

Regenerate into a new directory:

```bash
python3 experiments/E041-ghidra-12-2/fixtures/make_fixtures.py --output /tmp/opencode/e041-fixtures
python3 -m unittest tests.test_e041_ghidra -v
```

## `relative-branches`

SHA-256: `303270ccb55b008762bb652d5213bf4ffe4bd40e1b87e6349ad967962802d651`.

The MZ entry far-calls three routines in listing segment `0800`, so a stock import reaches all three
sources without seed functions. With Ghidra's MZ load base `1000`, that listing segment is loaded at
`1800` (linear base `0x18000`). Each routine ends in a near return.

| source | independent destination | stock 12.1.4 / 12.2 flow | 64 KiB-aligned control flow |
| --- | --- | --- | --- |
| `0800:0100` | `0800:0200`, stock `1800:0200` | `1800:0200` | `1000:0200` |
| `0800:1000` | `0800:8F03`, stock `1800:8f03` | `1000:0f03` | `1000:8f03` |
| `0800:FFF0` | `0800:0013`, stock `1800:0013` | `2800:0013` | `1000:0013` |

The first case is the unaffected ordinary control. The second crosses a linear 64 KiB boundary in
Ghidra's `rel16` calculation. The third wraps 16-bit IP. Expected targets always keep CS and compute
`(IP + 3 + signed displacement) mod 65536`. Do not substitute a linear unwrapped target or infer the
flow solely from the rendered operand.

A following `1800` segment contains a near-return routine and no `CB` in its first 16 bytes; it is an
unaffected loader control. The main code block is exactly 64 KiB so the adjusted mapping does not
overlap the following aligned segment.

## `segment-start`

SHA-256: `9420af187b2d5132718be0913e383db478a7b357ce218cb408948da4241543c6`.

Listing segment `0010` starts with a hand-authored seven-byte routine ending in `CB` (`RETF`) at
offset `0006`. Stock Ghidra keeps all bytes at their original linear addresses but joins those seven
bytes to the preceding block and starts the `0010` block at `0007`. This is block/context
misattribution, not byte loss.

The `0020` neighbor has no `CB` in its first 16 bytes and remains in its own block. It also contains
an ordinary near-call control at `0020:0010 -> 0016`. Padding between declared segments is zero; the
first 16 bytes at `0010` are the probe window, not a claim that the whole MZ allocation is 16 bytes.

## Import controls

A stock import needs no Goal2 files:

```bash
"$GHIDRA_HOME/support/analyzeHeadless" <fresh-project-dir> fixture \
  -import /absolute/path/to/fixture.mz \
  -loader MzLoader -processor 'x86:LE:16:Real Mode' \
  -deleteProject -max-cpu 2
```

The expected compiler spec is `default`, the initial segment is `1000`, and analysis uses Ghidra's
defaults. Inspect blocks immediately after loading as well as post-analysis flows and references; a
missing function, a wrong flow, and intact bytes in the wrong block are different observations.

`../run_synthetic.py` automates fresh stock and generic 64 KiB-adjusted imports on both 12.1.4/JDK 21
and 12.2/JDK 25. `../ghidra/E041SyntheticSetup.java` is the generic synthetic control, not the
canonical pipeline. Each fixture directory also has `routines.tsv`, `branch-census.tsv`, and
`probes.tsv` inputs.

For a fresh REA 7.0.0 comparison, select its Ghidra provider and Ghidra 12.2/JDK 25. Example stock
queries (linear addresses are intentional):

```bash
rea instructions /absolute/path/to/relative-branches/fixture.mz 0x18100 --provider ghidra --json
rea instructions /absolute/path/to/relative-branches/fixture.mz 0x19000 --provider ghidra --json
rea instructions /absolute/path/to/relative-branches/fixture.mz 0x27ff0 --provider ghidra --json
rea inspect-native-load-image /absolute/path/to/segment-start/fixture.mz --provider ghidra --json
rea read-bytes /absolute/path/to/segment-start/fixture.mz 0x10100 --length 16 --provider ghidra --json
```

Expected REA instruction text in the three branch cases is respectively `CALL 0x1000:8200`,
`CALL 0x1000:0f03`, and `CALL 0x2000:8013`. The corresponding plain-Ghidra flows are
`1800:0200`, `1000:0f03`, and `2800:0013`. Keep linear and segmented coordinates together when
reporting aliases.

These are static-analysis fixtures. They do not emulate DOS, prove runtime behavior, or establish
how any future Ghidra/REA release will behave.
