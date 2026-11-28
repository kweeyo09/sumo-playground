import sys, time, json
from engine import Engine
def run(plan, warm=300, dur=1200, seed=1, level="am", label=None):
    e = Engine(plan, seed=seed, label=label or f"{plan}{seed}{time.time()}", period=level)
    e.set_level(level)
    while e.c.simulation.getTime() < warm: e.step()
    e.reset_stats()
    while e.c.simulation.getTime() < warm + dur: e.step()
    m = e.metrics(); e.close(); return m
if __name__ == "__main__":
    t = time.time(); print(sys.argv[1], run(sys.argv[1], dur=int(sys.argv[2]) if len(sys.argv) > 2 else 1200), round(time.time() - t, 1), "s")
