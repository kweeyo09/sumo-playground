"""Lumos plan search: try timings in the simulator, keep the one with the least waiting.
Tries different green splits and a 'green wave' (each junction turns green a little after the one before,
so cars driving at ~30 km/h meet green lights). Writes the winner into plans.add.xml."""
import os, json, multiprocessing as mp
import plans
DIST = [590, 488]        # metres between Phetchaburi -> Si Ayutthaya -> Yothi (from the OSM network)
def wave(v): return [0, DIST[0] / v, (DIST[0] + DIST[1]) / v]
SPLITS = [(1.0, 1.0), (1.3, 0.7), (0.7, 1.3), (1.2, 0.85), (0.85, 1.2)]
CANDS = [dict(type="actuated", gap=g, main_max=a, side_max=b, min=mn, wave="sensor-tuned")
         for g in (1.5, 2.5) for a, b in ((1.6, 1.0), (2.2, 1.0), (2.2, 1.4), (1.8, 1.2)) for mn in (8,)]
def score(m): return m["corridor_wait_s"] + 0.3 * m["ped_wait_s"]
def evaluate(arg):
    i, c = arg; path = f"/tmp/lumos_plan_{i}.add.xml"; plans.write(lumos=c, path=path)
    from evaluate import run
    ms = [run("lumos", warm=240, dur=600, seed=s, plans_file=path, label=f"opt{i}s{s}") for s in (1, 2)]
    m = {"corridor_wait_s": sum(x["corridor_wait_s"] for x in ms) / 2, "ped_wait_s": sum(x["ped_wait_s"] for x in ms) / 2, "junctions": ms[0]["junctions"]}
    return c, m, score(m)
if __name__ == "__main__":
    with mp.Pool(2) as p: res = p.map(evaluate, list(enumerate(CANDS)))
    res.sort(key=lambda r: r[2])
    for c, m, s in res: print(round(s, 1), c, round(m["corridor_wait_s"], 1), [j["grade"] for j in m["junctions"]])
    plans.write(lumos=res[0][0])
    json.dump({"tried": len(res), "best": res[0][0], "all": [{"plan": c, "score": round(s, 1), "metrics": m} for c, m, s in res]}, open("lumos_search.json", "w"), indent=1)
