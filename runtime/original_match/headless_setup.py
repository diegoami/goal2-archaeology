"""[designed: Goal2 Lab #14] Side-bound setup on the retained friendly match."""

from collections import Counter
from copy import deepcopy
import json

from . import screens as S
from .headless_debug import DEFENCE_BIT, VALUES, _value
from .image import PLAYER_SIZE, PLAYERS_PTR, TACTICS
from .match import (MINUTE, OWN_TACTICS, PITCH, PITCH_SIZE, PLAYER_ENERGY,
                    PLAYER_POSITION, PLAYER_STATUS, SUBTICK, TEAM_KEYS, MatchError)


# [confirmed: F010, 1771:49B8] A player with status element 7 owns the slot's mark word.
EXPLICIT_MARK = 1 << (7 - 1)


def _pairs(value, label):
    if type(value) is not list or any(type(row) is not list or len(row) != 2 or type(row[0]) is not int
                                      for row in value):
        raise ValueError(f"{label} needs [player, value] pairs")
    items = dict(value)
    if len(items) != len(value):
        raise ValueError(f"{label} player IDs must be unique")
    return items


def _words(values):
    return b"".join(word.to_bytes(2, "little") for word in values)


class HeadlessSetup:
    """One validated setup transaction per scripted side, in fixture-slot order."""

    admitted_kinds = (1,)

    def __init__(self, match, run_id, controllers, extended):
        if (type(controllers) not in (tuple, list) or len(controllers) != 2
                or any(label not in ("native", "script") for label in controllers)):
            raise ValueError("debug controllers need native/script for each fixture slot")
        if match.opts["kind"] not in self.admitted_kinds or extended:
            raise ValueError("fixture kind or squad is outside the admitted two-sided setup routes")
        self._match = match
        self._run_id = run_id
        self._fixture = tuple(match.opts[key] for key in ("index", "kind", *TEAM_KEYS))
        self._countries = self._fixture[2:]
        self._controllers = tuple(controllers)
        self._pending = [slot for slot, owner in enumerate(controllers) if owner == "script"]
        self._waiting = None
        self._failed = False
        self._applying = False
        self._receipts = {}
        self._native_changes = []
        self.captain = None
        for country in self._countries:
            match.m.watch(match._country(country) + TACTICS, 1,
                          lambda old, new, country=country: self._watch(country, old, new))

    def _retain(self):
        waiting = self._match.waiting
        if self._waiting is None and waiting["context"] == "pre_match":
            self._waiting = waiting

    def _held(self):
        return self._waiting is not None and self._match.waiting is self._waiting and not self._match.st["live"]

    def _check_answer(self):
        if self._failed:
            raise MatchError("headless debug trial failed")
        if self._held() and self._pending:
            raise MatchError("submit each scripted side's setup or hold before answering pre-match")

    def _identity(self, slot):
        return dict(run_id=self._run_id, fixture=self._fixture, phase="pre_match", decision=1,
                    revision=1, slot=slot, team=self._countries[slot])

    def view(self):
        if self._failed or not self._held():
            raise ValueError("two-sided setup requires the retained pre_match stop")
        identity = self._identity(self._pending[0]) if self._pending else None
        actions = {}
        if identity:
            fields = ["eleven", "positions", "defence_system", "own_tactics", "marking"]
            if identity["slot"] == self._match.side:
                fields.append("captain")
            actions = {"hold": {}, "configure_team": {"fields": fields}}
        return dict(identity=identity, readback=self.observe(), actions=actions, order=list(self._pending))

    def observe(self):
        match, machine = self._match, self._match.m
        teams = [self._team(slot) for slot in range(2)]
        return dict(teams=teams, minute=machine.rd(MINUTE), subtick=machine.rd(SUBTICK),
                    ticks=match.st["ticks"])

    def _mark_base(self, slot):
        return self._match.m.DS * 16 + S.MARKING + slot * 40

    def _team(self, slot):
        match, country = self._match, self._countries[slot]
        machine = match.m
        mask = machine.read(match._country(country) + TACTICS, 1)[0]
        squad = match._squad(country)
        players = []
        for index, word in enumerate(squad):
            if not word:
                continue
            position, club = (match._player(word, field) for field in (PLAYER_POSITION, 7))
            # [confirmed: 1771:3041/3088] Suitability is separate from availability.
            two_footed = match._player(word, 2) + match._player(word, 5) == 30
            foot = machine.rd(0x0E60 + 14 * machine.rd(0x0E7C + word % 3, 1) + club, 1) if club < 14 else None
            own = match._player(word, OWN_TACTICS)
            status = match._player(word, PLAYER_STATUS)
            players.append(dict(player=word, position=position, club_position=club, available=match._available(word),
                                two_footed=two_footed, foot=foot, energy=match._player(word, PLAYER_ENERGY),
                                own=[bool(own & (1 << bit)) if own & (0x10 << bit) else None for bit in range(4)],
                                marking=machine.word_at(self._mark_base(slot) + 2 * index)
                                if status & EXPLICIT_MARK else None))
        posts = []
        if match.st["live"]:
            base = machine.rd(0x0668 + slot, 1)  # [confirmed: 0791:419C] first pitch slot minus one.
            for i in range(base + 1, base + 12):
                address = machine.DS * 16 + PITCH + PITCH_SIZE * i
                posts.append([machine.word_at(address + 0xD), *machine.read(address + 9, 2)])
        return dict(slot=slot, team=country, controller=self._controllers[slot], managed=slot == match.side,
                    tactics=mask, defence_system=_value(mask), eleven=squad[:11], bench=squad[11:],
                    players=players, posts=posts, pool=match._pool() if slot == match.side else [],
                    substitutions_left=machine.rd(S.SUBS_LEFT + slot, 1))

    @property
    def native_changes(self):
        return deepcopy(self._native_changes)

    def _watch(self, country, old, new):
        if self._applying or old == new:
            return
        match, machine = self._match, self._match.m
        phase = "post_match" if match.st["full_time"] else "play" if match.st["live"] else "pre_match"
        self._native_changes.append(dict(phase=phase, minute=machine.rd(MINUTE), subtick=machine.rd(SUBTICK),
                                         country=country, before=old[0], after=new[0],
                                         writer=machine.pc() - machine.load * 16))

    def submit(self, *, run_id, fixture, phase, decision, revision, slot, team, action_id, action, setup=None):
        identity = dict(run_id=run_id, fixture=fixture, phase=phase, decision=decision,
                        revision=revision, slot=slot, team=team)
        if (any(type(n) is not int for n in (decision, revision, slot, team)) or type(fixture) is not tuple
                or any(type(n) is not int for n in fixture) or type(action_id) is not str or not action_id.strip()):
            raise ValueError("invalid setup command identity")
        command = dict(identity, action_id=action_id, action=action, setup=deepcopy(setup))
        try:
            encoded = json.dumps(command, sort_keys=True, allow_nan=False, separators=(",", ":"))
        except (TypeError, ValueError) as exc:
            raise ValueError("setup command must be JSON serializable") from exc
        if self._failed:
            raise MatchError("headless debug trial failed")
        if action_id in self._receipts:
            earlier, prior = self._receipts[action_id]
            if encoded != earlier:
                raise ValueError("setup action ID already used with a different payload")
            return deepcopy(prior)
        if not self._held() or not self._pending or identity != self._identity(self._pending[0]):
            raise ValueError("setup command does not belong to the next scripted side and revision")
        before = self.observe()
        if action == "hold" and setup is None:
            writes, captain = [], None
        elif action == "configure_team" and type(setup) is dict and setup:
            writes, captain = self._plan(slot, setup, before["teams"])
        else:
            raise ValueError("use hold without a setup or configure_team with desired setup fields")
        self._failed = self._applying = True
        try:
            for address, raw in writes:
                self._match._declare("headless setup: country " + str(team), address, raw)
            if captain is not None:
                self.captain = captain
            after = self.observe()
            if after["teams"][1 - slot] != before["teams"][1 - slot]:
                raise MatchError("setup changed the other side")
            if setup is not None and "eleven" in setup:
                current = after["teams"][slot]
                if current["eleven"] != setup["eleven"]:
                    raise MatchError("setup eleven readback differs from the declared input")
                # The event ledger starts live substitution comparisons from this declared XI.
                self._match.st["squads"][slot] = current["eleven"] + current["bench"]
            self._pending.pop(0)
            receipt = dict(command=command, status="held" if action == "hold" else "applied",
                           before=before, after=after, revision=2)
            self._receipts[action_id] = encoded, receipt
            self._failed = False
            return deepcopy(receipt)
        finally:
            self._applying = False

    def _plan(self, slot, setup, teams):
        if setup.keys() - {"eleven", "positions", "defence_system", "own_tactics", "marking", "captain"}:
            raise ValueError("unknown or unsupported pre-match setup field")
        match = self._match
        mine, other = teams[slot], teams[1 - slot]
        squad = mine["eleven"] + mine["bench"]
        players = {row["player"]: row for row in mine["players"]}
        if len(players) != sum(bool(w) for w in squad):
            raise ValueError("native squad contains duplicate player IDs")
        eleven = setup.get("eleven", mine["eleven"])
        if (type(eleven) is not list or len(eleven) != 11 or any(type(w) is not int or w not in players for w in eleven)
                or len(set(eleven)) != 11 or any(not players[w]["available"] for w in eleven)):
            raise ValueError("eleven needs 11 distinct available players from the current squad")
        positions = _pairs(setup.get("positions", []), "positions")
        if any(w not in players or type(pos) is not int or not 0 <= pos <= 13 for w, pos in positions.items()):
            raise ValueError("positions need registered players and codes 0..13")
        formation = Counter(positions.get(w, players[w]["position"]) for w in eleven)
        if formation[0] != 1 or any(not 1 <= pos <= 13 or count > 3 for pos, count in formation.items() if pos):
            raise ValueError("eleven requires one keeper and at most three of each outfield position")
        captain = setup.get("captain")
        if "captain" in setup and (slot != match.side or type(captain) is not int or captain not in eleven):
            raise ValueError("captain requires an available starter on the side with the native captain prompt")
        # [confirmed: 0791:ED8A/F092] The guest rebinds pitch players and posts on Play.
        new_squad = eleven + [w for w in squad if w not in eleven]
        mask = mine["tactics"]
        if "defence_system" in setup:
            value = setup["defence_system"]
            if type(value) is not str or value not in VALUES:
                raise ValueError("defence_system needs half_pitch or full_pitch")
            mask = (mask & ~DEFENCE_BIT) | (DEFENCE_BIT if VALUES[value] else 0)
        writes = [(match._country(mine["team"]), _words(new_squad)),
                  (match._country(mine["team"]) + TACTICS, [mask])]
        base = match.m.far(PLAYERS_PTR)
        for w, pos in positions.items():
            writes.append((base + PLAYER_SIZE * w + PLAYER_POSITION, [pos]))
        for w, values in _pairs(setup.get("own_tactics", []), "own_tactics").items():
            if (w not in players or type(values) is not list or len(values) != 4
                    or any(v is not None and type(v) is not bool for v in values)):
                raise ValueError("own_tactics needs four boolean or null values for each registered player")
            # [confirmed: 1771:4B61/F010] The high bits record overrides, low bits record values.
            bits = sum(((0x10 | int(v)) << bit) if v is not None else (mask & (1 << bit))
                       for bit, v in enumerate(values))
            writes.append((base + PLAYER_SIZE * w + OWN_TACTICS, [bits]))
        writes.extend(self._mark_plan(slot, setup, mine, other, new_squad, players, positions))
        return writes, captain

    def _mark_plan(self, slot, setup, mine, other, squad, players, positions):
        requested = _pairs(setup.get("marking", []), "marking")
        # [confirmed: 0791:2218] The slot-bound mark follows its player during native sorting.
        current = mine["eleven"] + mine["bench"]
        if current == squad and not requested and not positions:
            return []
        opponent_targets = {row["player"] for row in other["players"] if row["available"]
                            and row["position"] >= 2 and row["player"] in other["eleven"]}
        projected_targets = {w for w in squad[:11] if positions.get(w, players[w]["position"]) >= 2}
        if any(row["marking"] and row["marking"] not in projected_targets for row in other["players"]):
            raise ValueError("setup would withdraw a target of an existing opposing mark")
        if any(w not in players or not players[w]["available"] or positions.get(w, players[w]["position"]) < 2
               or (target is not None and (type(target) is not int or target not in opponent_targets | {0}))
               for w, target in requested.items()):
            raise ValueError("marking needs an available outfielder and an eligible opponent, zero, or null")
        match = self._match
        base = match.m.far(PLAYERS_PTR)
        updated = {w: requested.get(w, players[w]["marking"]) for w in players}
        if any(mark is not None and positions.get(w, players[w]["position"]) < 2 for w, mark in updated.items()):
            raise ValueError("clear a player's explicit mark before moving to a keeper or sweeper role")
        writes = [(self._mark_base(slot), _words(updated.get(w) or 0 for w in squad))]
        for w, mark in requested.items():
            status = match._player(w, PLAYER_STATUS)
            new = (status & ~EXPLICIT_MARK) if mark is None else status | EXPLICIT_MARK
            writes.append((base + PLAYER_SIZE * w + PLAYER_STATUS, [new]))
        return writes
