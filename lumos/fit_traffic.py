"""Fit the traffic to the BMA counts on the current street (left-hand net).
    python fit_traffic.py            # writes veh_<p>.rou.xml, bus_<p>.rou.xml, counts_<p>.xml, turns_<p>.xml, ped.rou.xml

How (each step is a plain assumption you can change below):
  1. Cars per hour on each junction approach = median BMA count at the 4 nearest counted crossroads
     (Mor Leng, Makkasan, Pratunam, Din Daeng), Jan-Oct 2026. Busiest 2 approaches = "main road", the rest = "side road".
  2. BMA counts no motorbikes: we add 0.6 per 4-wheeler (so x1.6 vehicles; types.add.xml sets the 0.375 motorbike share).
  3. Phaya Thai and Phetchaburi get the main-road volume; Si Ayutthaya and Yothi get the side-road volume.
     OPEN QUESTION: BMA counts Si Ayutthaya directly at Mor Leng (~1.2 km east) at ~2,290 four-wheelers/h (7-9 am, 5 months).
     Giving it the main-road volume here (2,379 veh/h on 2 lanes) overloads the junction: 20 teleports and 12.8 km/h on a
     15-min am test, against TomTom's 20.9 km/h for Bangkok. So the side-road volume stays until someone checks the real lanes.
  4. BMA does not count turns. Every approach sends 15% left, 10% right (only where the turn is allowed, see turns.con.xml)
     and the rest straight on. These shares are an assumption.
  5. routeSampler picks real routes through the street that match these counts as closely as possible.
"""
import glob, os, statistics as st, subprocess, sys, collections
import openpyxl, sumolib

HERE = os.path.dirname(os.path.abspath(__file__))
NET = os.path.join(HERE, "street.net.xml")
TOOLS = os.path.join(os.environ.get("SUMO_HOME") or __import__("sumo").SUMO_HOME, "tools")
HOURS = {"am": 2, "day": 8, "pm": 2}
REF = ["หมอเหล็ง", "มักกะสัน", "ประตูน้ำ", "สะพานข้ามแยกสามเหลี่ยมดินแดง"]   # nearest counted crossroads
MOTO = 1.6
LEFT, RIGHT = 0.15, 0.10

# junction approaches: edge -> road class. Exits come from the built street, so banned turns (turns.con.xml) get no traffic.
APPROACH = {
    # Ratchathewi (Phaya Thai x Phetchaburi)
    "157801902#0": "main", "309100306#0": "main", "185059751#0": "main", "806664812#0": "main",
    # Si Ayutthaya
    "309100303": "main", "309100304#0": "main", "309100310#0": "side", "309100311#0": "side",
    # Yothi
    "479211731#0": "main", "152822796#0": "side",
}
TURN_JUNCTIONS = ["cluster_1700516924_1714885728_4087023894_4513866826", "cluster_3144129322_3144129323_360167257_66269499"]

def bma_reference(folder=os.path.join(HERE, "..", "Traffic volume data")):
    g = collections.defaultdict(lambda: collections.defaultdict(dict))
    for f in sorted(glob.glob(os.path.join(folder, "*.xlsx"))):
        month = os.path.basename(f)[:-5]; junc = road = None
        for r in openpyxl.load_workbook(f, data_only=True).worksheets[0].iter_rows(min_row=5, values_only=True):
            r = list(r) + [None] * 20
            if isinstance(r[0], (int, float)): junc = None                          # a new junction starts
            if r[1] and not str(r[1]).startswith("("): junc = str(r[1]).strip()     # name + survey date: 2 surveys in one month stay apart
            if r[2]: road = str(r[2]).strip()
            if r[3] and isinstance(r[4], (int, float)) and junc and junc.split("\n")[0].strip() in REF:
                p = "am" if "เช้า" in r[3] else ("pm" if "เย็น" in r[3] else "day")
                g[(month, junc)][road][p] = dict(total=r[10], bus=(r[6] or 0) + (r[7] or 0))
    out = {}
    for p in HOURS:
        main, side, bus = [], [], []
        for k in g:
            vols = sorted([(a[p]["total"] / HOURS[p], a[p]) for a in g[k].values() if p in a and isinstance(a[p]["total"], (int, float))], key=lambda x: -x[0])
            if len(vols) < 2: continue
            main += [vols[0][0], vols[1][0]]; side += [v for v, _ in vols[2:]] or [vols[-1][0]]
            bus += [a["bus"] / HOURS[p] for _, a in vols[:2]]
        out[p] = {"main": round(st.median(main)), "side": round(st.median(side)), "bus": round(st.median(bus), 1), "n": len(g)}
    return out

def turn_counts(net, ref_p):
    """edge -> exit counts for the two big junctions, from the approach volume and the turn shares"""
    rel = []
    for j in TURN_JUNCTIONS:
        node = net.getNode(j)
        for e in node.getIncoming():
            if e.getID() not in APPROACH: continue
            vol = ref_p[APPROACH[e.getID()]] * MOTO
            exits = {}
            for o, conns in e.getOutgoing().items():
                d = conns[0].getDirection()
                if d in "lsr": exits[o.getID()] = d
            share = {d: (LEFT if d == "l" else RIGHT if d == "r" else 0) for d in exits.values()}
            straight = 1 - sum(share.values())
            for o, d in exits.items():
                rel.append((e.getID(), o, round(vol * (share[d] if d != "s" else straight))))
    return rel

