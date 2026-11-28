"""Run one scenario of the Phaya Thai crossing model with TraCI.

Scenarios
  B0_today       unsignalised zebra, drivers do not yield (priority=false), 60 km/h
  S1_fixed       fixed-time pedestrian signal, 120 s cycle, no sensors
  S2_smart       sensor-actuated "smart crossing" (ped detectors + vehicle loops)
  S3_table       zebra + raised table / 30 km/h zone 60 m either side, no signal
  S4_smart_table smart crossing + raised table / 30 km/h zone

Usage: python run_scenario.py S2_smart [seed] [--record]
"""
import sys, os, json, math, random, csv
import traci

SCEN = sys.argv[1]
SEED = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 1
RECORD = "--record" in sys.argv
NET = {"B0_today": "zebra_60", "S1_fixed": "signal_60", "S2_smart": "signal_60",
       "S3_table": "zebra_30", "S4_smart_table": "signal_30",
       "S5_smart_dyn": "signal_60",          # vehicle-friendly: clearance ends when sensors see the crossing empty
       "S6_stagger": "stagger_60",           # two-stage crossing: each carriageway stops independently, median refuge
       "S7_stagger_table": "stagger_30"}[SCEN]
SIGNAL = NET.startswith("signal") or NET.startswith("stagger")
SMART = SCEN in ("S2_smart", "S4_smart_table", "S5_smart_dyn", "S6_stagger", "S7_stagger_table")
DYN = SCEN in ("S5_smart_dyn", "S6_stagger", "S7_stagger_table")
STAGGER = NET.startswith("stagger")
STEP, END, WARMUP = 0.5, int(os.environ.get("SIMEND", 3900)), 300
REC_FROM, REC_TO = 1800, 2400          # 10-minute window exported for the 3D viewer
OUT = f"out/{SCEN}_s{SEED}"
os.makedirs("out", exist_ok=True)
random.seed(SEED)

# signal states: 6 vehicle links + 1 crossing link
VEH_G, VEH_Y, ALL_R, PED_G = "GGGGGGr", "yyyyyyr", "rrrrrrr", "rrrrrrG"
LOOPS = [f"loop_{d}_{i}" for d in ("EB", "WB") for i in (1, 2, 3)]
PED_DETS = ["ped_S", "ped_N"]
WALKAREAS = (":C_w0", ":C_w1", ":C_w2")
CROSSINGS = (":C_c0", ":C_c1")

# pedestrian patience: red-light crossing starts after a median 22-49 s wait (Shanghai, TRB 2010).
# Each person draws a personal threshold (lognormal, median 35 s).
def patience():
    return random.lognormvariate(math.log(35), 0.5)

GUI = os.environ.get("SUMO_BIN", "sumo") == "sumo-gui"
cmd = [os.environ.get("SUMO_BIN", "sumo"), "-n", f"{NET}.net.xml", "-r", "demand.rou.xml", "-a", "sensors.add.xml",
       "--step-length", str(STEP), "--end", str(END), "--seed", str(SEED),
       "--lateral-resolution", "0.8", "--tripinfo-output", f"{OUT}_tripinfo.xml",
       "--collision.check-junctions", "true", "--collision.action", "warn",
       "--pedestrian.model", "striping", "--no-step-log", "true", "--no-warnings", "true",
       "--time-to-teleport", "300"]
if GUI: cmd += ["--start", "--delay", "100", "--gui-settings-file", "gui.view.xml"]
traci.start(cmd)
tls = "C"

class Half:
    """Pedestrian signal controller for one crossing (or one half of a staggered crossing).
    Fixed-time, sensor-actuated, or sensor-actuated with dynamic clearance."""
    def __init__(self, name, veh_idx, ped_idx, walk, clear):
        self.name, self.veh_idx, self.ped_idx, self.walk, self.clear = name, veh_idx, ped_idx, walk, clear
        self.phase, self.t_in, self.call_t, self.calls = "VEH_G", 0.0, None, 0
    def set(self, ph, t): self.phase, self.t_in = ph, t
    def links(self):
        v = {"VEH_G": "G", "VEH_Y": "y"}.get(self.phase, "r")
        return {i: v for i in self.veh_idx} | {self.ped_idx: "G" if self.phase == "PED_G" else "r"}
    def step(self, t, ped_waiting, ped_approach, ped_on_crossing, veh_gap):
        el = t - self.t_in
        if self.phase == "VEH_G":
            if not SMART:   # fixed time: 94 s vehicle green
                if el >= 94: self.set("VEH_Y", t)
                return
            if (ped_waiting or ped_approach) and self.call_t is None:
                self.call_t = t; self.calls += 1
            if self.call_t is not None and el >= 20:          # min vehicle green 20 s
                waited = t - self.call_t
                # switch on a gap in traffic (loops clear >= 2.5 s) or max ped wait 30 s
                if (veh_gap >= 2.5 and ped_waiting) or waited >= 30:
                    self.set("VEH_Y", t)
        elif self.phase == "VEH_Y" and el >= 3: self.set("ALL_R", t)
        elif self.phase == "ALL_R" and el >= 1: self.set("PED_G", t)
        elif self.phase == "PED_G" and el >= self.walk: self.set("PED_CLR", t)
        elif self.phase == "PED_CLR":
            if DYN:
                # sensors: release traffic as soon as the crossing is empty (min 2 s, safety cap clear+8 s)
                if (not ped_on_crossing and el >= 2) or el >= self.clear + 8: self.set("ALL_R2", t)
                return
            if SMART and ped_on_crossing and el >= self.clear and el < self.clear + 8:
                return
            if el >= self.clear: self.set("ALL_R2", t)
        elif self.phase == "ALL_R2" and el >= 1:
            self.set("VEH_G", t); self.call_t = None

