import { loadPyodide } from "./pyodide/pyodide.mjs";
const py = await loadPyodide({ indexURL: "./pyodide/" });
const [zip, dat] = await Promise.all(["tw.zip", "GOAL.DAT"].map(async u => (await fetch(u)).arrayBuffer()));
py.unpackArchive(zip, "zip", { extractDir: "/app" }); py.globals.set("dat", py.toPy(new Uint8Array(dat))); py.globals.set("post", s => postMessage(s));
py.runPython(`import sys,json,time;sys.path.insert(0,'/app')
from goal2.engine.original_match import route
from goal2.game import engine_tables
from goal2.game.season_worker import SeasonWorker
w=SeasonWorker();n=0
def ask(a,**k):
    global n;n+=1;return w.dispatch(dict(op='season',request=n,action=a,**k))
ask('open',state=route.new_game(bytes(dat),engine_tables.load(),date='1992-12-24',time=(12,0,0,0),country=7,manager_name='PROBE'));ask('press');ask('configure',frames=True)
while True:
    p=ask('next',count=COUNT)
    post(json.dumps(p['frames']))
    if p['decision']:ask('answer',decision=p['decision'],answer={'captain':None} if p['events'][-1]['data'].get('context')=='pre_match' else {})
    if p['exhausted']:break`.replace("COUNT", self.name));
