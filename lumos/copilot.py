"""Driving co-pilot: you ride a motorbike (type 'you') through the live simulation, an instructor talks you
through the street, and every fault is written down against the Thai rule it breaks.

The instructor only uses what the simulation knows (TraCI): the next light and how far it is, people on the
crossings ahead, your speed against the limit, and the next junction's name.

Rules are from news reports checked on 29 Nov 2026 (Thai PBS World, Bangkok Post, Thairath, Nation Thailand,
Thaiger), not from the official text yet, so fines are shown as "up to".
"""
import math

LICENCE_POINTS = 12          # losing all 12 = 90-day suspension
RULES = {
    "red_light": dict(title="Ran a red light", fine=4000, points=2,
                      law="Land Traffic Act B.E. 2522 s.22(2): stop behind the stop line on red"),
    "zebra_people": dict(title="Didn't stop for people on a zebra crossing", fine=4000, points=1,
                         law="Stop at least 3 m before a crossing when people are on it"),
    # UNSURE (checked 1 Dec 2026): 500 baht is the 1979 Act's figure for s.57 (no stopping on or within 3 m of a crossing).
    # A Cofact fact-check says the 13th amendment (2022) raised it to 2,000 via s.148; no other source confirmed it,
    # and the Royal Gazette PDF couldn't be fetched. Check the official text before changing or showing it as legal fact.
    "zebra_stopped": dict(title="Stopped on the crossing", fine=500, points=0,
                          law="Land Traffic Act s.57: don't stop on a pedestrian crossing"),
    "speeding": dict(title="Speeding", fine=4000, points=1,
                     law="60 km/h on Bangkok roads (all but 13) from 24 Dec 2024; s.67"),
    # Driving against traffic (up to 2,000 baht) can't happen here: SUMO only lets vehicles drive the right way.
}
SPEED_MODE = 7 | 64   # 7 = keep a safe gap but ignore red lights and right of way; +64 = ignore the speed limit, so speeding is possible

def _dist_to_shape(p, shape):
    best = 1e9
    for (x1, y1), (x2, y2) in zip(shape, shape[1:]):
        dx, dy = x2 - x1, y2 - y1; L = dx * dx + dy * dy
        t = 0 if L == 0 else max(0, min(1, ((p[0] - x1) * dx + (p[1] - y1) * dy) / L))
        best = min(best, math.hypot(p[0] - x1 - t * dx, p[1] - y1 - t * dy))
    return best

def clock(sim_t, start="07:00"):
    h, m = map(int, start.split(":")); s = h * 3600 + m * 60 + int(sim_t)
    return f"{s // 3600 % 24:02d}:{s // 60 % 60:02d}:{s % 60:02d}"

