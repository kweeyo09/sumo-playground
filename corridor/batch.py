"""Pre-compute the comparison (3 plans x quiet/normal/rush, 2 seeds) and record short replays
so the web page also works with no server (replay mode)."""
import json, os, multiprocessing as mp, statistics as st
from engine import Engine
PLANS = ["today", "responsive", "ai"]; LEVELS = ["am", "day", "pm"]
def one(args):
    plan, level, seed = args
    e = Engine(plan, seed=seed, label=f"b{plan}{level}{seed}", period=level)
    while e.c.simulation.getTime() < 300: e.step()
    e.reset_stats(); frames = []
    while e.c.simulation.getTime() < 300 + 1200:
        t = e.step()
        if seed == 1 and level == "am" and t <= 300 + 240 and int(t * 2) % 2 == 0: frames.append(e.snapshot())
    m = e.metrics(); e.close()
    return plan, level, seed, m, frames
if __name__ == "__main__":
    jobs = [(p, l, s) for p in PLANS for l in LEVELS for s in (1, 2)]
    with mp.Pool(2) as pool: res = pool.map(one, jobs)
    out = {}
    os.makedirs("web/data", exist_ok=True)
    for p in PLANS:
        out[p] = {}
        for l in LEVELS:
            ms = [r[3] for r in res if r[0] == p and r[1] == l]
            out[p][l] = {k: round(st.mean(m[k] for m in ms), 1) for k in ms[0]}
    json.dump(out, open("web/data/compare.json", "w"), indent=1)
    open("web/data/compare.js", "w").write("window.COMPARE=" + json.dumps(out) + ";")
    for r in res:
        if r[4]: open(f"web/data/replay_{r[0]}.js", "w").write(f"window.REPLAY=window.REPLAY||{{}};REPLAY['{r[0]}']=" + json.dumps(r[4], separators=(",", ":")) + ";")
    print(json.dumps({p: out[p]["am"] for p in PLANS}, indent=1))
