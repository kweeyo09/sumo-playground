"""Fair benchmark: every plan on the same traffic (same seeds), 5 min warm-up then a measured run.
    python bench.py current,sensor,lumos am 1,2,3 900
    python bench.py current,sensor,lumos am,day,pm 1,2,3 900 --area world/areas/heathrow --works none,eb_lane1 --procs 12 --out bench.json
Options: [cam settings as JSON] [output file] keep working as before (5th and 6th positional).
"""
import argparse, json, multiprocessing as mp, statistics as st
from evaluate import run

def job(a):
    plan, period, seed, dur, cam, area, works = a
    m = run(plan, period=period, warm=300, dur=dur, seed=seed, cam=cam, area=area, roadworks=None if works == "none" else works,
            label=f"b{plan}{period}{seed}{works}{abs(hash(str(cam))) % 999}")
    return plan, period, seed, works, m

def summarise(ms):
    w = [m["corridor_wait_s"] for m in ms]
    return {"wait": round(st.mean(w), 1), "sd": round(st.stdev(w), 1) if len(w) > 1 else 0,
            "ped": round(st.mean(m["ped_wait_s"] for m in ms), 1), "speed": round(st.mean(m["avg_speed_kmh"] for m in ms), 1),
            "bus": round(st.mean(m["bus_speed_kmh"] for m in ms), 1), "stops": round(st.mean(m["stops_per_trip"] for m in ms), 2),
            "junctions": [round(st.mean(m["junctions"][i]["wait_s"] for m in ms), 1) for i in range(len(ms[0]["junctions"]))],
            "teleports": [m.get("teleports") for m in ms], "runs": ms}

def bench(plans, periods, seeds, dur=900, cam=None, procs=2, area=None, works=("none",)):
    """-> {works: {plan: {period: summary}}} (just {plan: {period: summary}} when works is only 'none')"""
    jobs = [(p, q, s, dur, cam, area, w) for w in works for p in plans for q in periods for s in seeds]
    with mp.Pool(procs) as pool: res = pool.map(job, jobs)
    out = {w: {p: {q: summarise([r[4] for r in res if r[:2] == (p, q) and r[3] == w]) for q in periods} for p in plans} for w in works}
    return out["none"] if list(works) == ["none"] else out

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("plans"); ap.add_argument("periods"); ap.add_argument("seeds"); ap.add_argument("dur", nargs="?", type=int, default=900)
    ap.add_argument("cam", nargs="?", default=None); ap.add_argument("out_pos", nargs="?", default=None)
    ap.add_argument("--area"); ap.add_argument("--works", default="none"); ap.add_argument("--procs", type=int, default=2); ap.add_argument("--out")
    a = ap.parse_args()
    works = a.works.split(",")
    out = bench(a.plans.split(","), a.periods.split(","), [int(s) for s in a.seeds.split(",")], a.dur,
                json.loads(a.cam) if a.cam else None, a.procs, a.area, works)
    for w, res in (out.items() if works != ["none"] else [("none", out)]):
        for p in res:
            for q in res[p]: print(w, p, q, {k: v for k, v in res[p][q].items() if k != "runs"}, flush=True)
    json.dump(out, open(a.out or a.out_pos or "bench_last.json", "w"), indent=1)