def candidates(net, starts, ends, through):
    """shortest route from every entry to every exit that uses each counted movement (a, b) or approach (a, None)"""
    out = set()
    for a, b in through:
        A = net.getEdge(a); B = net.getEdge(b) if b else None
        for s in starts:
            head = [s] if s == a else (net.getShortestPath(net.getEdge(s), A, vClass="passenger")[0] or [])
            if not head: continue
            for e in ends:
                last = B or A
                tail = [last] if e == last.getID() else (net.getShortestPath(last, net.getEdge(e), vClass="passenger")[0] or [])
                if not tail: continue
                ids = [x.getID() for x in head] + ([B.getID()] if B else []) + [x.getID() for x in tail]
                ids = [x for i, x in enumerate(ids) if i == 0 or x != ids[i - 1]]
                if len(set(ids)) == len(ids) and len(ids) > 1: out.add(" ".join(ids))
    return sorted(out)

def run(cmd): print(" ".join(cmd[:3]), "..."); subprocess.run(cmd, check=True)

def main():
    net = sumolib.net.readNet(NET)
    ref = bma_reference(); print("BMA reference (4-wheelers/h per approach):", ref)
    # candidate routes: many trips from the edge of the map to the edge of the map
    run([sys.executable, os.path.join(TOOLS, "randomTrips.py"), "-n", NET, "--fringe-factor", "max", "--vclass", "passenger",
         "--min-distance", "150", "-b", "0", "-e", "3000", "-p", "0.25", "--seed", "11", "--validate", "--remove-loops",
         "-o", os.path.join(HERE, "cand.trips.xml"), "-r", os.path.join(HERE, "cand.rou.xml")])
    # add routes through every counted turn and approach, so the fit is never short of options
    import xml.etree.ElementTree as ET
    rand = [v.find("route").get("edges").split() for v in ET.parse(os.path.join(HERE, "cand.rou.xml")).getroot().iter("vehicle")]
    starts, ends = sorted({r[0] for r in rand}), sorted({r[-1] for r in rand})
    through = [(a, b) for a, b, _ in turn_counts(net, ref["am"])] + [(a, None) for a in APPROACH]
    routes = sorted(set(candidates(net, starts, ends, through)) | {" ".join(r) for r in rand})
    with open(os.path.join(HERE, "cand.rou.xml"), "w", encoding="utf-8") as f:
        f.write("<routes>\n" + "".join(f'  <route id="c{i}" edges="{r}"/>\n' for i, r in enumerate(routes)) + "</routes>\n")
    print(f"{len(routes)} candidate routes from {len(starts)} entries to {len(ends)} exits")
    for p in HOURS:
        R = ref[p]
        with open(os.path.join(HERE, f"counts_{p}.xml"), "w", encoding="utf-8") as f:
            f.write(f'<data>\n  <!-- BMA median {p}: main {R["main"]}/h, side {R["side"]}/h four-wheelers, x{MOTO} for motorbikes -->\n')
            f.write(f'  <interval id="{p}" begin="0" end="3600">\n')
            for e, cls in APPROACH.items():
                f.write(f'    <edge id="{e}" entered="{round(R[cls] * MOTO)}"/>   <!-- {net.getEdge(e).getName()} ({cls}) -->\n')
            f.write("  </interval>\n</data>\n")
        with open(os.path.join(HERE, f"turns_{p}.xml"), "w", encoding="utf-8") as f:
            f.write(f'<data>\n  <!-- assumption: {int(LEFT*100)}% left, {int(RIGHT*100)}% right where allowed, rest straight -->\n')
            f.write(f'  <interval id="{p}" begin="0" end="3600">\n')
            for a, b, c in turn_counts(net, R): f.write(f'    <edgeRelation from="{a}" to="{b}" count="{c}"/>\n')
            f.write("  </interval>\n</data>\n")
        run([sys.executable, os.path.join(TOOLS, "routeSampler.py"), "-r", os.path.join(HERE, "cand.rou.xml"),
             "-d", os.path.join(HERE, f"counts_{p}.xml"), "-t", os.path.join(HERE, f"turns_{p}.xml"),
             "-o", os.path.join(HERE, f"veh_{p}.rou.xml"), "--optimize", "full", "--seed", "5",
             "--mismatch-output", os.path.join(HERE, f"cand.mismatch_{p}.xml"),
             "-a", 'type="mix" departLane="best" departSpeed="max"'])
        # buses: BMA buses per hour on a main approach, both ways along Phaya Thai
        period = round(3600 / max(R["bus"], 4))
        with open(os.path.join(HERE, f"bus_{p}.rou.xml"), "w", encoding="utf-8") as f:
            f.write(f'<routes>\n  <!-- buses per hour on Phaya Thai from BMA counts ({R["bus"]}/h, at least 4/h) -->\n'
                    f'  <flow id="busS" type="bus" begin="0" end="3600" period="{period}" from="835519383#1" to="806664808" departLane="best"/>\n'
                    f'  <flow id="busN" type="bus" begin="0" end="3600" period="{period}" from="150890448#0" to="223847145#2" departLane="best"/>\n</routes>\n')
    # people walking: random trips on the footpaths (same settings as before, rebuilt for the new street)
    run([sys.executable, os.path.join(TOOLS, "randomTrips.py"), "-n", NET, "--persons", "--prefix", "ped",
         "--trip-attributes", 'type="ped"', "--seed", "4", "--min-distance", "100", "--max-distance", "500", "--period", "6",
         "-e", "3600", "-o", os.path.join(HERE, "ped.trips.xml"), "-r", os.path.join(HERE, "ped.rou.xml")])

if __name__ == "__main__":
    main()
