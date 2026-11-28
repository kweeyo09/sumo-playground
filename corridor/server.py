"""Traffic Light Playground: live server.
Runs SUMO in the background, serves the web app, and lets a phone drive one car.

    pip install eclipse-sumo traci
    python server.py            (then open http://localhost:8000 ; phone: http://<laptop-ip>:8000/phone.html)
"""
import json, os, socket, threading, time, urllib.parse, urllib.request
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from engine import Engine

HERE = os.path.dirname(os.path.abspath(__file__))

def load_env(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")):
    """Read KEY=value lines from corridor/.env (git-ignored) so the API key never lives in code."""
    if not os.path.exists(path): return
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1); os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
load_env()
WEB = os.path.join(HERE, "web")
PORT = int(os.environ.get("PORT", 8000))

class Sim:
    def __init__(self):
        self.lock = threading.Lock()
        self.running, self.speed, self.plan, self.level = False, 1.0, "today", "am"
        self.eng, self.snap, self.n = None, None, 0
        self.reset()
        threading.Thread(target=self.loop, daemon=True).start()
    def reset(self, plan=None):
        with self.lock:
            if self.eng: self.eng.close()
            self.plan = plan or self.plan
            self.n += 1
            self.eng = Engine(self.plan, label=f"live{self.n}", period=self.level)
            for _ in range(240): self.eng.step()            # 2 minutes warm-up so roads aren't empty
            self.eng.reset_stats()
            self.snap = self.eng.snapshot()
    def loop(self):
        while True:
            t0 = time.time()
            if self.running:
                with self.lock:
                    steps = max(1, int(self.speed))
                    for _ in range(steps): self.eng.step()
                    self.snap = self.eng.snapshot()
            time.sleep(max(0.0, 0.5 / max(1.0, self.speed if self.speed < 1 else 1) - (time.time() - t0)))
    def state(self):
        with self.lock:
            return {"mode": "live", "running": self.running, "plan": self.plan, "level": self.level, "speed": self.speed,
                    "snap": self.snap, "metrics": self.eng.metrics(), "you": self.eng.ego_state()}

sim = None

# ---------------- optional: plain-language explanation from OpenAI ----------------
# Put your key in an environment variable (never in the code or on GitHub):
#   Windows:  set OPENAI_API_KEY=sk-...   then   python server.py
# Without a key, the page falls back to a built-in explanation.
PLAN_NAMES = {"today": "Current lighting system (fixed timer)", "responsive": "Sensor lights (detectors stretch greens)", "ai": "Lumos lights (computer-tested green wave)"}
HISTORY = []          # last few metric snapshots, so the analyst can see trends
def explain(plan, level, metrics, crossroads=None, question=None):
    key = os.environ.get("OPENAI_API_KEY")
    if not key: return None
    try: compare = json.load(open(os.path.join(WEB, "data", "compare.json")))
    except Exception: compare = {}
    HISTORY.append({"minutes": metrics.get("minutes"), "avg_delay_s": metrics.get("avg_delay_s"), "max_queue_m": metrics.get("max_queue_m"),
                    "avg_speed_kmh": metrics.get("avg_speed_kmh")}); del HISTORY[:-6]
    system = ("You are a friendly Bangkok traffic engineer narrating a live SUMO simulation of 4 crossroads on Phaya Thai Road "
              "to hackathon judges and children. The screen shows crossroads 1 and 2. Plain words, no jargon, short sentences, always quote numbers. "
              "Traffic volumes come from Bangkok City Hall (BMA) counts; motorbikes and pedestrian numbers are estimates.")
    ctx = {"plan_running": PLAN_NAMES.get(plan, plan), "time_of_day": {"am": "7-9 am rush", "day": "daytime", "pm": "5-7 pm rush"}.get(level, level),
           "live_scores_so_far": metrics, "recent_trend": HISTORY, "each_crossroad_right_now": crossroads,
           "recorded_comparison_same_time_of_day": {k: compare.get(k, {}).get(level) for k in ("today", "responsive", "ai")}}
    ask = question or ("In 3 short sentences: what is happening right now, which crossroad is worst and why, "
                       "and one change to the lights that would help. Mention cars, buses or people where relevant.")
    body = json.dumps({"model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"), "max_tokens": 220,
                       "messages": [{"role": "system", "content": system},
                                    {"role": "user", "content": "Live data:\n" + json.dumps(ctx) + "\n\nQuestion: " + ask[:400]}]}).encode()
    req = urllib.request.Request("https://api.openai.com/v1/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)["choices"][0]["message"]["content"].strip()
    except Exception as e:
        print("OpenAI analysis failed:", e); return None

def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("8.8.8.8", 80)); ip = s.getsockname()[0]; s.close(); return ip
    except Exception: return "localhost"

