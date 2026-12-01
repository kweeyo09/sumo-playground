"""Lumos live server: runs SUMO on the real Phaya Thai street and serves the one-page web app.

    pip install eclipse-sumo traci
    python server.py                 -> http://localhost:8000
On Render/any host the port comes from $PORT. Optional: OPENAI_API_KEY (env var or lumos/.env) for the analyst.
"""
import json, os, threading, time, urllib.parse, urllib.request
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
PORT = int(os.environ.get("PORT", 8000))

def load_env(path=os.path.join(HERE, ".env")):
    if not os.path.exists(path): return
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1); os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
load_env()
from engine import Engine

class Sim:
    def __init__(self):
        self.lock = threading.RLock()
        self.running, self.speed, self.plan, self.period = False, 1, "current", "am"
        self.eng, self.snap, self.n, self.metrics, self.drive = None, None, 0, None, None
        self.cache = b"{}"          # last state as ready-to-send JSON: web requests never wait for SUMO
        self.reset()
        threading.Thread(target=self.loop, daemon=True).start()
    def reset(self):
        with self.lock:
            if self.eng: self.eng.close()
            self.n += 1; self.drive = None
            self.eng = Engine(self.plan, period=self.period, label=f"live{self.n}")
            for _ in range(int(os.environ.get("WARMUP_STEPS", 360))): self.eng.step()   # warm-up so the street isn't empty
            self.eng.reset_stats(); self.snap = self.eng.snapshot(); self.metrics = self.eng.metrics(); self.publish()
    def publish(self):
        with self.lock:                      # TraCI is one connection: never use it from two threads at once
            drive = self.drive.state() if self.drive else None
        self.cache = json.dumps({"mode": "live", "running": self.running, "plan": self.plan, "period": self.period, "speed": self.speed,
                                 "snap": self.snap, "metrics": self.metrics, "drive": drive,
                                 "drive_routes": {k: r["label"] for k, r in self.eng.area.drive_routes.items()},
                                 "ai": bool(os.environ.get("OPENAI_API_KEY"))}).encode()
    def loop(self):
        k = 0
        while True:
            t0 = time.time()
            if self.running:
                with self.lock:
                    for _ in range(1 if self.drive and not self.drive.finished else self.speed):   # someone riding: real time
                        self.eng.step()
                        if self.drive: self.drive.step()
                    self.snap = self.eng.snapshot()
                    k += 1
                    if k % 4 == 0: self.metrics = self.eng.metrics()
                self.publish()
            time.sleep(max(0.03, 0.5 - (time.time() - t0)))     # always yield so commands get through
    def state(self): return json.loads(self.cache)

sim, START_ERROR = None, None
def boot():
    global sim, START_ERROR
    try: sim = Sim(); print("  SUMO is running.")
    except BaseException as e: START_ERROR = repr(e); print("  SUMO failed to start:", e)