NLINKS = 8 if STAGGER else 7
if STAGGER:   # links 0-2 westbound vehicles + 6 = north half (:C_c0); links 3-5 eastbound + 7 = south half (:C_c1)
    halves = {"N": Half("N", [0, 1, 2], 6, 5, 8), "S": Half("S", [3, 4, 5], 7, 5, 8)}
else:
    halves = {"X": Half("X", [0, 1, 2, 3, 4, 5], 6, 7 if SMART else 10, 12)}
def apply_tls():
    st = ["r"] * NLINKS
    for h in halves.values():
        for i, c in h.links().items(): st[i] = c
    traci.trafficlight.setRedYellowGreenState(tls, "".join(st))
def phase_label():
    if not SIGNAL: return "ZEBRA"
    if STAGGER: return "N:" + halves["N"].phase + "|S:" + halves["S"].phase
    return halves["X"].phase
def need_half(p, road):
    """which half a waiting pedestrian needs next"""
    if not STAGGER: return "X"
    north_bound = p.startswith("ped_S2N")
    if road == ":C_w1": return "S"
    if road == ":C_w0": return "N"
    return "N" if north_bound else "S"     # waiting on the median
if SIGNAL:
    apply_tls()
    traci.vehicletype.copy("ped", "ped_viol")
    traci.vehicletype.setParameter("ped_viol", "junctionModel.jmDriveAfterRedTime", "1000")
    traci.vehicletype.setColor("ped_viol", (255, 40, 40, 255))
ctrl = halves.get("X") or halves["S"]

thresh, violators = {}, set()
last_veh_seen = {l: 0.0 for l in LOOPS}
occ_veh, occ_ped = [], []      # crossing-zone occupancy logs for conflict analysis
frames, collisions = [], 0
ped_wait_log = {}

t = 0.0
while t < END:
    traci.simulationStep(); t = traci.simulation.getTime()
    # --- sensors ---
    for l in LOOPS:
        if traci.inductionloop.getLastStepVehicleNumber(l) > 0: last_veh_seen[l] = t
    gap_EB = t - max(last_veh_seen[l] for l in LOOPS[:3]); gap_WB = t - max(last_veh_seen[l] for l in LOOPS[3:])
    veh_gap = min(gap_EB, gap_WB)
    det = [traci.lanearea.getLastStepVehicleNumber(d) > 0 for d in PED_DETS] if SMART else [False, False]
    persons = traci.person.getIDList()
    waiting, on_cross, wait_half, cross_half = [], [], {}, {"N": False, "S": False, "X": False}
    for p in persons:
        e = traci.person.getRoadID(p)
        if e in WALKAREAS and traci.person.getWaitingTime(p) > 0:
            waiting.append(p); wait_half[p] = need_half(p, e)
        elif e in CROSSINGS:
            on_cross.append(p); cross_half["X"] = True
            cross_half["N" if e == ":C_c0" else "S"] = True
        if p not in thresh: thresh[p] = patience()
    for p in waiting:
        ped_wait_log[p] = max(ped_wait_log.get(p, 0), traci.person.getWaitingTime(p))
    # --- impatient pedestrians cross on red (signal scenarios) ---
    if SIGNAL:
        for p in waiting:
            h = halves[wait_half[p]]
            if h.phase != "PED_G" and traci.person.getWaitingTime(p) > thresh[p] and p not in violators:
                traci.person.setType(p, "ped_viol"); violators.add(p)
        for k, h in halves.items():
            hw = any(wait_half[p] == k for p in waiting)
            appr = det[0] if k == "S" else det[1] if k == "N" else any(det)
            gap = gap_EB if k == "S" else gap_WB if k == "N" else veh_gap
            h.step(t, hw, appr, cross_half[k], gap)
        apply_tls()
    collisions += len([c for c in traci.simulation.getCollisions()])
    # --- conflict logging: who is in the 4 m crossing strip (x 298-302) ---
    if t >= WARMUP:
        for p in on_cross:
            x, y = traci.person.getPosition(p); occ_ped.append((t, p, round(y, 2)))
        for v in traci.vehicle.getIDList():
            x, y = traci.vehicle.getPosition(v)       # front bumper position
            sp = traci.vehicle.getSpeed(v)
            # front bumper inside the 4 m crossing strip and actually moving (excludes cars queued at the line)
            if 298.0 <= x <= 302.0 and sp > 1.5:
                occ_veh.append((t, v, round(y, 2), round(sp, 2)))
    # --- record frames for the 3D viewer ---
    if RECORD and REC_FROM <= t < REC_TO:
        fr = {"t": round(t - REC_FROM, 1), "v": [], "p": []}
        for v in traci.vehicle.getIDList():
            x, y = traci.vehicle.getPosition(v)
            fr["v"].append([v, traci.vehicle.getTypeID(v)[0], round(x, 2), round(y, 2),
                            round(traci.vehicle.getAngle(v)), round(traci.vehicle.getSpeed(v), 1)])
        for p in persons:
            x, y = traci.person.getPosition(p)
            fr["p"].append([p, round(x, 2), round(y, 2), 1 if p in violators else 0, 1 if p in waiting else 0])
        fr["sig"] = phase_label()
        fr["loops"] = [1 if t - last_veh_seen[l] < 0.6 else 0 for l in LOOPS]
        fr["pdet"] = [traci.lanearea.getLastStepVehicleNumber(d) for d in PED_DETS] if SMART else [0, 0]
        fr["call"] = 1 if (SIGNAL and any(h.call_t is not None for h in halves.values())) else 0
        fr["nwait"] = len(waiting)
        frames.append(fr)
