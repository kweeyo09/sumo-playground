"""Robust check: each candidate on full 15-minute runs, 3 seeds, 7-9 am. Keeps Lumos honest."""
import json, multiprocessing as mp, statistics as st
import plans
from evaluate import run
CANDS = {
  "sensor_baseline": None,
  "tuned": dict(type="actuated", gap=1.5, main_max=1.8, side_max=1.2, min=8),
  "tuned_noPedOnly": dict(type="actuated", gap=1.5, main_max=1.8, side_max=1.2, min=8, drop_ped_phase=True),
  "sensor_noPedOnly": dict(type="actuated", gap=2.0, main_max=1.6, side_max=1.6, min=10, drop_ped_phase=True),
}
def job(a):
    name, seed = a; path = f"/tmp/verify_{name}.add.xml"
    plans.write(lumos=CANDS[name] or dict(type="actuated", gap=2.0, main_max=1.6, side_max=1.6, min=10), path=path)
    m = run("lumos", warm=300, dur=900, seed=seed, plans_file=path, label=f"v{name}{seed}")
    return name, seed, m["corridor_wait_s"], m["ped_wait_s"], [j["wait_s"] for j in m["junctions"]]
if __name__ == "__main__":
    for n in CANDS: plans.write(lumos=CANDS[n] or dict(type="actuated", gap=2.0, main_max=1.6, side_max=1.6, min=10), path=f"/tmp/verify_{n}.add.xml")
    with mp.Pool(2) as p: res = p.map(job, [(n, s) for n in CANDS for s in (1, 2, 3)])
    out = {}
    for n in CANDS:
        r = [x for x in res if x[0] == n]
        out[n] = {"wait": round(st.mean(x[2] for x in r), 1), "sd": round(st.stdev(x[2] for x in r), 1), "ped": round(st.mean(x[3] for x in r), 1),
                  "junctions": [round(st.mean(x[4][i] for x in r), 1) for i in range(3)]}
        print(n, out[n])
    json.dump(out, open("verify.json", "w"), indent=1)
