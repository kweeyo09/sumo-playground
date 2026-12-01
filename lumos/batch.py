"""Publish an area for the static page: benchmark numbers, street drawing, area info and 2-minute replays.

    python batch.py                                   # Phaya Thai -> web/data (runs 3 plans x 3 periods x 3 seeds)
    python batch.py --from-bench bench.json           # reuse numbers from bench.py (same method), only record replays
    python batch.py --area world/areas/heathrow       # an imported area -> web/areas/heathrow (+ every road-works layout)

Numbers use the benchmark method: same seeds for every plan, 5 min warm-up, 15 min measured, mean and spread.
"""
import argparse, json, os, multiprocessing as mp
from area import Area, HERE
from bench import bench
from evaluate import run
from export_street import export

PLANS = ["current", "sensor", "lumos"]

def entry(s):
    """bench summary -> what the page reads"""
    ms = s["runs"]; n = len(ms)
    return {"corridor_wait_s": s["wait"], "corridor_wait_sd": s["sd"], "runs": n, "stops_per_trip": s["stops"], "ped_wait_s": s["ped"],
            "avg_speed_kmh": s["speed"], "bus_speed_kmh": s["bus"], "teleports": sum(t or 0 for t in s.get("teleports", [])),
            "junctions": [{"name": ms[0]["junctions"][i]["name"], "wait_s": s["junctions"][i],
                           "max_queue_cars": round(sum(m["junctions"][i]["max_queue_cars"] for m in ms) / n)} for i in range(len(s["junctions"]))]}

def replay(a):
    folder, plan, period, works = a
    _, frames = run(plan, period=period, warm=300, dur=120, seed=1, area=folder, roadworks=None if works == "none" else works,
                    label=f"rp{plan}{works}", frames=(0, 120))
    return plan, works, frames

def lane_shapes(net_file, lanes):
    import sumolib
    net = sumolib.net.readNet(net_file)
    return [[[round(x, 1), round(y, 1)] for x, y in net.getLane(l).getShape()] for l in lanes]

def publish(folder=None, out=None, seeds=(1, 2, 3), jobs=12, from_bench=None):
    A = Area(folder); folder = A.folder
    out = out or os.path.join(HERE, "web", "data" if folder == HERE else os.path.join("areas", A.name))
    os.makedirs(out, exist_ok=True)
    works = ["none"] + list(A.roadworks)
    periods = list(A.periods)
    if from_bench:
        res = json.load(open(from_bench))
        res = res if "none" in res else {"none": res}
    else:
        res = bench(PLANS, periods, list(seeds), 900, None, jobs, folder, works)
        res = res if "none" in res else {"none": res}
    compare = {p: {q: entry(res["none"][p][q]) for q in periods} for p in PLANS}
    scenarios = {w: {p: {q: entry(res[w][p][q]) for q in periods} for p in PLANS} for w in works[1:]}
    json.dump(compare, open(os.path.join(out, "compare.json"), "w"), indent=1)
    if scenarios: json.dump(scenarios, open(os.path.join(out, "scenarios.json"), "w"), indent=1)
    with open(os.path.join(out, "compare.js"), "w") as f:
        f.write("window.COMPARE=" + json.dumps(compare) + ";window.SCENARIOS=" + json.dumps(scenarios) + ";")
    # map drawing + area info for the page
    export(A.net, os.path.join(out, "street.js"), A.junctions)
    M = A.meta
    info = {"name": A.name, "title": A.title, "place": M.get("place", ""), "speed_ref": M.get("speed_ref"), "footer": M.get("footer"),
            "bus_label": M.get("bus_label"), "periods": [[k, v["label"], v.get("clock", "07:00")] for k, v in A.periods.items()],
            "roadworks": [{"name": r["name"], "label": r["label"], "shapes": lane_shapes(A.net, r["lanes"])} for r in M.get("roadworks", [])]}
    with open(os.path.join(out, "area.js"), "w", encoding="utf-8") as f: f.write("window.AREA=" + json.dumps(info, ensure_ascii=False) + ";")
    # 2-minute replays of the first period, seed 1, for every plan (and every road-works layout)
    with mp.Pool(min(jobs, len(PLANS) * len(works))) as pool:
        for plan, w, frames in pool.map(replay, [(folder, p, periods[0], w) for w in works for p in PLANS]):
            key = plan if w == "none" else f"{w}_{plan}"
            with open(os.path.join(out, f"replay_{key}.js"), "w") as f:
                f.write(f"window.REPLAY=window.REPLAY||{{}};REPLAY['{key}']=" + json.dumps(frames, separators=(",", ":")) + ";")
    for p in PLANS: print(p, {q: compare[p][q]["corridor_wait_s"] for q in periods})
    return compare, scenarios

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--area"); ap.add_argument("--out"); ap.add_argument("--seeds", default="1,2,3")
    ap.add_argument("--jobs", type=int, default=int(os.environ.get("JOBS", 12))); ap.add_argument("--from-bench")
    a = ap.parse_args()
    publish(a.area, a.out, [int(s) for s in a.seeds.split(",")], a.jobs, a.from_bench)
