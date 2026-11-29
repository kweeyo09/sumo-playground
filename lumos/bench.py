"""Fair benchmark: every plan on the same traffic (same seeds), 5 min warm-up then a measured run.
    python bench.py current,sensor,lumos am 1,2,3 900
"""
import json, sys, multiprocessing as mp, statistics as st
from evaluate import run
def job(a):
    plan, period, seed, dur, cam = a
    m = run(plan, period=period, warm=300, dur=dur, seed=seed, label=f"b{plan}{period}{seed}{abs(hash(str(cam)))%999}", cam=cam)
    return plan, period, seed, m
def bench(plans, periods, seeds, dur=900, cam=None, procs=2):
    jobs = [(p, q, s, dur, cam) for p in plans for q in periods for s in seeds]
    with mp.Pool(procs) as pool: res = pool.map(job, jobs)
    out = {}
    for p in plans:
        for q in periods:
            ms = [r[3] for r in res if r[0] == p and r[1] == q]
            w = [m["corridor_wait_s"] for m in ms]
            out.setdefault(p, {})[q] = {"wait": round(st.mean(w), 1), "sd": round(st.stdev(w), 1) if len(w) > 1 else 0,
                "ped": round(st.mean(m["ped_wait_s"] for m in ms), 1), "speed": round(st.mean(m["avg_speed_kmh"] for m in ms), 1),
                "bus": round(st.mean(m["bus_speed_kmh"] for m in ms), 1), "stops": round(st.mean(m["stops_per_trip"] for m in ms), 2),
                "junctions": [round(st.mean(m["junctions"][i]["wait_s"] for m in ms), 1) for i in range(len(ms[0]["junctions"]))],
                "runs": ms}
    return out
if __name__ == "__main__":
    plans = sys.argv[1].split(","); periods = sys.argv[2].split(","); seeds = [int(s) for s in sys.argv[3].split(",")]
    dur = int(sys.argv[4]) if len(sys.argv) > 4 else 900
    cam = json.loads(sys.argv[5]) if len(sys.argv) > 5 else None
    out = bench(plans, periods, seeds, dur, cam)
    for p in out:
        for q in out[p]: print(p, q, {k: v for k, v in out[p][q].items() if k != "runs"}, flush=True)
    json.dump(out, open(sys.argv[6] if len(sys.argv) > 6 else "bench_last.json", "w"), indent=1)
