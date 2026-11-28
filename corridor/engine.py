"""Shared SUMO engine: start a run, switch plan, change demand, drive 'your car', collect plain-language metrics."""
import os, random, shutil, statistics as st
try:
    import traci
except ImportError:
    raise SystemExit("\n  Missing SUMO for Python. Run:  python -m pip install eclipse-sumo traci\n")

def sumo_binary(gui=False):
    """Find the SUMO program even when it isn't on PATH (common on Windows pip installs)."""
    name = "sumo-gui" if gui else "sumo"
    try:
        import sumo as _s                      # installed by `pip install eclipse-sumo`
        for cand in (os.path.join(_s.SUMO_HOME, "bin", name + ".exe"), os.path.join(_s.SUMO_HOME, "bin", name)):
            if os.path.exists(cand): return cand
    except ImportError:
        pass
    home = os.environ.get("SUMO_HOME")
    if home:
        for cand in (os.path.join(home, "bin", name + ".exe"), os.path.join(home, "bin", name)):
            if os.path.exists(cand): return cand
    found = shutil.which(name)
    if found: return found
    raise SystemExit("\n  Can't find SUMO. Run:  python -m pip install eclipse-sumo traci\n")

HERE = os.path.dirname(os.path.abspath(__file__))
TLS = ["J1", "J2", "J3", "J4"]
MAIN_IN = ["WJ1", "J1J2", "J2J3", "J3J4", "EJ4", "J4J3", "J3J2", "J2J1"]          # main-road approaches
LINK_LEN = {e: (300 if e not in ("WJ1", "EJ4") else 300) for e in MAIN_IN}
EXTRA = {"am": 0.0, "day": 0.0, "pm": 0.0}   # demand comes from real BMA counts per period (demand_<period>.rou.xml)
EB = "WJ1 J1J2 J2J3 J3J4 J4E".split(); WB = "EJ4 J4J3 J3J2 J2J1 J1W".split()

