"""'AI' plan = search: try many signal timings in the simulator, keep the one that wastes the least time
for everyone (car delay + bus passengers + people crossing). Writes best plan into plans.add.xml."""
import os, json, random, itertools, multiprocessing as mp
import plans
J = [300, 600, 900, 1200]
def cand_list(n=12, seed=7):
    r = random.Random(seed); out = []
    for C in (80, 90, 100, 120):
        for share in (0.6, 0.7):
            for v in (11.0, 13.0):      # green-wave speed (m/s) for eastbound; westbound gets the mirror via half-cycle shift
                out.append(dict(cycle=C, main_share=share, offsets=[(x - J[0]) / v for x in J], wave=v))
    r.shuffle(out); return out[:n]
def score(m): return m["avg_delay_s"] + 0.3 * m["bus_delay_s"] + 0.5 * m["ped_wait_s"] + 0.2 * m["p95_delay_s"]
def evaluate(args):
    i, cand = args
    path = f"/tmp/plan_{i}.add.xml"; plans.write_programs(ai=cand, path=path)
    os.environ["PLANS_FILE"] = path
    from evalplan import run
    m = run("ai", warm=240, dur=600, label=f"opt{i}")
    return cand, m, score(m)
if __name__ == "__main__":
    cands = cand_list()
    with mp.Pool(2) as p: res = p.map(evaluate, list(enumerate(cands)))
    res.sort(key=lambda r: r[2])
    for c, m, s in res[:5]: print(round(s, 1), c["cycle"], c["main_share"], c["wave"], m["avg_delay_s"], m["bus_delay_s"], m["ped_wait_s"])
    best = res[0][0]; plans.write_programs(ai=best)
    json.dump({"tried": len(res), "best": best, "results": [{"plan": r[0], "metrics": r[1], "score": round(r[2], 1)} for r in res]},
              open("ai_search.json", "w"), indent=1)
    print("best", best)
