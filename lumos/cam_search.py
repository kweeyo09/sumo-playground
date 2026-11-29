"""Tune camera-fed Lumos settings on 10-minute 7-9 am runs (seed 1), then verify the best on 3 seeds x 15 min."""
import json, sys, multiprocessing as mp
from evaluate import run
GRID = [dict(arrive_m=a, pressure=pr, min_green=mg) for a in (35, 60) for pr in (1.5, 3) for mg in (6, 10)]
def job(i):
    m = run("lumos", warm=300, dur=600, seed=1, label=f"cs{i}", cam=GRID[i])
    return GRID[i], m["corridor_wait_s"], m["ped_wait_s"], [j["wait_s"] for j in m["junctions"]]
if __name__ == "__main__":
    with mp.Pool(2) as p: res = p.map(job, range(len(GRID)))
    res.sort(key=lambda r: r[1])
    for r in res: print(r, flush=True)
    json.dump(res, open("cam_search.json", "w"), indent=1)