class Engine:
    def __init__(self, plan="today", gui=False, seed=1, label="live", period="am"):
        self.plan, self.level, self.label = plan, period, label
        cmd = [sumo_binary(gui), "-n", os.path.join(HERE, "corridor.net.xml"),
               "-r", os.path.join(HERE, f"demand_{period}.rou.xml"),
               "-a", os.path.join(HERE, "stops.add.xml") + "," + os.environ.get("PLANS_FILE", os.path.join(HERE, "plans.add.xml")),
               "--step-length", "0.5", "--lateral-resolution", "0.8", "--seed", str(seed),
               "--no-step-log", "true", "--no-warnings", "true", "--time-to-teleport", "240",
               "--pedestrian.model", "striping"]
        traci.start(cmd, label=label); self.c = traci.getConnection(label)
        self.rng = random.Random(seed)
        self.set_plan(plan)
        self.reset_stats()
        self.ego, self.ego_cmd, self.ego_n = None, {"speed": 13.9, "lane": None}, 0

    # ---------------- controls ----------------
    def set_plan(self, plan):
        self.plan = plan
        prog = {"today": "0", "responsive": "responsive", "ai": "ai"}[plan]
        for tl in TLS: self.c.trafficlight.setProgram(tl, prog)

    def set_level(self, level): self.level = level

    def reset_stats(self):
        self.t0 = self.c.simulation.getTime()
        self.depart, self.delay, self.stops, self.bus_delay = {}, [], [], []
        self.halt_prev, self.stopcount = {}, {}
        self.ped_wait, self.max_queue, self.spill_s, self.samples = {}, 0.0, 0.0, 0
        self.speed_sum, self.speed_n = 0.0, 0

    # ---------------- your car (phone) ----------------
    def spawn_ego(self):
        if self.ego and (self.ego in self.c.vehicle.getIDList() or self.ego in self.c.simulation.getPendingVehicles()):
            return                                   # already have a car (on the road or waiting to enter)
        self.ego_n += 1; vid = f"you_{self.ego_n}"
        self.c.route.add(f"r_{vid}", EB)
        # enter on the left of the main road as soon as there is a gap
        self.c.vehicle.add(vid, f"r_{vid}", typeID="you", departLane="free", departPos="base", departSpeed="0")
        self.ego, self.ego_cmd = vid, {"speed": 13.9, "lane": None}

    def drive(self, speed=None, lane=None):
        if speed is not None: self.ego_cmd["speed"] = max(0.0, min(22.0, float(speed)))
        if lane is not None: self.ego_cmd["lane"] = int(lane)

    def _apply_ego(self):
        if self.ego is None: return
        if self.ego not in self.c.vehicle.getIDList():
            if self.ego in self.c.simulation.getArrivedIDList(): self.ego = None   # finished the road
            return                                                                 # still waiting to enter
        try:
            self.c.vehicle.setSpeedMode(self.ego, 31)                  # still respects red lights and the car in front
            self.c.vehicle.setSpeed(self.ego, self.ego_cmd["speed"])
            if self.ego_cmd["lane"] is not None:
                cur = self.c.vehicle.getLaneIndex(self.ego)
                tgt = max(0, min(2, cur + self.ego_cmd["lane"]))
                if tgt != cur: self.c.vehicle.changeLane(self.ego, tgt, 3.0)
                self.ego_cmd["lane"] = None
        except Exception:
            pass

    def ego_state(self):
        if not self.ego: return None
        if self.ego not in self.c.vehicle.getIDList():
            return {"id": self.ego, "waiting_to_enter": True, "speed": 0, "target": round(self.ego_cmd["speed"] * 3.6), "lane": 0, "road": "", "light": None, "waited": 0}
        nxt = self.c.vehicle.getNextTLS(self.ego)
        light = {"dist": round(nxt[0][2]), "state": nxt[0][3]} if nxt else None
        return {"id": self.ego, "speed": round(self.c.vehicle.getSpeed(self.ego) * 3.6),
                "target": round(self.ego_cmd["speed"] * 3.6), "lane": self.c.vehicle.getLaneIndex(self.ego),
                "road": self.c.vehicle.getRoadID(self.ego), "light": light,
                "waited": round(self.c.vehicle.getAccumulatedWaitingTime(self.ego))}

    # ---------------- main step ----------------
    def step(self):
        c = self.c
        # extra/fewer cars for the busy-ness slider (base demand = normal)
        x = EXTRA.get(self.level, 0.0)
        if x > 0 and self.rng.random() < x * 2900 / 3600 * 0.5:   # 0.5 s steps
            d = self.rng.choice(["EB", "WB"]); vid = f"x{self.rng.randrange(10**9)}"
            c.vehicle.add(vid, d, typeID=self.rng.choice(["moto", "car", "car", "taxi"]), departLane="best", departSpeed="max")
        c.simulationStep()
        if x < 0:    # quiet: thin out newly departed vehicles
            for v in c.simulation.getDepartedIDList():
                if not v.startswith(("you", "EB_bus", "WB_bus")) and self.rng.random() < -x:
                    c.vehicle.remove(v)
        self._apply_ego()
        t = c.simulation.getTime()
        for v in c.simulation.getDepartedIDList(): self.depart[v] = t
        # stops: count transitions moving -> halted
        for v in c.vehicle.getIDList():
            h = c.vehicle.getSpeed(v) < 0.5
            if h and not self.halt_prev.get(v, False): self.stopcount[v] = self.stopcount.get(v, 0) + 1
            self.halt_prev[v] = h
        for v in c.simulation.getArrivedIDList():
            if v in self.depart:
                tl = c.simulation.getParameter(v, "device.tripinfo.timeLoss") if False else None
            self._arrived(v, t)
        # queues, every second
        if int(t * 2) % 2 == 0:
            self.samples += 1
            spill = False
            for e in MAIN_IN:
                q = c.edge.getLastStepHaltingNumber(e) / 3 * 6.5   # metres per lane, 3 lanes
                self.max_queue = max(self.max_queue, q)
                if q > LINK_LEN[e] * 0.85 and e not in ("WJ1", "EJ4"): spill = True
            if spill: self.spill_s += 1
            vs = [c.vehicle.getSpeed(v) for v in c.vehicle.getIDList()]
            if vs: self.speed_sum += sum(vs) / len(vs); self.speed_n += 1
        for p in c.person.getIDList():
            w = c.person.getWaitingTime(p)
            if w > 0: self.ped_wait[p] = max(self.ped_wait.get(p, 0), w)
        return t

    def _arrived(self, v, t):
        # delay = travel time - free-flow travel time (approx. route length / speed limit)
        dep = self.depart.pop(v, None); self.halt_prev.pop(v, None)
        if dep is None or dep < self.t0: return
        ff = self.ff.get(v.split(".")[0], None)
        if ff is None: return
        d = max(0.0, (t - dep) - ff)
        self.delay.append(d); self.stops.append(self.stopcount.pop(v, 0))
        if "_bus" in v: self.bus_delay.append(d)

    ff = {}   # free-flow times per flow id, filled at import (main road: 1500 m at ~16.7 m/s)

    def metrics(self):
        d = sorted(self.delay)
        p95 = d[int(0.95 * (len(d) - 1))] if d else 0
        mins = (self.c.simulation.getTime() - self.t0) / 60
        return {"cars_finished": len(d),
                "avg_delay_s": round(st.mean(d), 1) if d else 0,
                "p95_delay_s": round(p95, 1),
                "stops_per_trip": round(st.mean(self.stops), 2) if self.stops else 0,
                "max_queue_m": round(self.max_queue),
                "spillback_pct": round(100 * self.spill_s / max(1, self.samples), 1),
                "bus_delay_s": round(max(0, st.mean(self.bus_delay) - 40), 1) if self.bus_delay else 0,   # minus 2 x 20 s planned stops
                "ped_wait_s": round(st.mean(self.ped_wait.values()), 1) if self.ped_wait else 0,
                "avg_speed_kmh": round(3.6 * self.speed_sum / max(1, self.speed_n), 1),
                "minutes": round(mins, 1)}

    # ---------------- snapshot for the web map ----------------
    VIEW_X = (110, 790)       # only send what's on screen (crossroads 1 and 2) to keep the web page fast

    def snapshot(self):
        c = self.c; x0, x1 = self.VIEW_X
        vs = []
        for v in c.vehicle.getIDList():
            x, y = c.vehicle.getPosition(v)
            if not (x0 <= x <= x1): continue
            k = "y" if v.startswith("you") else ("b" if "_bus" in v else c.vehicle.getTypeID(v)[0])
            vs.append([round(x, 1), round(y, 1), round(c.vehicle.getAngle(v)), k, 1 if c.vehicle.getSpeed(v) < 0.5 else 0, v])
        ps = []
        for p in c.person.getIDList():
            x, y = c.person.getPosition(p)
            if x0 <= x <= x1: ps.append([round(x, 1), round(y, 1), 1 if c.person.getWaitingTime(p) > 0 else 0, p])
        lights = {}
        for tl in ("J1", "J2"):
            s = c.trafficlight.getRedYellowGreenState(tl)
            main = s[4:9]; side = s[0:4]
            col = lambda z: "g" if "G" in z or "g" in z else ("y" if "y" in z else "r")
            lights[tl] = [col(main), col(side), "g" if (s[19] == "G" or s[21] == "G") else "r"]
        return {"t": round(c.simulation.getTime(), 1), "v": vs, "p": ps, "l": lights}

    def crossroads(self):
        """Per-crossroad snapshot in plain terms: cars stopped on each approach and the light colours."""
        c = self.c; out = {}
        appr = {"J1": ("WJ1", "J2J1", "N1J1", "S1J1"), "J2": ("J1J2", "J3J2", "N2J2", "S2J2"),
                "J3": ("J2J3", "J4J3", "N3J3", "S3J3"), "J4": ("J3J4", "EJ4", "N4J4", "S4J4")}
        for i, (tl, (w, e, n, s_)) in enumerate(appr.items(), 1):
            st_ = c.trafficlight.getRedYellowGreenState(tl)
            out[f"crossroad_{i}"] = {"cars_stopped_from_west": c.edge.getLastStepHaltingNumber(w), "cars_stopped_from_east": c.edge.getLastStepHaltingNumber(e),
                                     "cars_stopped_side_north": c.edge.getLastStepHaltingNumber(n), "cars_stopped_side_south": c.edge.getLastStepHaltingNumber(s_),
                                     "main_road_light": "green" if any(x in st_[4:9] for x in "Gg") else "red/amber",
                                     "people_waiting": sum(1 for p in c.person.getIDList() if c.person.getWaitingTime(p) > 0 and c.person.getRoadID(p).startswith(f":{tl}"))}
        return out

    def close(self): self.c.close()

# free-flow times (s) for metric 'delay'
for d in ("EB", "WB"):
    for t, sp in (("moto", 16.67 * 1.1), ("car", 16.67 * 1.05), ("taxi", 16.67 * 1.08), ("bus", 16.67 * 0.9)):
        Engine.ff[f"{d}_{t}"] = 1500 / sp
for i in range(1, 5):
    for side in "NS":
        for k in range(3):
            Engine.ff[f"side_{side}{i}_{k}"] = 180 / 11.1 + (1500 - [300, 600, 900, 1200][i - 1] if k == 0 else [300, 600, 900, 1200][i - 1] if k == 1 else 180) / 16.67
