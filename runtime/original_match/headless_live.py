"""[designed: Goal2 Lab #15] Side-owned commands at the actual retained stops."""

from collections import Counter
from copy import deepcopy
import json

from . import screens as S
from .headless_debug import DEFENCE_BIT, VALUES
from .headless_setup import HeadlessSetup, _pairs
from .headless_opponent import BENCH, STOPS, OpponentChoices
from .image import PLAYER_SIZE, PLAYERS_PTR, TACTICS
from .machine import REGS
from .match import KEY, OWN_TACTICS, PLAYER_POSITION, PLAYER_STATUS, SENT_OFF, SUBSTITUTED_OFF, MatchError


TACTIC_STOPS = ("half_time", "pause", "substitution", "extra_time")
SHARED_EXCHANGE_STOPS = ("half_time", "extra_time")
MANAGED_STOPS = ("substitution_opportunity", "set_piece", "shootout_order")


class HeadlessLive(HeadlessSetup):
    """Keep side authority separate from the manager whose native menu is open."""

    admitted_kinds = (1, 200)

    def __init__(self, match, run_id, controllers, extended):
        super().__init__(match, run_id, controllers, extended)
        self._number = 1
        self._live_stop = None
        self._live_pending = []
        self._live_receipts = {}
        self._fixed = {}
        self._fixed_log = []
        self._choice = {}
        self._advancing = False
        self._bench_pick = None
        self._opponent_choices = None
        self._opponent_choices_enabled = False
        match.m.at("0791:C909", self._pick_incoming)

    def enable_opponent_choices(self):
        """Opt into the additional port choice sites before entering the fixture."""
        if not self._match.st["fresh"] or self._opponent_choices_enabled:
            raise ValueError("opposing choices must be enabled once before starting the match")
        self._opponent_choices_enabled = True
        if self._controllers[1 - self._match.side] == "script":
            self._opponent_choices = OpponentChoices(self)

    @property
    def opponent_choices(self):
        return deepcopy(self._opponent_choices.answers) if self._opponent_choices else []

    def _plan(self, slot, setup, teams):
        writes, captain = super()._plan(slot, setup, teams)
        opposing = self._opponent_choices
        if opposing and slot == opposing.slot and "eleven" in setup:
            if opposing.selected_captain is not None and opposing.selected_captain not in setup["eleven"]:
                raise ValueError("the selected opposing captain must remain in the starting eleven")
        return writes, captain

    def _retain(self):
        super()._retain()
        waiting = self._match.waiting
        phase = waiting["context"]
        if phase not in TACTIC_STOPS + MANAGED_STOPS + STOPS or self._live_stop is waiting:
            return
        self._number += 1
        self._live_stop = waiting
        self._choice = {}
        if phase in STOPS:
            self._live_pending = [waiting["choice_slot"]]
        else:
            self._live_pending = [
                slot for slot, owner in enumerate(self._controllers)
                if owner == "script" and (phase in TACTIC_STOPS or slot == self._match.side)
            ]
        for slot, profile in sorted(self._fixed.items()):
            self._apply_fixed(slot, profile)

    def _check_answer(self):
        super()._check_answer()
        if self._at_live_stop() and not self._advancing:
            raise MatchError("complete the side commands and explicitly advance the live debug stop")

    def _at_live_stop(self):
        return self._live_stop is not None and self._match.waiting is self._live_stop

    def _live_identity(self, slot):
        return dict(run_id=self._run_id, fixture=self._fixture, phase=self._live_stop["context"],
                    decision=self._number, revision=1, slot=slot, team=self._countries[slot])

    def _team(self, slot):
        team = super()._team(slot)
        for player in team["players"]:
            status = self._match._player(player["player"], PLAYER_STATUS)
            player.update(dismissed=bool(status & SENT_OFF), withdrawn=bool(status & SUBSTITUTED_OFF))
        return team

    def live_view(self):
        if self._failed or not self._at_live_stop():
            raise ValueError("no live debug stop is waiting")
        phase = self._live_stop["context"]
        result = dict(phase=phase, decision=self._number, order=list(self._live_pending),
                      identity=None, actions={}, minute=self._match.st["minute"])
        if self._live_pending:
            slot = self._live_pending[0]
            teams = self.observe()["teams"]
            other = teams[1 - slot]
            # The policy projection does not include the opponent's tactics, bench or pool.
            team = dict(teams[slot])
            team.pop("pool")
            result.update(identity=self._live_identity(slot), team=team,
                          opponent=dict(team=other["team"], eleven=other["eleven"], posts=other["posts"]),
                          actions=self._actions(slot, phase, team))
        return result

    def _actions(self, slot, phase, team):
        managed = slot == self._match.side
        actions = {"hold": {}}
        if phase in TACTIC_STOPS:
            actions["edit"] = {"fields": ["defence_system", "own_tactics", "marking"]}
            actions["fixed_defence_system"] = {"stops": list(TACTIC_STOPS)}
            if (phase in SHARED_EXCHANGE_STOPS or managed and phase == "substitution"
                    and self._live_stop.get("substitutions_now")) and team["substitutions_left"]:
                actions["exchange"] = {}
            if phase == "pause" and managed and not self._live_stop.get("substitutions_now"):
                actions.update(request_substitution={"pending": self._live_stop["request_substitution"]},
                               position={})
        opposing = self._opponent_choices
        if opposing is not None and slot == opposing.slot:
            if phase == "pause":
                actions.update(opponent_request_substitution={"pending": opposing.requested}, opponent_position={})
            elif phase in STOPS:
                actions.update(opposing.actions(phase))
        if phase == "substitution_opportunity":
            actions["offer"] = {"keeper_unavailable": self._live_stop["keeper_unavailable"],
                                "values": ["accept", "dismiss", "timeout"]}
        if phase in ("set_piece", "shootout_order"):
            actions[phase] = {"available": self._live_stop["available"]}
        return actions

    def submit_live(self, *, run_id, fixture, phase, decision, revision, slot, team, action_id, action, value=None):
        identity = dict(run_id=run_id, fixture=fixture, phase=phase, decision=decision, revision=revision,
                        slot=slot, team=team)
        if (type(fixture) is not tuple or any(type(n) is not int for n in fixture)
                or any(type(n) is not int for n in (decision, revision, slot, team))
                or type(action_id) is not str or not action_id.strip() or type(action) is not str):
            raise ValueError("invalid live command identity")
        command = dict(identity, action_id=action_id, action=action, value=deepcopy(value))
        encoded = json.dumps(command, sort_keys=True, allow_nan=False)
        if self._failed:
            raise MatchError("headless debug trial failed")
        if action_id in self._live_receipts:
            earlier, receipt = self._live_receipts[action_id]
            if encoded != earlier:
                raise ValueError("live action ID already used with a different payload")
            return deepcopy(receipt)
        if (not self._at_live_stop() or not self._live_pending
                or identity != self._live_identity(self._live_pending[0])):
            raise ValueError("live command does not belong to the next scripted side and revision")
        before = self.observe()
        mine, other = before["teams"][slot], before["teams"][1 - slot]
        if action not in self._actions(slot, phase, mine):
            raise ValueError("action is unavailable at this side's live stop")
        if action == "hold" and value is not None:
            raise ValueError("hold takes no value")
        writes = self._edit_plan(slot, mine, other, value) if action == "edit" else []
        exchange = self._exchange_plan(mine, value) if action == "exchange" else None
        positions = self._position_plan(mine, value) if action in ("position", "opponent_position") else {}
        choice = self._choice_plan(action, value, mine)
        profile = self._fixed_plan(value) if action == "fixed_defence_system" else None
        self._failed = self._applying = True
        try:
            for address, raw in writes:
                self._match._declare("headless live: country " + str(team), address, raw)
            if exchange:
                self._exchange(slot, *exchange)
            if action == "opponent_position":
                self._opponent_positions(positions)
            if profile:
                self._fixed[slot] = profile
                self._apply_fixed(slot, profile)
            after = self.observe()
            if other != after["teams"][1 - slot]:
                raise MatchError("live action changed the other side")
            if exchange:
                self._check_exchange(slot, mine, after["teams"][slot], value)
                self._match._flush()
            self._choice.update(choice)
            if phase == BENCH and exchange:
                self._choice["opponent_choice"] = list(value)
            self._live_pending.pop(0)
            receipt = dict(command=command, status="queued" if choice else "held" if action == "hold" else "applied",
                           before=mine, after=after["teams"][slot], ticks=after["ticks"])
            self._live_receipts[action_id] = encoded, receipt
            self._failed = False
            return deepcopy(receipt)
        finally:
            self._applying = False

    @property
    def fixed_applications(self):
        return deepcopy(self._fixed_log)

    def _fixed_plan(self, value):
        if type(value) is not dict or set(value) != {"value", "minutes", "stops"}:
            raise ValueError("fixed defence requires a value, inclusive minute window and eligible stops")
        defence, minutes, stops = value["value"], value["minutes"], value["stops"]
        if (type(defence) is not str or defence not in VALUES or type(minutes) is not list
                or len(minutes) != 2 or any(type(n) is not int for n in minutes)
                or not 0 <= minutes[0] <= minutes[1] <= 127 or type(stops) is not list or not stops
                or any(type(phase) is not str or phase not in TACTIC_STOPS for phase in stops)
                or len(set(stops)) != len(stops)):
            raise ValueError("invalid fixed defence profile")
        return deepcopy(value)

    def _apply_fixed(self, slot, profile):
        phase = self._live_stop["context"]
        minute = self._match.st["minute"]
        if phase not in profile["stops"] or not profile["minutes"][0] <= minute <= profile["minutes"][1]:
            return
        before = self._team(slot)
        address = self._match._country(before["team"]) + TACTICS
        requested = profile["value"]
        expected = (before["tactics"] & ~DEFENCE_BIT) | (DEFENCE_BIT if VALUES[requested] else 0)
        applying = self._applying
        self._applying = True
        try:
            if expected != before["tactics"]:
                self._match._declare("fixed debug defence: country " + str(before["team"]), address, [expected])
        finally:
            self._applying = applying
        effective = self._team(slot)["defence_system"]
        if effective != requested:
            self._failed = True
            raise MatchError("fixed defence readback differs from the declared profile")
        self._fixed_log.append(dict(slot=slot, team=before["team"], phase=phase, minute=minute,
                                    ticks=self._match.st["ticks"], window=profile["minutes"],
                                    before=before["defence_system"], effective=effective))

    def _edit_plan(self, slot, mine, other, fields):
        if type(fields) is not dict or not fields or fields.keys() - {"defence_system", "own_tactics", "marking"}:
            raise ValueError("use a nonempty edit with supported tactics fields")
        match = self._match
        base = match.m.far(PLAYERS_PTR)
        players = {row["player"]: row for row in mine["players"]}
        mask = mine["tactics"]
        writes = []
        if "defence_system" in fields:
            target = fields["defence_system"]
            if type(target) is not str or target not in VALUES:
                raise ValueError("invalid defence system")
            mask = (mask & ~DEFENCE_BIT) | (DEFENCE_BIT if target == "full_pitch" else 0)
            writes.append((match._country(mine["team"]) + TACTICS, [mask]))
        for word, values in _pairs(fields.get("own_tactics", []), "own_tactics").items():
            if (word not in players or not players[word]["available"] or type(values) is not list
                    or len(values) != 4 or any(v is not None and type(v) is not bool for v in values)):
                raise ValueError("own_tactics requires an eligible player and four boolean or null values")
            bits = sum(((0x10 | int(v)) << bit) if v is not None else (mask & (1 << bit))
                       for bit, v in enumerate(values))
            writes.append((base + PLAYER_SIZE * word + OWN_TACTICS, [bits]))
        writes.extend(self._mark_plan(slot, fields, mine, other, mine["eleven"] + mine["bench"], players, {}))
        return writes

    def _choice_plan(self, action, value, mine):
        if action in STOPS and action != BENCH:
            return self._opponent_choices.select(action, value)
        if action == "opponent_request_substitution":
            if type(value) is not bool or value and not mine["substitutions_left"]:
                raise ValueError("an opposing request takes a boolean and needs allowance when enabled")
            return {"opponent_request_substitution": value}
        if action == "offer":
            if type(value) is not str or value not in ("accept", "dismiss", "timeout"):
                raise ValueError("an offer takes accept, dismiss or timeout")
            return {"opportunity": value}
        if action == "request_substitution":
            if type(value) is not bool or value and not mine["substitutions_left"]:
                raise ValueError("a substitution request takes a boolean and needs allowance when enabled")
            return dict(request_substitution=value, edit_only=True)
        if action == "position":
            return dict(positions=dict(value), edit_only=True)
        if action == "set_piece":
            if type(value) is not int or value not in self._live_stop["available"]:
                raise ValueError("taker must be available")
            return {"taker": value}
        if action == "shootout_order":
            if (type(value) is not list or any(type(w) is not int or w not in self._live_stop["available"]
                                               for w in value) or len(set(value)) != len(value)):
                raise ValueError("shootout order takes distinct available words")
            return {"shootout_order": value}
        return {}

    def _position_plan(self, mine, value):
        change = _pairs(value, "position")
        if not change or any(w not in mine["eleven"] + mine["bench"] or not w
                             or type(pos) is not int or not 1 <= pos <= 13 for w, pos in change.items()):
            raise ValueError("position takes word/role pairs for registered outfield players")
        players = {row["player"]: row for row in mine["players"]}
        if any(not players[w]["available"] or not players[w]["position"] for w in change):
            raise ValueError("position takes available outfield players")
        projected = Counter(change.get(w, players[w]["position"]) for w in mine["eleven"])
        if any(count > 3 for role, count in projected.items() if role):
            raise ValueError("position would exceed the original formation limit")
        return change

    def _exchange_plan(self, team, value):
        if (type(value) is not list or len(value) != 2 or any(type(w) is not int or not w for w in value)
                or value[0] not in team["eleven"] or value[1] not in team["bench"]):
            raise ValueError("exchange takes an outgoing starter and an incoming bench player")
        out, incoming = value
        players = {row["player"]: row for row in team["players"]}
        outgoing = players[out]
        replacement = players[incoming]
        if (outgoing["dismissed"] or outgoing["withdrawn"] or not replacement["available"]
                or bool(outgoing["position"]) != bool(replacement["position"])):
            raise ValueError("exchange requires an occupied slot and an eligible player with suitable keeper status")
        if out not in {post[0] for post in team["posts"]}:
            raise ValueError("outgoing player no longer occupies a pitch slot")
        return team["eleven"].index(out), team["bench"].index(incoming) + 12

    def _pick_incoming(self, replay):
        if self._bench_pick is not None:
            self._match.m.set_reg("ax", self._bench_pick)

    def _exchange(self, slot, out_index, pick):
        # [confirmed: 0791:C88D, C909, C5DC] Supply a validated bench choice at
        # AAE8's return. The original applies the pitch exchange and counts it.
        match = self._match
        m = match.m
        seg, offset = divmod(match._country(self._countries[slot]), 16)
        absolute_slot = m.rd(0x0668 + slot, 1) + out_index + 1
        self._bench_pick = pick
        try:
            self._call_stopped("0791:C88D", [0, slot, absolute_slot, offset, seg])
        finally:
            self._bench_pick = None

    def _opponent_positions(self, positions):
        # [confirmed: 1771:4952] R cycles the argument player's role through
        # 4925. The same edit sets the native rebuild flag and updates marks.
        match = self._match
        machine = match.m
        key = machine.DS * 16 + KEY
        saved_key = machine.read(key, 1)
        try:
            for word, desired in positions.items():
                current = match._player(word, PLAYER_POSITION)
                for _ in range((desired - current) % S.N_POSITIONS):
                    match._declare("headless opposing position key", key, b"R")
                    self._call_stopped("1771:4952", [word], far=True)
                if match._player(word, PLAYER_POSITION) != desired:
                    raise MatchError("opposing role readback differs from the accepted position")
        finally:
            match._declare("restore held key after opposing position", key, saved_key)

    def _call_stopped(self, address, args, *, far=False):
        match = self._match
        m = match.m
        regs = {reg: m.reg(reg) for reg in REGS}
        depth = len(m.frames)
        resume = m.no_replay_at, m._resume_lin, m.stop_reason
        sentinel = "0791:FFFE"
        segment, ip = (int(value, 16) for value in address.split(":"))
        words = [0xFFFE, m.seg(0x0791), *args] if far else [0xFFFE, *args]
        sp = (m.reg("sp") - 2 * len(words)) & 0xFFFF
        stack = m.reg("ss") * 16 + sp
        saved = m.read(stack, 2 * len(words))
        try:
            for i, word in enumerate(words):
                m.write(stack + i * 2, word.to_bytes(2, "little"))
            m.set_reg("sp", sp)
            m.set_reg("cs", m.seg(segment))
            m.set_reg("ip", ip)
            if m.run(m.lin(sentinel), timeout_s=match.timeout_s, fresh=True) or len(m.frames) != depth:
                raise MatchError("native operation did not return to the held stop")
        finally:
            m.write(stack, saved)
            for reg, word in regs.items():
                m.set_reg(reg, word)
            m.no_replay_at, m._resume_lin, m.stop_reason = resume

    def _check_exchange(self, slot, before, after, value):
        out, incoming = value
        expected = set(before["eleven"]) - {out} | {incoming}
        if (set(after["eleven"]) != expected or incoming not in {post[0] for post in after["posts"]}
                or out not in after["bench"] or after["substitutions_left"] != before["substitutions_left"] - 1
                or not any(row["player"] == out and row["withdrawn"] for row in after["players"])):
            raise MatchError(f"side {slot} substitution readback differs from the accepted exchange")

    def advance_live(self, decision, *, native_answer=None):
        """[designed: Goal2 Lab #7] Continue a retained stop with its native manager's answer."""
        if (self._failed or not self._at_live_stop() or type(decision) is not int
                or decision != self._number or self._live_pending):
            raise ValueError("advance requires the current live decision with all side inputs accepted")
        choice = dict(self._choice)
        opposing = self._opponent_choices
        phase = self._live_stop["context"]
        if native_answer is not None and (type(native_answer) is not dict or phase in STOPS
                                          or self._controllers[self._match.side] != "native"):
            raise ValueError("a native answer requires the native manager's held stop")
        if phase in STOPS:
            opposing.finish(choice)
            return
        request = choice.pop("opponent_request_substitution", None)
        if native_answer is not None:
            if choice:
                raise ValueError("a scripted choice cannot replace the native manager's answer")
            choice = native_answer
        elif not choice and phase == "substitution_opportunity":
            choice = {"opportunity": "timeout"}
        self._advancing = True
        try:
            self._match.answer(**choice)
            if request is not None:
                opposing.requested = request
        finally:
            self._advancing = False
