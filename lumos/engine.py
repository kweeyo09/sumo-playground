"""Lumos: a real street (from OpenStreetMap) simulated in SUMO. Phaya Thai Road, Bangkok is the default area.

An area is a folder with an area.json (street, junctions, traffic per time of day; see area.py).
Light plans on the area's signal junctions:
  current   : the fixed 120 s timer (one plan, all day, no coordination)
  sensor    : the same phases, but sensors stretch or cut each green (SUMO 'actuated')
  lumos     : camera-fed Lumos (camera.py) decides every second whether to keep or end each green
  lumos_old : sensor lights with computer-tuned limits (plans.py)

Benchmark: every junction gets a grade A-F from the average wait per car,
using the standard bands traffic engineers use for signalised junctions
(A <=10 s, B <=20, C <=35, D <=55, E <=80, F >80).
"""
import os, random, shutil, statistics as st
import xml.etree.ElementTree as ET
import traci

from area import Area, HERE

DEFAULT = Area()                 # Phaya Thai Road
NET, JUNCTIONS = DEFAULT.net, DEFAULT.junctions    # kept for older scripts
STEP = 0.5
GRADES = [(10, "A"), (20, "B"), (35, "C"), (55, "D"), (80, "E"), (1e9, "F")]
def grade(delay_s): return next(g for lim, g in GRADES if delay_s <= lim)

def sumo_binary(gui=False):
    name = "sumo-gui" if gui else "sumo"
    try:
        import sumo as _s
        for c in (os.path.join(_s.SUMO_HOME, "bin", name + ".exe"), os.path.join(_s.SUMO_HOME, "bin", name)):
            if os.path.exists(c): return c
    except ImportError:
        pass
    found = shutil.which(name)
    if found: return found
    raise SystemExit("Can't find SUMO. Run: python -m pip install eclipse-sumo traci")

