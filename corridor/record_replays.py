"""Record the short replays used by the website when no live server is running (e.g. GitHub Pages)."""
import json, multiprocessing as mp
from engine import Engine
def rec(plan):
    e = Engine(plan, seed=1, label=f"rec{plan}", period="am")
    while e.c.simulation.getTime() < 300: e.step()
    frames = []
    while e.c.simulation.getTime() < 300 + 180:
        t = e.step(); frames.append(e.snapshot())
    e.close()
    open(f"web/data/replay_{plan}.js", "w").write(f"window.REPLAY=window.REPLAY||{{}};REPLAY['{plan}']=" + json.dumps(frames, separators=(",", ":")) + ";")
    return plan, len(frames)
if __name__ == "__main__":
    with mp.Pool(3) as p: print(p.map(rec, ["today", "responsive", "ai"]))
