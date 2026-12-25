# cython: language_level=3, boundscheck=False, wraparound=False, initializedcheck=False
"""Trial (T150): registers, memory view, call frames and the dispatch loop as C data. Results must equal the Python ones."""
from cpython.bytearray cimport PyByteArray_AS_STRING
import time
DEF SIZE = 0x110000
cdef int ARITH = 0x8D5, DF = 0x400
NAMES = ('eax','ebx','ecx','edx','esi','edi','ebp','esp','eip','eflags','cs','ds','es','ss','fs','gs')
cdef dict INDEX = {n: i for i, n in enumerate(NAMES)}
cdef enum: AX, BX, CX, DX, SI, DI, BP, SP, IP, FL, CS, DS, ES, SS

cdef class Registers:
    """The register dict of PortMachine, over C words."""
    cdef unsigned int r[16]
    def __init__(self):
        cdef int i
        for i in range(16): self.r[i] = 0
    def __getitem__(self, name): return self.r[INDEX[name]]
    def __setitem__(self, name, value): self.r[INDEX[name]] = <unsigned int>(value & 0xFFFFFFFF)
    def __iter__(self): return iter(NAMES)
    def __len__(self): return 16
    def keys(self): return NAMES
    def items(self): return [(n, self.r[i]) for i, n in enumerate(NAMES)]

cdef class FastMem:
    cdef public object m
    cdef object _keep, _keepw
    cdef unsigned char* p
    cdef unsigned char* w
    cdef Registers r
    cdef unsigned int dsl
    cdef public list _entries
    def __cinit__(self, *a, **k): self.p = NULL
    def bind(self, m):
        self._keep, self._keepw = m._memory, m._watched
        self.p = <unsigned char*>PyByteArray_AS_STRING(self._keep); self.w = <unsigned char*>PyByteArray_AS_STRING(self._keepw)
        self.r = m._registers; self.dsl = m.DS * 16
    cdef inline long long chk(self, long long a, int n) except -1:
        if a < 0 or a + n > SIZE: self.m._bounds(a, n)
        return a
    cpdef int u8(self, long long a) except -1: return self.p[self.chk(a, 1)]
    cpdef int u16(self, long long a) except -1:
        self.chk(a, 2); return self.p[a] | self.p[a+1] << 8
    cpdef int ds8(self, long long off) except -1: return self.p[self.dsl + (off & 0xFFFF)]
    cpdef int ds16(self, long long off) except -1:
        cdef long long a = self.dsl + (off & 0xFFFF)
        return self.p[a] | self.p[a+1] << 8
    def farptr(self, long long a):
        self.chk(a, 4); return self.p[a] | self.p[a+1] << 8, self.p[a+2] | self.p[a+3] << 8
    cpdef w8(self, long long a, long long v, at):
        if 0 <= a < SIZE and not self.w[a]: self.p[a] = v & 0xFF
        else: self.m.write_as(a, 1, v & 0xFF, self._at(at))
    cpdef w16(self, long long a, long long v, at):
        if 0 <= a < SIZE - 1 and not self.w[a]:
            self.p[a] = v & 0xFF; self.p[a+1] = v >> 8 & 0xFF
        else: self.m.write_as(a, 2, v & 0xFFFF, self._at(at))
    def wds8(self, long long off, long long v, at): self.w8(self.dsl + (off & 0xFFFF), v, at)
    def wds16(self, long long off, long long v, at): self.w16(self.dsl + (off & 0xFFFF), v, at)
    def ss_lin(self, long long off): return (self.r.r[SS] & 0xFFFF) * 16 + (off & 0xFFFF)

