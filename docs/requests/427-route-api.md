# Sealed round consumer seam

[designed: main,2026-11-07, within owner-authorized T123/#427 scope] This fixes the technical interface before implementation so goal2T170 can keep one round continuation in its existing engine process. It adds no player selection policy or annual-rollover support.

`play_round(state, tables, keys)` returns a `RoundStep` (a public immutable container with attributes):

| Field | Meaning |
|---|---|
| `status` | `match`, `complete`, or `deferred-rollover`. |
| `state` | Current real state/2 value, with no opcode bytes; usable through `Image.from_state`. Input state/tables are not mutated. |
| `played_fixtures` | Ordered completed fixture/result records accumulated during this round call, including across its resumes. An unfinished match is not counted. |
| `news_pages` | Ordered actual `NewsPage` captures accumulated during the call, including repeated equal-looking pages and pages overwritten later. |
| `match` | Only for `match`: an actual ordinary `Match` using the port engine with `tail=False`, not the comparison harness's `RouteMatch`. Its normal `events`, `answer`, `result` methods are the player's match interface. |
| `continuation` | Only for `match`: opaque in-process round continuation, owned by the existing engine worker. |

`resume_round(continuation, match)` accepts only that continuation's completed pending match, restores its exact returned effects and advances to the next `RoundStep`. An incomplete/foreign/repeatedly consumed match refuses before route-visible mutation. An unfinished match's continuation is in-process; this task does not claim serialization/migration of an active round. Completed states remain real state/2 values. Other observational fields may be added without changing these meanings.

`keys` follows the existing Route key-policy contract, including queued/pushed-back context. Unknown reads and unsupported pool-list operations refuse explicitly. Production never invokes the harness legal-eleven policy. The E040 comparison runner may explicitly supply T124t's original-menu policy to both arms; this is proof input, not a player-flow default.

The managed match enters at the real F1F6 far-call frame (SP3EC0/BP3EDE, callerSS), with no repeated fixture/setup/RNG changes. Its result must return the exact effects at6F1D/SP3EC8. Original route post-match updates remain route-owned and occur once. All constructor/return invariants must be checked against the actual incoming frame, not normalized away.

After final results/8757/news, cursor=count/rounds1/stage4or8 yields `deferred-rollover` BEFORE70E6. Round/stage and all final effects remain intact; a fresh call on that terminal state returns the same boundary before any new route/kit write. The guard also covers70B9's Python guest-call path, which bypasses ordinary guest hooks. Supported2→3/6→7 transitions still execute real ageing/builders.

T123's consumer document `427-route.md` explains the delivered API and proof limits. Main owns process§14's separate goal2 register/handover/issue delivery; the upstream implementer does not change the active goal2 UI checkout. Whole combined upstream milestone validation and owner-run review precede T170 adoption.

## Configure the held Match before execution (T127)

`step.match.configure_route_entry(*, captain=None, substitutions=None, ticks=False, record_draws=False, set_piece=False, live_players=False, substitution_control=False)` configures the same actual F1F6 object exactly once. Supply final choices together before the first event-iterator advancement or replay-origin capture. Creation itself retains the old defaults; failed validation consumes nothing. Exact booleans, a current managed-XI captain and detached0..255 budgets are validated before changes. No guest memory, register, fixture, setup or RNG write occurs during configuration. A deduplicated draw recorder is installed independently of existing hooks when requested. Ordinary/loaded/changed/started/already-configured targets refuse. No seed, delay, player-record, engine or tail option is accepted; no active-round serialization is supplied. Drive normal events/answers and return this exact completed object to resume_round.

## The manager menu's Play action (T130, T140, #705)

`play_action(state, tables, keys)` runs one press of the manager menu's Play action, in the original's own order, on the sealed port machine (no Unicorn): the retirement scan 000E:57E5, the finals-squad news 000E:5CF4, then, for the last manager, `play_round`'s 000E:70B9, else the next manager (000E:77C4). The branch (000E:772A-77CB) is the registered port `000E:772A` of `port/preplay.py`; 57E5, 56F3, 54F0, 544D, 50D4, 5CF4, 5AC5 and 1771:1B2E, 4CF7 are its ports (T140a-d), each proved equal to the original under Unicorn.

It returns the same `RoundStep` as `play_round`, with these statuses:

| `status` | The press |
|---|---|
| `retirements` | replaced a retiree (the retiree's 20 bytes zeroed, a fresh record in the slot, the manager's flag game + m + 0x4D set); no round, no fixture routed. The next press finds the flag set. |
| `finals_news` | showed the finals-squad page (one entry of `news_pages`) and set game + m + 0x41; no round (goal2's stage-3 cursor 1105 return: the game block and DS:7B62 change). |
| `match` | reached the managed match of the round: resume it with `resume_round`, as for `play_round`. |
| `complete`, `deferred-rollover` | played the round (the terminal guard is `play_round`'s: a state at the deferred boundary returns before anything starts). |
| `next_manager` | moved to the next manager (more than one manager only). |

`step.record` holds the original's decisions as `("action", name[, AL])` (`retirements`, `finals_news`, `play_round`, `next_manager`) and `("return", "000E:77CB")`, as the comparison harness records them. The branch keeps the original's frame (BP 0x3FF6, the calls push at SP 0x3EEC, so `play_round`'s frame and the match entry are the literal ones); the one slot of the memory the two presses do not share is the dead word at SS:3EEC below SP (the sealed press puts its entry word 000E:77CB back there). `play_round()`'s site, stack, purity, records, news capture, key policy and return contract are unchanged.
