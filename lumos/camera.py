"""Camera-fed Lumos: a traffic-light brain that uses what a camera on the pole can see.

A stop-line sensor (the 'Sensor' plan) only knows "a car just passed". A camera sees more:
  1. the whole queue on every road, up to ~250 m back
  2. cars on their way from the previous junction (a platoon arriving in the next few seconds)
  3. whether the road AFTER the junction is full (green into a blocked road is wasted)
  4. whether anyone is actually waiting to cross on foot

Every second, for each junction, Lumos decides: keep this green, or move on.
In SUMO the "camera" is read from the simulation (positions, speeds, people); in real life the
same numbers come from a vehicle/person detector (e.g. YOLO + tracking) running on the CCTV feed.
"""
import sumolib

P = dict(
    min_green=8,       # s: never flash a green shorter than this
    max_main=90,       # s: longest green for the main road
    max_side=60,       # s: longest green for the side road
    arrive_m=50,       # m: a moving car this close reaches the line in ~4 s -> worth holding green for
    pressure=2,        # end green when the red road has this many times more cars waiting (+2)
    fair_wait=100,     # s: if someone on red has waited this long, end the green
    jam=0.75,          # exit road this full = blocked
    mode="queue",      # "queue": compare queues; "pressure": max-pressure (queue in minus queue already on the exit roads)
    margin=3,          # pressure mode: switch when another green has this many more cars of pressure
)

def is_long_green(dur, state): return dur >= 20 and any(ch in "Gg" for ch in state)

class CameraLumos:
    def __init__(self, conn, net, tls_ids, programs, params=None):
        self.p = dict(P, **(params or {})); self.c, self.tls = conn, []
        for tl in tls_ids:
            links = conn.trafficlight.getControlledLinks(tl)
            phases = programs[tl]
            veh = [i for i, l in enumerate(links) if l and not l[0][0].startswith(":")]
            walk = sorted({conn.lane.getEdgeID(l[0][0]) for l in links if l and l[0][0].startswith(":")})
            appr_of = {i: conn.lane.getEdgeID(links[i][0][0]) for i in veh}
            out_of = {i: conn.lane.getEdgeID(links[i][0][1]) for i in veh}
            longs = [k for k, (d, s) in enumerate(phases) if is_long_green(d, s)]
            served = {k: {appr_of[i] for i in veh if phases[k][1][i] == "G"} for k in longs}
            exits = {k: {out_of[i] for i in veh if phases[k][1][i] == "G"} for k in longs}
            ped_only = [k for k, (d, s) in enumerate(phases) if not any(s[i] in "Gg" for i in veh) and "G" in s]
            # camera view: each approach road plus the roads feeding it, up to 250 m back; remember distance to the stop line
            view = {}
            for a in {appr_of[i] for i in veh}:
                zone, frontier = {a: 0.0}, [a]
                while frontier:
                    e = frontier.pop(); E = net.getEdge(e); d = zone[e] + E.getLength()
                    if d >= 250 or E.getFromNode().getType() == "traffic_light": continue
                    for p in E.getIncoming():
                        if p.getID() in zone or p.getFunction() != "" or not p.allows("passenger"): continue
                        zone[p.getID()] = d; frontier.append(p.getID())
                view[a] = zone
            self.tls.append(dict(id=tl, phases=phases, longs=longs, served=served, exits=exits, ped_only=ped_only,
                                 walk=walk, view=view, phase=None, since=0.0,
                                 # main road = the long green that serves the most lanes
                                 main=max(longs, key=lambda k: sum(conn.edge.getLaneNumber(e) for e in served[k])) if longs else None))
        self.last = -1

    # ---- what the camera sees ----
    def look(self, approaches, T):
        c = self.c; queue = arriving = 0; longest = 0.0
        for a in approaches:
            for e, off in T["view"][a].items():
                L = c.lane.getLength(e + "_0")
                for v in c.edge.getLastStepVehicleIDs(e):
                    if c.vehicle.getSpeed(v) < 0.5:
                        queue += 1; longest = max(longest, c.vehicle.getWaitingTime(v))
                    elif off + L - c.vehicle.getLanePosition(v) < self.p["arrive_m"]:
                        arriving += 1
        return queue, arriving, longest

    def exit_queue(self, edges):
        return sum(self.c.edge.getLastStepHaltingNumber(e) for e in edges)

    def pressure(self, T, k):
        q, a, _ = self.look(T["served"][k], T)
        return q + a - self.exit_queue(T["exits"][k])

    def exit_blocked(self, edges):
        c = self.c; fr = []
        for e in edges:
            n = c.edge.getLaneNumber(e); L = c.lane.getLength(e + "_0")
            fr.append(c.edge.getLastStepHaltingNumber(e) * 7.5 / max(7.5, n * L))
        return bool(fr) and min(fr) > self.p["jam"]          # every exit of this green is jammed

    def people_waiting(self, T):
        c = self.c
        return any(c.person.getWaitingTime(p) > 0 for w in T["walk"] for p in c.edge.getLastStepPersonIDs(w))

    # ---- decide ----
    def step(self, t):
        if t - self.last < 1.0: return
        self.last = t; c = self.c
        for T in self.tls:
            k = c.trafficlight.getPhase(T["id"])
            if k != T["phase"]:
                T["phase"], T["since"] = k, t
                if k in T["ped_only"] and not self.people_waiting(T):
                    c.trafficlight.setPhaseDuration(T["id"], 0)            # nobody on the kerb: skip the walk-only phase
                continue
            if k not in T["longs"]: continue
            el = t - T["since"]
            p = self.p
            if el < p["min_green"]: c.trafficlight.setPhaseDuration(T["id"], 2); continue
            others = set().union(*[T["served"][j] for j in T["longs"] if j != k]) - T["served"][k]
            gq, ga, _ = self.look(T["served"][k], T)
            rq, _, rwait = self.look(others, T)
            cap = p["max_main"] if k == T["main"] else p["max_side"]
            if p["mode"] == "pressure":
                mine = self.pressure(T, k)
                theirs = max((self.pressure(T, j) for j in T["longs"] if j != k), default=-1e9)
                end = (el >= cap or (rq > 0 and self.exit_blocked(T["exits"][k])) or (rwait > p["fair_wait"] and el >= 20)
                       or (el >= p["min_green"] and theirs > mine + p["margin"]))
                c.trafficlight.setPhaseDuration(T["id"], 0 if end else 2); continue
            end = (el >= cap
                   or (rq > 0 and gq + ga == 0)                            # this road is empty, the other has cars
                   or (rq > 0 and self.exit_blocked(T["exits"][k]))        # green into a full road helps nobody
                   or (rwait > p["fair_wait"] and el >= 20)                # don't make anyone wait forever
                   or (el >= 15 and rq >= p["pressure"] * (gq + ga) + 2))  # the other road needs it more
            c.trafficlight.setPhaseDuration(T["id"], 0 if end else 2)