cdef class Regs:
    cdef public object _mem
    cdef FastMem f
    cdef unsigned int v[9]
    cdef int have, dirty, on, off, fresh, clear
    cdef unsigned int ssl
    cdef list bps
    _NAMES = ("ax", "bx", "cx", "dx", "si", "di", "es", "sp", "bp")
    def __init__(self, mem, resumed=False):
        self._mem = mem; self.f = mem; self.fresh = not resumed
        self.have = self.dirty = self.on = self.off = 0; self.bps = []
        ss, raw = mem.stack_raw()
        if raw is None: raise RuntimeError("trial: a listener watches the stack")
        self.ssl = ss * 16
    cdef unsigned int get(self, int i):
        cdef unsigned int x
        cdef Registers r
        if self.have >> i & 1: return self.v[i]
        r = self.f.r
        if i == 7 and self.fresh: x = self.f._entries[len(self.f._entries)-1][0]
        elif i < 6: x = r.r[i]
        elif i == 6: x = r.r[ES]
        elif i == 7: x = r.r[SP]
        else: x = r.r[BP]
        x &= 0xFFFF; self.v[i] = x; self.have |= 1 << i
        return x
    cdef inline void put(self, int i, long long x):
        self.v[i] = x & 0xFFFF; self.have |= 1 << i; self.dirty |= 1 << i
    @property
    def ax(self): return self.get(0)
    @ax.setter
    def ax(self, long long x): self.put(0, x)
    @property
    def bx(self): return self.get(1)
    @bx.setter
    def bx(self, long long x): self.put(1, x)
    @property
    def cx(self): return self.get(2)
    @cx.setter
    def cx(self, long long x): self.put(2, x)
    @property
    def dx(self): return self.get(3)
    @dx.setter
    def dx(self, long long x): self.put(3, x)
    @property
    def si(self): return self.get(4)
    @si.setter
    def si(self, long long x): self.put(4, x)
    @property
    def di(self): return self.get(5)
    @di.setter
    def di(self, long long x): self.put(5, x)
    @property
    def es(self): return self.get(6)
    @es.setter
    def es(self, long long x): self.put(6, x)
    @property
    def sp(self): return self.get(7)
    @sp.setter
    def sp(self, long long x): self.put(7, x)
    @property
    def bp(self): return self.get(8)
    @bp.setter
    def bp(self, long long x): self.put(8, x)
    @property
    def al(self): return self.get(0) & 0xFF
    @al.setter
    def al(self, long long x): self.put(0, (self.get(0) & 0xFF00) | (x & 0xFF))
    @property
    def ah(self): return self.get(0) >> 8
    @ah.setter
    def ah(self, long long x): self.put(0, (self.get(0) & 0xFF) | (x & 0xFF) << 8)
    @property
    def ss(self): return self.ssl >> 4
    cdef inline void st16(self, long long off, long long x):
        cdef long long a = self.ssl + (off & 0xFFFF)
        self.f.p[a] = x & 0xFF; self.f.p[a+1] = x >> 8 & 0xFF
    cpdef push(self, long long x):
        cdef unsigned int sp = (self.get(7) - 2) & 0xFFFF
        self.put(7, sp); self.st16(sp, x)
    def enter(self, long long size=0):
        cdef unsigned int bp = self.get(8)
        self.bps.append(bp); self.push(bp); self.put(8, self.v[7]); self.put(7, <long long>self.v[7] - size)
    def leave(self):
        cdef unsigned int sp = self.get(8)
        cdef long long a
        if self.bps: self.put(8, self.bps.pop())
        else:
            a = self.ssl + sp; self.put(8, self.f.p[a] | self.f.p[a+1] << 8)
        self.put(7, sp + 2)
    def local8(self, long long off, long long x): self.f.p[self.ssl + ((<long long>self.get(8) + off) & 0xFFFF)] = x & 0xFF
    def local16(self, long long off, long long x): self.st16(<long long>self.get(8) + off, x)
    def _put(self, long long off, data):
        cdef long long a = self.ssl + (off & 0xFFFF)
        for b in data:
            self.f.p[a] = b; a += 1
    def flush(self): pass
    def cld(self): self.off |= DF; self.on &= ~DF
    def std(self): self.on |= DF; self.off &= ~DF
    def arith(self, int bits): self.on = (self.on & ~ARITH) | bits; self.off |= ARITH & ~bits
    def reload(self): self.have = self.dirty = 0
    def store(self, stack=False):
        cdef unsigned int* r = self.f.r.r
        cdef int d = self.dirty, i
        self.dirty = 0
        for i in range(6):
            if d >> i & 1: r[i] = (r[i] & 0xFFFF0000) | self.v[i]
        if d & 64: r[ES] = self.v[6]
        if stack:
            if d & 128: r[SP] = (r[SP] & 0xFFFF0000) | self.v[7]
            if d & 256: r[BP] = (r[BP] & 0xFFFF0000) | self.v[8]
        if self.on or self.off:
            r[FL] = (r[FL] & ~self.off) | self.on | 2
            self.on = self.off = 0

