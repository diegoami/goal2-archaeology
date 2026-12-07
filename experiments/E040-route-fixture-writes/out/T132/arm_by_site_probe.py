# T132 Done-when 2 stop-and-report probe (#709, #738): drive one pre-match flow on the sealed E040 entry with the
# Prover armed by site. argv: mode (site|orig|port) flow (tactics|swap|pool) [sites,comma-separated]; env PORTS=modules.
# Run from the checkout root: python3 -B experiments/E040-route-fixture-writes/out/T132/arm_by_site_probe.py site swap 0791:DEA6
import sys, time, traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
sys.path[:0]=[str(ROOT/'runtime'),str(ROOT)]
from original_match.match import Match, Fixture, PLAYER_POSITION
from tests.test_route_sealed import _fixtures
image, context, fixture = _fixtures().entry()
mode, flow = sys.argv[1], sys.argv[2]
sites=sys.argv[3].split(',') if len(sys.argv)>3 else ['0791:DEA6','0791:EA09','0791:DBFA','1771:1981','1771:4B61']
kw={}
if mode=='orig': kw=dict(engine='original')
import os
from original_match import port as P
ports=['all'] if not os.environ.get('PORTS') else os.environ['PORTS'].split(',')
if mode=='site': kw=dict(engine='original',ports=ports,prove=0,prove_sites=sites)
t=time.time()
m=Match.from_route_entry(image, Fixture(**fixture), context, **kw)
m.configure_route_entry(pre_match_edits=True)
def nxt():
    for ev in m.events():
        if ev.kind=='decision': return ev.data
try:
    d=nxt(); pos=dict((w,c) for w,c in d['positions'])
    if flow=='tactics':
        m.answer(edit_only=True, tactics={8: not bool(d['tactics']>>7&1)})
    elif flow=='swap':
        off=d['eleven'][-1]; on=next(w for w in d['bench'] if w and pos.get(w)==pos[off])
        m.answer(edit_only=True, substitutions=[[off,on]])
    elif flow=='pool':
        off=d['eleven'][-1]; on=next(w for w in d['pool'] if m._player(w,PLAYER_POSITION)==pos[off])
        m.answer(edit_only=True, substitutions=[[off,on]])
    d2=nxt(); print('second', d2['context'], d2.get('edited'), d2.get('refused'), d2['eleven'], d2['tactics'], time.time()-t)
    m.answer()
    for ev in m.events():
        if ev.kind=='minute': break
    print('kicked off', m.st['minute'], time.time()-t)
except Exception as e:
    traceback.print_exc(limit=3); print('ERR', type(e).__name__, str(e)[:500], time.time()-t)
if m.prover: print({a:{k:v[k] for k in ('proved','nested','unarmed')} for a,v in m.prover.summary().items() if v['proved'] or a in sites})