class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=WEB, **k)
    def log_message(self, *a): pass
    def send_json(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store"); self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urllib.parse.urlparse(self.path); q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if sim is None and u.path.startswith("/api/"):
            return self.send_json({"mode": "starting", "snap": None, "error": START_ERROR})
        if u.path == "/api/state": return self.send_json(sim.state())
        if u.path == "/api/explain":
            st = sim.state()
            with sim.lock: cr = sim.eng.crossroads()
            return self.send_json({"text": explain(st["plan"], st["level"], st["metrics"], cr, q.get("q")),
                                   "ai": bool(os.environ.get("OPENAI_API_KEY"))})
        if u.path in ("/phone", "/p"):
            self.send_response(302); self.send_header("Location", "/phone.html"); self.end_headers(); return
        if u.path == "/api/info": return self.send_json({"phone_url": f"http://{lan_ip()}:{PORT}/phone.html"})
        if u.path == "/api/cmd":
            do = q.get("do")
            if do == "start": sim.running = True
            elif do == "pause": sim.running = False
            elif do == "restart": sim.reset(q.get("plan"));
            if "plan" in q and do != "restart":
                with sim.lock: sim.eng.set_plan(q["plan"]); sim.plan = q["plan"]; sim.eng.reset_stats()
            if "level" in q and q["level"] != sim.level:
                sim.level = q["level"]; sim.reset()          # new time of day = new real-count demand file
            if "speed" in q: sim.speed = float(q["speed"])
            return self.send_json({"ok": True})
        if u.path == "/api/drive":
            with sim.lock:
                if q.get("spawn") or "kmh" in q or "lane" in q:
                    sim.running = True                                  # tapping on the phone starts the traffic
                    if not sim.eng.ego_state(): sim.eng.spawn_ego()     # any button gives you a car if you don't have one
                sim.eng.drive(speed=float(q["kmh"]) / 3.6 if "kmh" in q else None, lane=q.get("lane"))
                st = sim.eng.ego_state()
            return self.send_json({"you": st, "running": sim.running})
        return super().do_GET()

START_ERROR = None
def boot_sim():
    global sim, START_ERROR
    try:
        sim = Sim(); print("  SUMO is running. Refresh the page if it still says RECORDED.")
    except BaseException as e:
        START_ERROR = repr(e); print("\n  SUMO FAILED TO START:", e, "\n  Fix: python -m pip install eclipse-sumo traci\n")

if __name__ == "__main__":
    threading.Thread(target=boot_sim, daemon=True).start()     # web page is reachable straight away; SUMO warms up behind it
    print(f"\n  Traffic Light Playground running.\n  Laptop:  http://localhost:{PORT}\n  Phone:   http://{lan_ip()}:{PORT}/phone   (same Wi-Fi, or scan the QR code on the laptop screen)")
    print("  If Windows asks about the firewall, click Allow.")
    print("  AI explanations:", "ON (OPENAI_API_KEY found)" if os.environ.get("OPENAI_API_KEY") else "off (add OPENAI_API_KEY=... to corridor/.env to turn on)", "\n")
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