class CoPilot:
    def __init__(self, engine):
        self.e, self.c, self.area = engine, engine.c, engine.area
        self.names = dict(engine.J)
        self.limit = self.area.speed_limit
        # zebra crossings at every graded junction: id -> (junction name, centre line, width)
        self.cross = {}
        for e in engine.net.getEdges(withInternal=True):
            if e.getFunction() == "crossing":
                node = e.getID()[1:].rsplit("_c", 1)[0]
                if node in self.names:
                    ln = e.getLanes()[0]; self.cross[e.getID()] = (self.names[node], ln.getShape(), ln.getWidth())
        self.vid, self.n = None, 0
        self.faults, self.finished, self.msg, self.key = [], False, "", ""

    # ---------- you ----------
    def start(self, key):
        r = self.area.drive_routes[key]
        self.n += 1; self.vid = f"you_{self.n}"; rid = f"route_{self.vid}"
        self.c.route.add(rid, self.c.simulation.findRoute(r["from"], r["to"], vType="you").edges)
        self.c.vehicle.add(self.vid, rid, typeID="you", departLane="best", departPos="base", departSpeed="0")
        self.route_label, self.target = r["label"], 30 / 3.6
        self.faults, self.finished, self.msg = [], False, "Get ready. Ride on the left and watch the lights."
        self.lane_req, self.fast_since, self.slow_since, self.flagged, self.prev_road, self.last_tls, self.started = None, None, None, set(), None, None, None
        self.key = "start"

    def control(self, speed_kmh=None, dv_kmh=None, lane=None):
        if speed_kmh is not None: self.target = max(0.0, min(90.0, float(speed_kmh))) / 3.6
        if dv_kmh is not None: self.target = max(0.0, min(90 / 3.6, self.target + float(dv_kmh) / 3.6))
        if lane is not None: self.lane_req = int(lane)

    def on_road(self): return self.vid is not None and self.vid in self.c.vehicle.getIDList()

    # ---------- every simulation step ----------
    def step(self):
        if self.vid is None or self.finished: return
        c, v = self.c, self.vid
        if not self.on_road():
            if v in c.simulation.getArrivedIDList() or (self.started and v not in c.simulation.getPendingVehicles()):
                self.finished = True; self.key, self.msg = "end", "You've reached the end of the road. Here is your debrief."
            return
        t = c.simulation.getTime(); self.started = self.started or t
        c.vehicle.setSpeedMode(v, SPEED_MODE); c.vehicle.setSpeed(v, self.target)
        if self.lane_req:
            # lane 0 is the kerb in a left-hand street: left = towards the kerb
            road, cur = c.vehicle.getRoadID(v), c.vehicle.getLaneIndex(v)
            tgt = cur + self.lane_req
            if not road.startswith(":") and 0 <= tgt < c.edge.getLaneNumber(road):
                allowed = c.lane.getAllowed(f"{road}_{tgt}")             # empty = everyone; footpaths list pedestrians only
                if not allowed or "motorcycle" in allowed: c.vehicle.changeLane(v, tgt, 3.0)
            self.lane_req = None
        pos, speed, road = c.vehicle.getPosition(v), c.vehicle.getSpeed(v), c.vehicle.getRoadID(v)
        nxt = c.vehicle.getNextTLS(v)
        light = nxt[0] if nxt else None                     # (tls id, link index, distance, state)
        # red light: you cross the stop line into the junction while your signal is red
        # (only the signal's own junction counts, not a give-way merge on the way to it)
        if self.last_tls and road.startswith(":" + self.last_tls[0] + "_") and self.prev_road and not self.prev_road.startswith(":"):
            tl, link = self.last_tls[0], self.last_tls[1]
            state = c.trafficlight.getRedYellowGreenState(tl)[link]
            if state in "rR": self.fault("red_light", t, self.names.get(tl, "a junction"), speed, "red")
        if light: self.last_tls = light
        self.prev_road = road
        # zebra crossings
        for cid, (jname, shape, width) in self.cross.items():
            d = _dist_to_shape(pos, shape)
            if d > width / 2 + 6: continue
            people = c.edge.getLastStepPersonIDs(cid)
            if people and speed > 1.5 and d < width / 2 + 3 and ("p", cid, self.n) not in self.flagged:
                self.flagged.add(("p", cid, self.n)); self.fault("zebra_people", t, jname, speed, light[3] if light else None)
            if speed < 0.3 and d < width / 2 and ("s", cid, self.n) not in self.flagged:
                self.flagged.add(("s", cid, self.n)); self.fault("zebra_stopped", t, jname, speed, light[3] if light else None)
        # speeding: over the limit for 2 s counts once; it counts again only after 10 s back under the limit
        if speed > self.limit + 0.3:
            self.fast_since, self.slow_since = self.fast_since or t, None
            if t - self.fast_since >= 2 and "speed" not in self.flagged:
                self.flagged.add("speed"); self.fault("speeding", t, self.names.get(light[0], "") if light else "", speed, light[3] if light else None)
        else:
            self.fast_since = None; self.slow_since = self.slow_since or t
            if t - self.slow_since >= 10: self.flagged.discard("speed")
        self.key, self.msg = self.instruct(speed, light, pos)

    def fault(self, kind, t, junction, speed, light):
        R = RULES[kind]
        self.faults.append(dict(kind=kind, time=clock(t, self.e.area.periods[self.e.period].get("clock", "07:00")), junction=junction,
                                speed_kmh=round(speed * 3.6), light={"r": "red", "R": "red", "y": "amber", "Y": "amber", "g": "green", "G": "green"}.get(light, light),
                                rule=R["title"], law=R["law"], fine_baht=R["fine"], points=R["points"]))

    # ---------- the instructor ----------
    def people_ahead(self, tl, pos):
        for cid, (jname, shape, width) in self.cross.items():
            if jname == self.names.get(tl) and _dist_to_shape(pos, shape) < 70 and self.c.edge.getLastStepPersonIDs(cid): return True
        return False

    def instruct(self, speed, light, pos):
        """(key, text): the page speaks a line when its key changes, so the voice doesn't repeat every step"""
        lim = round(self.limit * 3.6)
        if light:
            tl, _, dist, state = light; j = self.names.get(tl, "the next junction"); d = int(round(dist, -1))
            if state in "rR" and dist < 80 and speed > 3: return f"red:{tl}", f"Red light at {j} in {d} metres. Slow down and stop behind the line."
            if state in "yY" and dist < 60: return f"amber:{tl}", f"Amber at {j}. Stop if you safely can."
            if dist < 70 and self.people_ahead(tl, pos): return f"people:{tl}", f"People on the crossing at {j}. Be ready to stop 3 metres before the zebra."
        if speed > self.limit + 0.3: return "fast", f"You're doing {round(speed * 3.6)}. The limit is {lim}. Ease off."
        if light:
            tl, _, dist, state = light; j = self.names.get(tl, "the next junction"); d = int(round(dist, -1))
            if state in "rR": return (f"wait:{tl}", f"Red at {j}. Wait behind the line until it turns green.") if speed < 1 else (f"redfar:{tl}", f"{j} is red, {d} metres ahead.")
            return f"green:{tl}", f"Green at {j}, {d} metres. Keep your speed steady."
        return "cruise", f"Keep left and keep under {lim}."

    # ---------- what the page shows ----------
    def state(self):
        if self.vid is None: return None
        s = {"id": self.vid, "route": self.route_label, "target_kmh": round(self.target * 3.6), "limit_kmh": round(self.limit * 3.6),
             "msg": self.msg, "say": self.key, "finished": self.finished, "faults": self.faults, "on_road": self.on_road()}
        s.update(self.totals())
        if s["on_road"]:
            c = self.c; x, y = c.vehicle.getPosition(self.vid); nxt = c.vehicle.getNextTLS(self.vid)
            s.update(speed_kmh=round(c.vehicle.getSpeed(self.vid) * 3.6), x=round(x, 1), y=round(y, 1), angle=round(c.vehicle.getAngle(self.vid)),
                     lane=c.vehicle.getLaneIndex(self.vid),
                     light={"junction": self.names.get(nxt[0][0], ""), "dist": round(nxt[0][2]), "state": nxt[0][3]} if nxt else None)
        return s

    def totals(self):
        pts = sum(f["points"] for f in self.faults)
        return {"fines_up_to_baht": sum(f["fine_baht"] for f in self.faults), "points_lost": pts,
                "points_left": max(0, LICENCE_POINTS - pts), "suspended": pts >= LICENCE_POINTS}
