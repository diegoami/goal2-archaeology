"""bench.py [patches,comma separated] [next-calls]: one own match from a fixed new career, cut after N requests; hashes everything."""
import sys, time, json, hashlib, os
sys.path[:0] = [os.environ.get('ENGINE', '/home/user/goal2'), os.path.dirname(os.path.abspath(__file__))]
def h(v): return hashlib.sha256(json.dumps(v, sort_keys=True, default=list).encode()).hexdigest()[:16]
def policy(d):
    c = d.get('context')
    return {'opportunity': 'dismiss'} if c == 'substitution_opportunity' else {'captain': None} if c == 'pre_match' else {}
def bench(goal_dat, patches='', calls=12):
    for p in filter(None, patches.split(',')): __import__(p).apply()
    from goal2.engine.original_match import route
    from goal2.game import engine_tables
    from goal2.game.season_worker import SeasonWorker
    t0 = time.process_time()
    st = route.new_game(goal_dat, engine_tables.load(), date='1992-12-24', time=(12, 0, 0, 0), country=7, manager_name='PROBE')
    w = SeasonWorker(); n = 0
    def ask(a, **k):
        nonlocal n
        n += 1; return w.dispatch(dict(op='season', request=n, action=a, **k))
    ask('open', state=st); ask('press'); ask('configure', frames=True)
    t = time.process_time(); d = hashlib.sha256(); frames = events = 0; m = w.session.pending_match.m
    for _ in range(calls):
        p = ask('next', count=32); frames += len(p['frames']); events += len(p['events'])
        d.update(json.dumps([p['events'], p['frames']], sort_keys=True, default=list).encode())
        if p['decision'] is not None: ask('answer', decision=p['decision'], answer=policy(p['events'][-1]['data']))
        if p['exhausted']: break
    e = time.process_time()
    regs = [m.reg(r) for r in ('eax','ebx','ecx','edx','esi','edi','ebp','esp','eip','eflags','cs','ds','es','ss')]
    out = dict(py=sys.implementation.name, patches=patches, setup=round(t - t0, 1), cpu=round(e - t, 2), frames=frames, events=events,
               play=d.hexdigest()[:12], memory=hashlib.sha256(m.read(0, 0x110000)).hexdigest()[:12], regs=h(regs)[:12], state=h(st)[:12])
    return out
if __name__ == '__main__':
    a = sys.argv[1:]
    print(json.dumps(bench(open('/home/user/goal2/.cache/GOAL.DAT', 'rb').read(), a[0] if a else '', int(a[1]) if len(a) > 1 else 12)), flush=True)
