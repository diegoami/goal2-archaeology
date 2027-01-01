"""[designed: #769] Local choices at the original computer side's call sites."""

from copy import deepcopy

from . import screens as S
from .match import MINUTE, PITCH, PITCH_SIZE, MatchError


CAPTAIN = "opponent_captain"
TAKER = "opponent_set_piece"
ORDER = "opponent_shootout_order"
BENCH = "opponent_substitution"
STOPS = (CAPTAIN, TAKER, ORDER, BENCH)


class OpponentChoices:
    """Supply only an eligible choice where the port already selects for this side."""

    def __init__(self, debug):
        self.debug = debug
        self.match = debug._match
        self.slot = 1 - self.match.side
        self.country = debug._countries[self.slot]
        self.requested = False
        self.stop = None
        self.answers = []
        self._initial_captain_answered = False
        self.selected_captain = None
        machine = self.match.m
        machine.at("0791:213D", self._captain)
        machine.at("0791:F098", self._kickoff_captain)
        machine.at("0791:6DA4", self._taker)
        machine.at("0791:6DAE", self._taker_readback)
        machine.at("0791:A189", self._order)
        machine.at("0791:8082", self._stoppage)

    def actions(self, phase):
        if phase in (CAPTAIN, TAKER, ORDER):
            return {phase: {"available": self.stop["available"], "default": self.stop["default"]}}
        if phase == BENCH:
            return {"exchange": {}}
        return {}

    def select(self, action, value):
        if action in (CAPTAIN, TAKER):
            if type(value) is not int or value not in self.stop["available"]:
                raise ValueError("the opposing choice needs an eligible player")
        elif action == ORDER:
            if (type(value) is not list or not value or any(type(w) is not int or w not in self.stop["available"]
                                                           for w in value) or len(set(value)) != len(value)):
                raise ValueError("the opposing shootout order needs distinct eligible players")
        return {"opponent_choice": deepcopy(value)}

    def finish(self, choice):
        self.stop.update(ready=True, value=choice.get("opponent_choice"))
        self.match.st["waiting"] = None

    def _active(self):
        debug, match = self.debug, self.match
        return not debug._applying and not match.st["full_time"] and debug._waiting is not None

    def _frame_byte(self, offset):
        machine = self.match.m
        return machine.frame_word(machine.reg("bp"), offset) & 255

    def _hold(self, phase, **data):
        # A stopped return is visited again before the native caller resumes.
        # Keep the choice on this frame and let the existing caller consume it.
        if self.stop is None:
            self.stop = dict(phase=phase, ready=False, **data)
            self.match._decide(phase, choice_slot=self.slot, **data)
            return None
        if self.stop["phase"] != phase or not self.stop["ready"]:
            raise MatchError("opposing choice did not resume at its retained site")
        answer, self.stop = self.stop, None
        return answer

    def _available(self):
        return [w for w in self.match._squad(self.country)[:11] if w and self.match._available(w)]

    def _choice_log(self, phase, answer, after):
        result = dict(phase=phase, slot=self.slot, team=self.country, minute=self.match.st["minute"],
                      default=answer["default"], submitted=answer["value"], effective=after)
        if "role" in answer:
            result["role"] = answer["role"]
        self.answers.append(result)

    def _captain(self, replay):
        # [confirmed: 0791:20E3/213D] The CPU pick in AX is about to be written
        # at 214A and used for the side's leadership contribution at 21FC.
        machine = self.match.m
        if (self.debug._applying or self.match.st["live"] or self.match.st["full_time"]
                or self._frame_byte(-1) != self.slot or machine.rd(MINUTE) != 0):
            return
        available = self._available()
        if self._initial_captain_answered:
            # The original may rebuild the formation before its first tick.
            if self.selected_captain in available:
                machine.set_reg("ax", self.selected_captain)
            return
        if not available:
            return
        answer = self._hold(CAPTAIN, available=available, default=machine.reg("ax"))
        if answer is None:
            return
        self._initial_captain_answered = True
        self.selected_captain = answer["value"]
        if self.selected_captain is not None:
            machine.set_reg("ax", self.selected_captain)
        self._choice_log(CAPTAIN, answer, machine.reg("ax"))

    def _kickoff_captain(self, replay):
        if replay or not self._initial_captain_answered:
            return
        effective = self.match.m.rd(0x9978 + 10 * self.slot)
        captain = next(answer for answer in self.answers if answer["phase"] == CAPTAIN)
        captain["kickoff_player"] = effective
        if self.selected_captain is not None and self.selected_captain != effective:
            raise MatchError("the native kickoff captain differs from the accepted opposing choice")

    def _taker(self, replay):
        # [confirmed: 0791:6D4E/6DA4] 1FDD has filled the role word. 6B65
        # maps that word to the actual restart pitch slot immediately after.
        if not self._active() or not self.match.st["live"] or self._frame_byte(8) != self.slot:
            return
        machine = self.match.m
        role = self._frame_byte(6)
        address = 0x9976 + 10 * self.slot + 2 * role
        available = self._available()
        if not available:
            return
        answer = self._hold(TAKER, role=role, available=available, default=machine.rd(address))
        if answer is None:
            return
        if answer["value"] is not None:
            self.match._declare("headless opposing restart taker", machine.DS * 16 + address,
                                answer["value"].to_bytes(2, "little"))
        self._choice_log(TAKER, answer, machine.rd(address))

    def _taker_readback(self, replay):
        if (not self._active() or self._frame_byte(8) != self.slot or not self.answers
                or self.answers[-1]["phase"] != TAKER):
            return
        machine = self.match.m
        index = machine.reg("ax")
        if 1 <= index <= 11:
            slot = machine.rd(0x0668 + self.slot, 1) + index
            self.answers[-1]["restart_player"] = self._pitch_player(slot)
        record = self.answers[-1]
        if record["submitted"] is not None and record.get("restart_player") != record["submitted"]:
            raise MatchError("the native restart player differs from the accepted opposing choice")

    def _pitch_player(self, slot):
        machine = self.match.m
        return machine.rd(PITCH + PITCH_SIZE * slot + 0xD)

    def _order(self, replay):
        # [confirmed: 0791:A10A/A189, 9ED3 and A006] The two orders occupy
        # separate 12-byte stack records. Entries 1..11 are pitch slot bytes.
        if not self._active() or self._frame_byte(-31) != self.slot:
            return
        machine = self.match.m
        offset = (machine.reg("bp") - 25 + self.slot * 12) & 0xFFFF
        address = machine.reg("ss") * 16 + offset
        order = list(machine.read(address, 11))
        by_player = {self._pitch_player(index): index for index in order}
        available = [word for word in self._available() if word in by_player]
        if not available:
            return
        answer = self._hold(ORDER, available=available, default=[self._pitch_player(index) for index in order])
        if answer is None:
            return
        if answer["value"] is not None:
            chosen = [by_player[word] for word in answer["value"]]
            self.match._declare("headless opposing shootout order", address,
                                bytes(chosen + [index for index in order if index not in chosen]))
        self._choice_log(ORDER, answer, [self._pitch_player(i) for i in machine.read(address, 11)])

    def _stoppage(self, replay):
        # [confirmed: 0791:8062/8082] After the native ownership test for
        # this slot, before the computer substitution scan. The managed
        # side keeps its global request byte and its own notice branch.
        if (not self.requested or not self._active() or not self.match.st["live"]
                or self._frame_byte(-1) != self.slot or self.match.m.reg("ax") & 255):
            return
        if not self.match.m.rd(S.SUBS_LEFT + self.slot, 1):
            self.requested = False
            return
        answer = self._hold(BENCH, default="play")
        if answer is not None:
            self.requested = False
            self._choice_log(BENCH, answer, "exchange" if answer["value"] else "play")
