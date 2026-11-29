import sys, time, json
from engine import Engine
def run(plan, period="am", warm=300, dur=900, seed=1, plans_file=None, label=None, cam=None):
    e = Engine(plan, period=period, seed=seed, label=label or f"{plan}{period}{seed}{time.time()}", plans_file=plans_file, cam_params=cam)
    while e.c.simulation.getTime() < warm: e.step()
    e.reset_stats()
    while e.c.simulation.getTime() < warm + dur: e.step()
    m = e.metrics(); e.close(); return m
if __name__ == "__main__":
    t = time.time(); m = run(sys.argv[1], dur=int(sys.argv[2]) if len(sys.argv) > 2 else 600)
    print(json.dumps(m), round(time.time() - t), "s")
