"""One local, disposable opponent intervention at a retained Goal2 pre-match stop."""

from copy import deepcopy

from .image import TACTICS
from .match import MINUTE, SUBTICK, TEAM_KEYS, MatchError


TACTIC = "defence_system"
# [F026, Lab #2] Element 5 is team-only. The live country byte uses bit e-1;
# 1771:3431 derives player instructions from player fields, independent of this bit.
DEFENCE_BIT = 1 << (5 - 1)
VALUES = {"half_pitch": False, "full_pitch": True}


def _value(mask):
    return "full_pitch" if mask & DEFENCE_BIT else "half_pitch"


class HeadlessDebug:
    """Capability returned by Match.headless_debug after opt-in at route entry."""

    def __init__(self, match, run_id):
        self._match = match
        self._run_id = run_id
        self._fixture = tuple(match.opts[key] for key in ("index", "kind", *TEAM_KEYS))
        self._countries = self._fixture[2:]
        self._slot = 1 - match.side
        self._team = self._countries[self._slot]
        self._address = match._country(self._team) + TACTICS
        self._waiting = None
        self._revision = 0
        self._command = None
        self._receipt = None
        self._failed = False
        self._native_changes = []
        match.m.watch(self._address, 1, self._watch)

    def _retain(self):
        if self._waiting is None and self._match.waiting["context"] == "pre_match":
            self._waiting = self._match.waiting
            self._revision = 1

    def _held(self):
        return (self._waiting is not None and self._match.waiting is self._waiting
                and self._waiting["context"] == "pre_match"
                and self._match.st["menu_context"] == "pre_match"
                and not self._match.st["live"])

    def _check_answer(self):
        if self._failed:
            raise MatchError("headless debug trial failed")
        if self._held() and self._receipt is None:
            raise MatchError("submit a headless debug action before answering pre-match")

    def _identity(self):
        return dict(run_id=self._run_id, fixture=self._fixture, phase="pre_match",
                    decision=1, revision=self._revision, slot=self._slot, team=self._team)

    def view(self):
        """Return the held command identity, controller assignment and supported values."""
        if self._failed or not self._held():
            raise ValueError("headless debug requires the retained pre_match stop")
        return {"identity": self._identity(), "readback": self.observe(),
                "actions": {} if self._receipt is not None else {
                    "hold": {}, "set_team_tactic": {TACTIC: tuple(VALUES)},
                }}

    def observe(self):
        """Read both live tactic bytes and lineups without running the engine."""
        match, machine = self._match, self._match.m
        teams = []
        for slot, team in enumerate(self._countries):
            mask = machine.read(match._country(team) + TACTICS, 1)[0]
            teams.append(dict(slot=slot, team=team, tactics=mask, defence_system=_value(mask),
                              controller="managed" if slot == match.side else "cpu",
                              eleven=match._squad(team)[:11]))
        return dict(teams=teams, minute=machine.rd(MINUTE), subtick=machine.rd(SUBTICK),
                    ticks=match.st["ticks"])

    @property
    def native_changes(self):
        """Every subsequent native change to the targeted bit, in engine write order."""
        return deepcopy(self._native_changes)

    def _watch(self, old, new):
        if self._receipt is None or _value(old[0]) == _value(new[0]):
            return
        match, machine = self._match, self._match.m
        phase = "post_match" if match.st["full_time"] else "play" if match.st["live"] else "pre_match"
        self._native_changes.append(dict(
            phase=phase, minute=machine.rd(MINUTE), subtick=machine.rd(SUBTICK),
            country=self._team, before=_value(old[0]), after=_value(new[0]),
            writer=machine.pc() - machine.load * 16,
        ))

    def submit(self, *, run_id, fixture, phase, decision, revision, slot, team, action_id,
               action, tactic=None, value=None):
        """Apply one action and keep the stop held. An exact retry returns the original receipt."""
        if (type(run_id) is not str or type(fixture) is not tuple
                or any(type(n) is not int for n in fixture)
                or type(phase) is not str or type(decision) is not int or type(revision) is not int
                or type(slot) is not int or type(team) is not int
                or type(action_id) is not str or not action_id.strip() or type(action) is not str
                or (tactic is not None and type(tactic) is not str)
                or (value is not None and type(value) is not str)):
            raise ValueError("invalid headless debug command")
        identity = dict(run_id=run_id, fixture=fixture, phase=phase, decision=decision,
                        revision=revision, slot=slot, team=team)
        command = dict(identity, action_id=action_id, action=action, tactic=tactic, value=value)
        if self._failed:
            raise MatchError("headless debug trial failed")
        if self._command is not None and action_id == self._command["action_id"]:
            if command != self._command:
                raise ValueError("headless debug action ID already used with a different payload")
            return deepcopy(self._receipt)
        if phase != "pre_match" or not self._held():
            raise ValueError("headless debug requires the retained pre_match stop")
        if run_id != self._run_id or fixture != self._fixture or decision != 1:
            raise ValueError("headless debug command names a different run, fixture or decision")
        if (slot, team) != (self._slot, self._team):
            raise ValueError("headless debug command must target the opponent slot and country")
        if revision != self._revision or self._receipt is not None:
            raise ValueError("stale or consumed headless debug revision")
        if action == "hold":
            if tactic is not None or value is not None:
                raise ValueError("hold takes no tactic or value")
        elif action == "set_team_tactic":
            if tactic != TACTIC or value not in VALUES:
                raise ValueError("only defence_system with half_pitch or full_pitch is supported")
        else:
            raise ValueError("unsupported headless debug action")

        # Fail closed if applying or reading back the real engine byte fails.
        # The harness can replay from its unchanged original fixture input.
        self._failed = True
        before = self.observe()
        old = before["teams"][slot]["tactics"]
        new = old
        if action == "set_team_tactic":
            new = (old & ~DEFENCE_BIT) | (DEFENCE_BIT if VALUES[value] else 0)
            self._match._declare("headless debug: opponent defence system", self._address, [new])
        after = self.observe()
        if after["teams"][slot]["tactics"] != new:
            raise MatchError("headless debug defence-system readback disagrees with the command")
        self._revision += 1
        self._command = command
        self._receipt = dict(command=command, status="held" if action == "hold" else "applied",
                             applications=int(old != new), before=before, after=after,
                             revision=self._revision)
        self._failed = False
        return deepcopy(self._receipt)
