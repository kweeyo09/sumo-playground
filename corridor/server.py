"""Traffic Light Playground: live server.
Runs SUMO in the background, serves the web app, and lets a phone drive one car.

    pip install eclipse-sumo traci
    python server.py            (then open http://localhost:8000 ; phone: http://<laptop-ip>:8000/phone.html)
"""
import json, os, socket, threading, time, urllib.parse, urllib.request
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from engine import Engine

HERE = os.path.dirname(os.path.abspath(__file__))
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
PLAN_NAMES = {"today": "Today's lights (fixed timer)", "responsive": "Lights that look (sensors)", "ai": "Computer-planned lights (searched timings)"}
def explain(plan, level, metrics):
    key = os.environ.get("OPENAI_API_KEY")
    if not key: return None
    try: compare = json.load(open(os.path.join(WEB, "data", "compare.json")))
    except Exception: compare = {}
    prompt = (f"You explain a traffic simulation of 4 crossroads on Phaya Thai Road, Bangkok, to a 5-year-old and to judges at a hackathon. "
              f"Plan now running: {PLAN_NAMES.get(plan, plan)}. Time of day: {level}. Live numbers so far: {json.dumps(metrics)}. "
              f"Recorded comparison of all plans: {json.dumps(compare.get('today', {}).get(level))} (today), "
              f"{json.dumps(compare.get('responsive', {}).get(level))} (lights that look), {json.dumps(compare.get('ai', {}).get(level))} (computer-planned). "
              "In 3 short sentences with no jargon: say what is happening, which plan helps cars, buses and people most, and one trade-off. Use the numbers.")
    body = json.dumps({"model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"), "messages": [{"role": "user", "content": prompt}], "max_tokens": 180}).encode()
    req = urllib.request.Request("https://api.openai.com/v1/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.load(r)["choices"][0]["message"]["content"].strip()
    except Exception as e:
        print("OpenAI explain failed:", e); return None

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
        if u.path == "/api/state": return self.send_json(sim.state())
        if u.path == "/api/explain":
            st = sim.state(); return self.send_json({"text": explain(st["plan"], st["level"], st["metrics"])})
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
                if q.get("spawn") or not sim.eng.ego_state():
                    if q.get("spawn"): sim.eng.spawn_ego()
                sim.eng.drive(speed=float(q["kmh"]) / 3.6 if "kmh" in q else None, lane=q.get("lane"))
                st = sim.eng.ego_state()
            return self.send_json({"you": st, "running": sim.running})
        return super().do_GET()

if __name__ == "__main__":
    sim = Sim()
    print(f"\n  Traffic Light Playground running.\n  Laptop:  http://localhost:{PORT}\n  Phone:   http://{lan_ip()}:{PORT}/phone   (same Wi-Fi, or scan the QR code on the laptop screen)")
    print("  If Windows asks about the firewall, click Allow.")
    print("  AI explanations:", "ON (OPENAI_API_KEY found)" if os.environ.get("OPENAI_API_KEY") else "off (set OPENAI_API_KEY to turn on)", "\n")
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