traci.close()

# ---------- post-processing ----------
# Conflict = vehicle passes the crossing strip within PET < 1.5 s of a pedestrian in the same lane band (±1.6 m)
def tefft(kmh):     # AAA Foundation (Tefft 2011) pedestrian fatality risk, logistic fit to published points
    return 1 / (1 + math.exp(-(kmh - 68.0) / 10.5))
by_t_ped = {}
for tp, p, y in occ_ped: by_t_ped.setdefault(round(tp * 2), []).append(y)
first_pass = {}
for tv, v, y, sp in occ_veh:
    if v not in first_pass: first_pass[v] = (tv, y, sp)
conflicts = []
for v, (tv, y, sp) in first_pass.items():
    best = None
    for dt in range(-3, 4):                     # ±1.5 s at 0.5 s steps
        for yp in by_t_ped.get(round(tv * 2) + dt, []):
            if abs(yp - y) <= 1.6:
                pet = abs(dt) * STEP
                if best is None or pet < best: best = pet
    if best is not None: conflicts.append((v, tv, best, sp * 3.6))
import xml.etree.ElementTree as ET
root = ET.parse(f"{OUT}_tripinfo.xml").getroot()
tl = [float(x.get("timeLoss")) for x in root.iter("tripinfo") if float(x.get("depart")) >= WARMUP]
pw = [float(w.get("timeLoss")) for pi in root.iter("personinfo") if float(pi.get("depart")) >= WARMUP
      for w in pi.iter("walk")]
pwait = [ped_wait_log[p] for p in ped_wait_log]
speeds_at_cross = [sp * 3.6 for (tv, y, sp) in first_pass.values()]
hours = (END - WARMUP) / 3600
res = {
    "scenario": SCEN, "seed": SEED,
    "veh_trips": len(tl), "veh_delay_mean_s": round(sum(tl) / max(1, len(tl)), 1),
    "ped_trips": len(pw), "ped_wait_mean_s": round(sum(pwait) / max(1, len(pwait)), 1),
    "ped_wait_p95_s": round(sorted(pwait)[int(0.95 * (len(pwait) - 1))], 1) if pwait else 0,
    "red_light_crossers": len(violators),
    "red_light_crossers_pct": round(100 * len(violators) / max(1, len(ped_wait_log) or len(pw)), 1),
    "mean_speed_at_crossing_kmh": round(sum(speeds_at_cross) / max(1, len(speeds_at_cross)), 1),
    "conflicts_PET_lt_1_5s_per_h": round(len(conflicts) / hours, 1),
    "serious_conflicts_PET_lt_0_5s_per_h": round(len([c for c in conflicts if c[2] <= 0.5]) / hours, 1),
    "fatality_risk_weighted_conflicts_per_h": round(sum(tefft(c[3]) for c in conflicts if c[2] <= 1.0) / hours, 3),
    "sumo_collisions_logged": collisions,
}
json.dump(res, open(f"{OUT}_kpi.json", "w"), indent=1)
with open(f"{OUT}_conflicts.csv", "w") as fh:
    fh.write("vehicle,time_s,pet_s,speed_kmh,fatality_risk_tefft\n")
    for v, tv, pet, kmh in conflicts:
        fh.write(f"{v},{tv},{pet},{kmh:.1f},{tefft(kmh):.4f}\n")
if RECORD:
    json.dump({"scenario": SCEN, "dt": STEP, "frames": frames}, open(f"out/{SCEN}_frames.json", "w"),
              separators=(",", ":"))
print(json.dumps(res))
