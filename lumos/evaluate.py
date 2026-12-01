import sys, time, json
from engine import Engine
def run(plan, period="am", warm=300, dur=900, seed=1, plans_file=None, label=None, cam=None, area=None, roadworks=None, frames=None):
    """One run: warm up, then measure. frames: (start, end) seconds after warm-up to keep map snapshots for a replay."""
    e = Engine(plan, period=period, seed=seed, label=label or f"{plan}{period}{seed}{time.time()}", plans_file=plans_file, cam_params=cam,
               area=area, roadworks=roadworks)
    while e.c.simulation.getTime() < warm: e.step()
    e.reset_stats(); snaps = []
    while e.c.simulation.getTime() < warm + dur:
        t = e.step()
        if frames and warm + frames[0] < t <= warm + frames[1]: snaps.append(e.snapshot())
    m = e.metrics(); e.close()
    return (m, snaps) if frames else m
if __name__ == "__main__":
    t = time.time(); m = run(sys.argv[1], dur=int(sys.argv[2]) if len(sys.argv) > 2 else 600)
    print(json.dumps(m), round(time.time() - t), "s")