cdef dict CALLS = {}
cdef class PortFrame:
    cdef public object m, entry, variant, done, gen, waiting, value
    cdef public FastMem mem
    cdef public long long ss, sp, bp, ret_lin, expect_sp, after_sp
    cdef tuple mark
    def __init__(self, m, mem, entry, variant, done=None):
        cdef unsigned int* r
        self.m, self.mem, self.entry, self.variant, self.done = m, mem, entry, variant, done
        r = self.mem.r.r
        self.ss, self.sp, self.bp = r[SS] & 0xFFFF, r[SP] & 0xFFFF, r[BP] & 0xFFFF
        self.ret_lin = self.expect_sp = -1
        self.mark = (self.sp, entry.far)
    cpdef start(self):
        cdef list e = self.mem._entries
        e.append(self.mark)
        try: value = self.entry.fn(self.mem, self.variant)
        finally: e.pop()
        if value is not None and type(value) is not int and hasattr(value, 'send'):
            self.gen = value; self.step(None)
        else: self.finish(value)
    cdef step(self, sent):
        cdef list e = self.mem._entries
        e.append(self.mark)
        try: c = self.gen.send(sent)
        except StopIteration as stop:
            e.pop(); self.finish(stop.value); return
        except BaseException:
            e.pop(); raise
        e.pop(); self.issue(c)
    cdef issue(self, c):
        cdef FastMem mem = self.mem
        cdef unsigned int* r = mem.r.r
        cdef long long sp, ss = (r[SS] & 0xFFFF) * 16
        cdef int far = c.far
        ret_to = c.ret_to
        known = CALLS.get((c.target, ret_to))
        if known is None:
            (rseg, roff), (tseg, toff) = [[int(x, 16) for x in a.split(':')] for a in (ret_to, c.target)]
            known = CALLS[c.target, ret_to] = self.m.seg(rseg), roff, self.m.seg(tseg), toff
        cdef unsigned int rs = known[0], ro = known[1], ts = known[2], to = known[3]
        if not far and (ts != r[CS] or rs != r[CS]): raise RuntimeError('a near call stays in its segment')
        sp = r[SP] & 0xFFFF; self.after_sp = sp
        for w in c.args:
            sp = (sp - 2) & 0xFFFF; mem.w16(ss + sp, w & 0xFFFF, ret_to)
        if far: sp = (sp - 2) & 0xFFFF; mem.w16(ss + sp, rs, ret_to)
        sp = (sp - 2) & 0xFFFF; mem.w16(ss + sp, ro, ret_to)
        r[SP] = (r[SP] & 0xFFFF0000) | sp
        self.expect_sp = self.after_sp if not c.caller_pops else (self.after_sp - 2 * len(c.args)) & 0xFFFF
        self.waiting = c; self.ret_lin = rs * 16 + ro; r[CS] = ts; r[IP] = to
        self.m.expect_return(self)
    def returned(self, machine): return (self.mem.r.r[SS] & 0xFFFF) == self.ss and (self.mem.r.r[SP] & 0xFFFF) == self.expect_sp
    cpdef resume(self, machine):
        cdef unsigned int* r = self.mem.r.r
        r[SP] = (r[SP] & 0xFFFF0000) | self.after_sp
        self.waiting = None; self.ret_lin = -1; self.step(r[AX] & 0xFFFF)
    def describe(self): return self.entry.address
    cdef finish(self, value):
        cdef unsigned int* r = self.mem.r.r
        cdef unsigned char* p = self.mem.p
        cdef long long sp = (self.sp + self.entry.return_stack_delta) & 0xFFFF, a = (r[SS] & 0xFFFF) * 16, x, b
        self.value = value; r[BP] = (r[BP] & 0xFFFF0000) | self.bp
        if value is not None:
            x = int(value) & 0xFFFFFFFF; r[AX] = (r[AX] & 0xFFFF0000) | (x & 0xFFFF)
            if self.entry.long: r[DX] = (r[DX] & 0xFFFF0000) | (x >> 16 & 0xFFFF)
        r[IP] = p[a+sp] | p[a+sp+1] << 8
        if self.entry.far:
            b = a + (sp + 2 & 0xFFFF); r[CS] = p[b] | p[b+1] << 8; sp += 2
        r[SP] = (r[SP] & 0xFFFF0000) | (sp + 2 + <long long>self.entry.pop & 0xFFFF)
        if self.done is not None: self.done(self)

def loop(m, long long until, double timeout_s, noop, PortError):
    """PortMachine.run's plain loop; True when it ended (m.stop_reason holds why)."""
    cdef Registers regs = m._registers
    cdef dict handlers = m._handlers, ports = m._ports
    cdef list frames = m.frames, here
    cdef long long pc, count = 0
    cdef double spent = 0, last = time.monotonic(), now, started = time.process_time()
    cdef PortFrame frame
    while True:
        pc = (regs.r[CS] & 0xFFFF) * 16 + (regs.r[IP] & 0xFFFF)
        if pc == until: return
        count += 1
        if not count & 1023:
            now = time.monotonic(); spent += min(now - last, 1.0); last = now
            if spent > timeout_s:
                spent = time.process_time() - started
                if spent > timeout_s: raise PortError('plain dispatch time limit exceeded')
        key = pc
        here = handlers.get(key)
        if here and (len(here) > 1 or here[0] is not noop): m._dispatch(key)
        else:
            m._resume_lin = None
            runner = ports.get(key)
            if runner is not None: runner(m)
            else:
                frame = frames[len(frames)-1] if frames else None
                if frame is not None and frame.ret_lin == pc and (regs.r[SS] & 0xFFFF) == frame.ss and (regs.r[SP] & 0xFFFF) == frame.expect_sp:
                    frames.pop(); frame.resume(m)
                else: raise PortError('no registered port/return at ' + m.where(m.reg('cs'), m.reg('ip')))
            if m.stop_reason is not None: m.no_replay_at = m.pc()
        if m.error is not None:
            error, m.error = m.error, None
            raise error
        if m.stop_reason is not None: return
