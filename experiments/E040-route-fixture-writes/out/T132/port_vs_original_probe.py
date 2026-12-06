# T132 Done-when 2 stop-and-report probe (#709): the port arm vs the pure original arm (engine='original', no ports) on
# the sealed E040 entry: raw memory/ALL16 at the edited decision and at the kick-off minute, keys, byte-level ordered writes.
# argv: flow (tactics|swap|none).
import sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
sys.path[:0]=[str(ROOT/'runtime'),str(ROOT)]
from original_match.match import Match, Fixture, PLAYER_POSITION
from original_match.machine import MEM_SIZE, REGS
from tests.test_route_sealed import _fixtures
image, context, fixture = _fixtures().entry()
flow=sys.argv[1]
def run(kw):
    m=Match.from_route_entry(image, Fixture(**fixture), context, **kw)
    m.configure_route_entry(pre_match_edits=True)
    keys=[];prev=m._key_for
    def key(site):
        v=prev(site)
        if v is not None: keys.append((site,v))
        return v
    m._key_for=key
    writes=[]
    m.m.on_write(0,MEM_SIZE-1,lambda a,n,v: writes.append((a,n,v)))
    def nxt():
        for ev in m.events():
            if ev.kind=='decision': return ev.data
    d=nxt(); pos=dict((w,c) for w,c in d['positions'])
    snaps=[]
    if flow=='tactics': m.answer(edit_only=True, tactics={8: not bool(d['tactics']>>7&1)})
    elif flow=='swap':
        off=d['eleven'][-1]; on=next(w for w in d['bench'] if w and pos.get(w)==pos[off]); m.answer(edit_only=True, substitutions=[[off,on]])
    if flow!='none':
        d2=nxt(); snaps.append(('second',m.m.read(0,MEM_SIZE),{k:m.m.reg(k) for k in REGS},len(writes)))
    m.answer()
    for ev in m.events():
        if ev.kind=='minute': break
    snaps.append(('minute',m.m.read(0,MEM_SIZE),{k:m.m.reg(k) for k in REGS},len(writes)))
    return snaps,keys,writes
t=time.time()
P=run({}); O=run(dict(engine='original')); print('t',time.time()-t)
for (n,a,ra,wa),(_,b,rb,wb) in zip(P[0],O[0]):
    diff=[i for i in range(MEM_SIZE) if a[i]!=b[i]]
    print(n,'memdiff',len(diff),[hex(i) for i in diff[:10]],'regs eq',ra==rb,{k:(ra[k],rb[k]) for k in ra if ra[k]!=rb[k]},'writes',wa,wb)
print('keys eq',P[1]==O[1],len(P[1]))
def bytes_(ws):
    out=[]
    for a,n,v in ws:
        for i in range(n): out.append((a+i,(v>>(8*i))&255))
    return out
bp,bo=bytes_(P[2]),bytes_(O[2]); print('bytewrites',len(bp),len(bo),bp==bo)
i=next((i for i,(x,y) in enumerate(zip(bp,bo)) if x!=y),None); print('first diff',i, bp[i:i+3] if i is not None else None, bo[i:i+3] if i is not None else None)
