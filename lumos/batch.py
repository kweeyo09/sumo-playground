"""Benchmark: every plan x every time of day on the same recorded traffic (2 seeds), plus 2-minute replays
so the page also works without a live server."""
import json, os, multiprocessing as mp, statistics as st
from engine import Engine
PLANS = ["current", "sensor", "lumos"]; PERIODS = ["am", "day", "pm"]
def one(a):
    plan, per, seed = a
    e = Engine(plan, period=per, seed=seed, label=f"b{plan}{per}{seed}")
    while e.c.simulation.getTime() < 300: e.step()
    e.reset_stats(); frames = []
    while e.c.simulation.getTime() < 300 + 900:
        t = e.step()
        if seed == 1 and per == "am" and t <= 300 + 120: frames.append(e.snapshot())
    m = e.metrics(); e.close(); return plan, per, seed, m, frames
def avg(ms):
    out = {k: round(st.mean(m[k] for m in ms), 1) for k in ("corridor_wait_s", "stops_per_trip", "ped_wait_s", "avg_speed_kmh", "bus_speed_kmh")}
    out["junctions"] = [{"name": ms[0]["junctions"][i]["name"], "wait_s": round(st.mean(m["junctions"][i]["wait_s"] for m in ms), 1),
                         "max_queue_cars": round(st.mean(m["junctions"][i]["max_queue_cars"] for m in ms))} for i in range(len(ms[0]["junctions"]))]
    return out
if __name__ == "__main__":
    only = os.environ.get("ONLY", "").split(",") if os.environ.get("ONLY") else PLANS
    jobs = [(p, q, s) for p in only for q in PERIODS for s in (1, 2)]
    with mp.Pool(int(os.environ.get("JOBS", 2))) as pool: res = pool.map(one, jobs)
    out = json.load(open("web/data/compare.json")) if os.path.exists("web/data/compare.json") and only != PLANS else {}
    out.update({p: {q: avg([r[3] for r in res if r[0] == p and r[1] == q]) for q in PERIODS} for p in only})
    os.makedirs("web/data", exist_ok=True)
    json.dump(out, open("web/data/compare.json", "w"), indent=1)
    open("web/data/compare.js", "w").write("window.COMPARE=" + json.dumps(out) + ";")
    for r in res:
        if r[4]: open(f"web/data/replay_{r[0]}.js", "w").write(f"window.REPLAY=window.REPLAY||{{}};REPLAY['{r[0]}']=" + json.dumps(r[4], separators=(",", ":")) + ";")
    for p in PLANS: print(p, {q: out[p][q]["corridor_wait_s"] for q in PERIODS})