class Engine:
    _nets = {}
    def __init__(self, plan="current", period="am", seed=1, label="live", plans_file=None, cam_params=None, area=None, roadworks=None):
        """area: an Area or a folder with area.json (default Phaya Thai). roadworks: name of a closure in area.json, or None."""
        self.area = area if isinstance(area, Area) else (Area(area) if area else DEFAULT)
        self.J = self.area.junctions
        self.plan, self.period, self.label, self.cam_params = plan, period, label, cam_params
        add = [plans_file if plans_file and f.endswith("plans.add.xml") else f for f in self.area.additional]
        routes = self.area.routes(period)
        cmd = [sumo_binary(), "-n", self.area.net, "-a", ",".join(add), "-r", ",".join(routes),
               "--step-length", str(STEP), "--lateral-resolution", "0.8", "--seed", str(seed),
               "--no-step-log", "true", "--no-warnings", "true", "--time-to-teleport", "180",
               "--ignore-route-errors", "true", "--pedestrian.model", "striping"]
        traci.start(cmd, label=label); self.c = traci.getConnection(label)
        # approach zone of each junction = its incoming roads plus the roads feeding them, up to ~250 m back,
        # so long queues that spill back still count towards that junction's grade
        import sumolib
        net = Engine._nets.get(self.area.net) or sumolib.net.readNet(self.area.net, withInternal=True); Engine._nets[self.area.net] = net
        self.net = net
        # the inside of each junction = the internal lanes its signals control (works for joined junctions too)
        self.inside = {tl: sorted({self.c.lane.getEdgeID(l[0][2]) for l in self.c.trafficlight.getControlledLinks(tl)
                                   if l and l[0][2] and not l[0][0].startswith(":")}) for tl, _ in self.J}
        self.incoming = {}
        for tl, _ in self.J:
            first = {self.c.lane.getEdgeID(l[0][0]) for l in self.c.trafficlight.getControlledLinks(tl) if l and not l[0][0].startswith(":")}
            zone, frontier = set(first), [(e, net.getEdge(e).getLength()) for e in first]
            while frontier:
                e, dist = frontier.pop()
                if dist >= 250 or net.getEdge(e).getFromNode().getType() == "traffic_light": continue   # stop at the junction behind
                for p in net.getEdge(e).getIncoming():
                    if p.getID() in zone or p.getFunction() != "" or not p.allows("passenger"): continue
                    zone.add(p.getID()); frontier.append((p.getID(), dist + p.getLength()))
            self.incoming[tl] = sorted(zone)
        # a road in two junctions' zones (close junctions): a stopped car there counts only for the junction it is heading to
        n_zones = {}
        for tl in self.incoming:
            for e in self.incoming[tl]: n_zones[e] = n_zones.get(e, 0) + 1
        self.shared = {e for e, k in n_zones.items() if k > 1}
        self.closed = self.area.close_lanes(self.c, roadworks)
        self.set_plan(plan); self.reset_stats()

    def set_plan(self, plan):
        self.plan = plan; self.ctrl = None
        for tl, _ in self.J: self.c.trafficlight.setProgram(tl, {"current": "0", "sensor": "sensor", "lumos": "0", "lumos_old": "lumos"}[plan])
        if plan == "lumos":            # camera-fed Lumos drives the normal phases itself (camera.py)
            from camera import CameraLumos
            from plans import phases
            self.ctrl = CameraLumos(self.c, self.net, [tl for tl, _ in self.J], phases(self.area.net), self.cam_params)

    def reset_stats(self):
        self.t0 = self.c.simulation.getTime()
        self.dep, self.stops, self.bus, self.bus_now = {}, [], [], {}
        self.halt_prev, self.nstop = {}, {}
        self.ped_wait = {}
        self.jq = {tl: {"stopped_s": 0.0, "seen": set(), "max_queue": 0} for tl, _ in self.J}
        self.speed_sum = 0.0; self.speed_n = 0; self.bus_sum = 0.0; self.bus_n = 0; self.teleports = 0

    def step(self):
        c = self.c; c.simulationStep(); t = c.simulation.getTime()
        if self.ctrl: self.ctrl.step(t)
        for v in c.simulation.getDepartedIDList(): self.dep[v] = t
        self.teleports += c.simulation.getStartingTeleportNumber()   # sanity check: a healthy street has ~0
        ids = c.vehicle.getIDList()
        for v in ids:
            h = c.vehicle.getSpeed(v) < 0.5
            if h and not self.halt_prev.get(v): self.nstop[v] = self.nstop.get(v, 0) + 1
            self.halt_prev[v] = h
        for v in c.simulation.getArrivedIDList():
            d0 = self.dep.pop(v, None); self.halt_prev.pop(v, None)
            if d0 is None or d0 < self.t0: self.nstop.pop(v, None); continue
            # time lost ~ waiting time + slow driving; use SUMO's own per-vehicle time loss when available
            self.stops.append(self.nstop.pop(v, 0))
        for v in c.simulation.getArrivedIDList():
            if v in self.bus_now: self.bus.append(self.bus_now.pop(v))
        if int(t * 2) % 4 == 0:     # buses: remember time lost so far (every 2 s), keep it when they leave
            for v in ids:
                if v.startswith("bus"): self.bus_now[v] = c.vehicle.getTimeLoss(v)
        # per-junction stopped delay (every step) -> average wait per car -> grade
        for tl, _ in self.J:
            J = self.jq[tl]; halted = 0
            for e in self.incoming[tl]:
                if e not in self.shared: halted += c.edge.getLastStepHaltingNumber(e); continue
                for v in c.edge.getLastStepVehicleIDs(e):
                    if c.vehicle.getSpeed(v) < 0.1:
                        nxt = c.vehicle.getNextTLS(v)
                        if nxt and nxt[0][0] == tl: halted += 1
            for e in self.inside[tl]: J["seen"].update(c.edge.getLastStepVehicleIDs(e))   # cars that went through
            J["stopped_s"] += halted * STEP; J["max_queue"] = max(J["max_queue"], halted)
        if int(t * 2) % 2 == 0:
            if ids: self.speed_sum += sum(c.vehicle.getSpeed(v) for v in ids) / len(ids); self.speed_n += 1
            for v in ids:
                if v.startswith("bus"): self.bus_sum += c.vehicle.getSpeed(v); self.bus_n += 1
            for p in c.person.getIDList():
                w = c.person.getWaitingTime(p)
                if w > 0: self.ped_wait[p] = max(self.ped_wait.get(p, 0), w)
        return t

    def metrics(self):
        out = {"junctions": []}
        for tl, name in self.J:
            J = self.jq[tl]
            n = len(J["seen"]); wait = 1.3 * J["stopped_s"] / max(1, n)   # stopped delay x 1.3 ~ total control delay
            out["junctions"].append({"name": name, "wait_s": round(wait, 1), "grade": grade(wait),
                                     "cars": n, "max_queue_cars": J["max_queue"]})
        # a junction almost no car went through has no meaningful wait: leave it out of the area average
        allw = [j["wait_s"] for j in out["junctions"] if j["cars"] >= 10] or [j["wait_s"] for j in out["junctions"]]
        out["corridor_wait_s"] = round(st.mean(allw), 1); out["corridor_grade"] = grade(out["corridor_wait_s"])
        out["stops_per_trip"] = round(st.mean(self.stops), 2) if self.stops else 0
        out["ped_wait_s"] = round(st.mean(self.ped_wait.values()), 1) if self.ped_wait else 0
        out["avg_speed_kmh"] = round(3.6 * self.speed_sum / max(1, self.speed_n), 1)
        out["minutes"] = round((self.c.simulation.getTime() - self.t0) / 60, 1)
        out["bus_speed_kmh"] = round(3.6 * self.bus_sum / max(1, self.bus_n), 1)
        out["teleports"] = self.teleports
        return out

    def snapshot(self, every=1):
        c = self.c; vs = []
        for v in c.vehicle.getIDList():
            x, y = c.vehicle.getPosition(v); tp = c.vehicle.getTypeID(v)
            k = "b" if tp == "bus" else ("y" if tp == "you" else tp[0])
            vs.append([round(x, 1), round(y, 1), round(c.vehicle.getAngle(v)), k, 1 if c.vehicle.getSpeed(v) < 0.5 else 0, v])
        ps = []
        for p in c.person.getIDList():
            x, y = c.person.getPosition(p); ps.append([round(x, 1), round(y, 1), 1 if c.person.getWaitingTime(p) > 0 else 0, p])
        lights = {}
        for tl, name in self.J:
            s = c.trafficlight.getRedYellowGreenState(tl)
            lights[name] = s
        return {"t": round(c.simulation.getTime(), 1), "v": vs, "p": ps, "l": lights}

    def close(self): self.c.close()
