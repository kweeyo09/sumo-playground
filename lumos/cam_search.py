"""Tune camera-fed Lumos (camera.py), honestly.
  1. screen: every setting on one 10-minute 7-9 am run (seed 1)
  2. verify: the 3 best on the full benchmark (3 seeds x 15 min x am/day/pm), same traffic as Sensor
Lumos is only called the winner if it beats Sensor on that verify run.
    python cam_search.py [--procs 18] [--sensor bench.json]
"""
import argparse, json, multiprocessing as mp, statistics as st
from evaluate import run
from bench import bench

GRID = ([dict(mode="queue", arrive_m=a, pressure=pr, min_green=mg) for a in (35, 60, 120) for pr in (1.5, 3) for mg in (6, 10)] +
        [dict(mode="pressure", arrive_m=a, margin=m, min_green=8) for a in (35, 120) for m in (2, 5, 10)])

def screen(i):
    m = run("lumos", warm=300, dur=600, seed=1, label=f"cs{i}", cam=GRID[i])
    return GRID[i], m["corridor_wait_s"], m["ped_wait_s"], [j["wait_s"] for j in m["junctions"]]

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--procs", type=int, default=2); ap.add_argument("--sensor"); ap.add_argument("--top", type=int, default=3)
    a = ap.parse_args()
    with mp.Pool(a.procs) as p: res = p.map(screen, range(len(GRID)))
    res.sort(key=lambda r: r[1])
    for r in res: print("screen", r, flush=True)
    out = {"screen": res, "verify": []}
    sensor = json.load(open(a.sensor))["sensor"] if a.sensor else bench(["sensor"], ["am", "day", "pm"], [1, 2, 3], 900, None, a.procs)["sensor"]
    for cfg, *_ in res[:a.top]:
        v = bench(["lumos"], ["am", "day", "pm"], [1, 2, 3], 900, cfg, a.procs)["lumos"]
        row = {"cam": cfg, **{q: {"lumos": v[q]["wait"], "lumos_sd": v[q]["sd"], "sensor": sensor[q]["wait"], "sensor_sd": sensor[q]["sd"]} for q in v}}
        row["beats_sensor_everywhere"] = all(v[q]["wait"] < sensor[q]["wait"] for q in v)
        row["mean_lumos"] = round(st.mean(v[q]["wait"] for q in v), 1); row["mean_sensor"] = round(st.mean(sensor[q]["wait"] for q in v), 1)
        row["runs"] = v
        out["verify"].append(row); print("verify", {k: x for k, x in row.items() if k != "runs"}, flush=True)
    json.dump(out, open("cam_search.json", "w"), indent=1)