def explain(question):
    key = os.environ.get("OPENAI_API_KEY")
    if not key: return None
    st = sim.state()
    try: compare = json.load(open(os.path.join(WEB, "data", "compare.json")))
    except Exception: compare = {}
    ctx = {"plan": st["plan"], "time": st["period"], "live": st["metrics"], "recorded_benchmark": {p: compare.get(p, {}).get(st["period"]) for p in ("current", "sensor", "lumos")}}
    body = json.dumps({"model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"), "max_tokens": 160, "messages": [
        {"role": "system", "content": "You narrate a live traffic simulation of 3 real junctions on Phaya Thai Road, Bangkok (Phetchaburi, Si Ayutthaya, Yothi). "
         "Plans: current = fixed timer today; sensor = lights that react to queues; lumos = our computer-tested plan. Grades A (smooth) to F (jammed) come from the average wait per car. "
         "Answer in at most 2 short sentences, plain words, no jargon, always use the numbers."},
        {"role": "user", "content": json.dumps(ctx) + "\n\n" + (question or "What is happening now, and which plan works best?")[:300]}]}).encode()
    req = urllib.request.Request("https://api.openai.com/v1/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r: return json.load(r)["choices"][0]["message"]["content"].strip()
    except Exception as e:
        print("OpenAI failed:", type(e).__name__); return None

def debrief_summary(faults, totals):
    """Optional AI summary of the ride, grounded only in the fault list (never adds rules or numbers)."""
    key = os.environ.get("OPENAI_API_KEY")
    if not key: return None
    body = json.dumps({"model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"), "max_tokens": 160, "messages": [
        {"role": "system", "content": "You are a calm driving instructor giving a debrief after a motorbike ride in a Bangkok traffic simulation. "
         "Use ONLY the faults and totals in the JSON. Do not add rules, laws, fines, points or facts that are not in it. "
         "Fines are maximums: say 'up to'. If there are no faults, say the ride had no recorded faults. 3 short sentences, plain words."},
        {"role": "user", "content": json.dumps({"faults": faults, "totals": totals})}]}).encode()
    req = urllib.request.Request("https://api.openai.com/v1/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r: return json.load(r)["choices"][0]["message"]["content"].strip()
    except Exception as e:
        print("OpenAI failed:", type(e).__name__); return None

class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=WEB, **k)
    def log_message(self, *a): pass
    def send_json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urllib.parse.urlparse(self.path); q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if u.path.startswith("/api/") and sim is None:
            return self.send_json({"mode": "starting", "error": START_ERROR})
        if u.path == "/api/state":
            b = sim.cache; self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        if u.path == "/api/explain": return self.send_json({"text": explain(q.get("q"))})
        if u.path == "/api/drive":
            with sim.lock:
                if q.get("do") == "start" and q.get("route") in sim.eng.area.drive_routes:
                    from copilot import CoPilot
                    sim.drive = sim.drive or CoPilot(sim.eng)
                    if sim.drive.on_road(): sim.eng.c.vehicle.remove(sim.drive.vid)
                    sim.drive.start(q["route"]); sim.running = True
                if not sim.drive: return self.send_json({"ok": False, "error": "press Ride first"})
                try:
                    sim.drive.control(speed_kmh=q.get("speed"), dv_kmh=q.get("dv"), lane=q.get("lane"))
                except ValueError:
                    return self.send_json({"ok": False, "error": "bad number"}, 400)
                if q.get("do") == "stop":
                    if sim.drive.on_road(): sim.eng.c.vehicle.remove(sim.drive.vid)
                    sim.drive.finished = True
            sim.publish(); return self.send_json({"ok": True})
        if u.path == "/api/debrief":
            with sim.lock: d = sim.drive.state() if sim.drive else None
            if not d: return self.send_json({"faults": [], "totals": None, "summary": None})
            totals = {k: d[k] for k in ("fines_up_to_baht", "points_lost", "points_left", "suspended")}
            return self.send_json({"faults": d["faults"], "totals": totals, "summary": debrief_summary(d["faults"], totals) if q.get("ai") else None})
        if u.path == "/api/cmd":
            do = q.get("do")
            if do == "start": sim.running = True
            elif do == "pause": sim.running = False
            sim.publish()
            if "speed" in q: sim.speed = max(1, min(4, int(float(q["speed"]))))
            if "plan" in q and q["plan"] in ("current", "sensor", "lumos"):
                with sim.lock: sim.plan = q["plan"]; sim.eng.set_plan(q["plan"]); sim.eng.reset_stats()
            if "period" in q and q["period"] in ("am", "day", "pm") and q["period"] != sim.period:
                sim.period = q["period"]; sim.reset()
            if do == "restart": sim.reset()
            sim.publish(); return self.send_json({"ok": True})
        return super().do_GET()

if __name__ == "__main__":
    threading.Thread(target=boot, daemon=True).start()
    print(f"\n  Lumos running:  http://localhost:{PORT}\n  AI analyst: {'ON' if os.environ.get('OPENAI_API_KEY') else 'off'}\n")
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
