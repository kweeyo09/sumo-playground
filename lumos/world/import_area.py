"""Import any road area from OpenStreetMap, then test light plans and road works on it before anything is built.

    python world/import_area.py --name heathrow --bbox -0.475,51.476,-0.430,51.488 --country GB \
        --title "A4 Bath Road" --place "Heathrow, London" --dft-la 66 --publish

Steps (each writes into world/areas/<name>/):
  1. fetch     OpenStreetMap roads in the box (Overpass)                              -> map.osm
  2. street    netconvert with the same options as build_street.sh; left-hand for
               left-driving countries; OSM turn bans re-applied on joined junctions  -> street.net.xml, turns.con.xml
  3. traffic   real counts where they exist (UK: DfT count points, directional AADF);
               otherwise random trips scaled by road size and a "busy" level           -> veh_<p>.rou.xml, types.add.xml, ped.rou.xml
  4. junctions every signal junction, named by its cross streets                      -> area.json
  5. scenarios road-works layouts on the busiest counted road (which lane is shut, how long) -> area.json "roadworks"
  6. publish   (--publish) benchmark every plan x layout, street drawing, replays       -> web/areas/<name>/  (page: ?area=<name>)

Assumptions are printed and stored in area.json["assumptions"], so the page and the report can show them.
"""
import argparse, json, math, os, subprocess, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

LUMOS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, LUMOS)
import sumolib  # noqa: E402

LEFT_HAND = {"GB", "IE", "TH", "JP", "AU", "NZ", "IN", "ID", "MY", "SG", "HK", "MO", "ZA", "KE", "UG", "TZ", "PK", "BD", "LK",
             "NP", "CY", "MT", "JM", "TT", "BS", "BB", "MU", "BN", "ZW", "ZM", "BW", "NA", "MZ", "MW", "SZ", "LS", "FJ", "PG"}
ROAD_TYPES = ["trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link", "tertiary", "tertiary_link", "unclassified"]
UA = {"User-Agent": "lumos-area-importer/1.0"}
# share of a day's traffic in one hour of each period (assumption: usual weekday profile, busiest hours ~8-9%)
PERIODS = {"am": dict(label="8–9 AM", clock="08:00", share=0.085), "day": dict(label="Daytime", clock="12:00", share=0.06),
           "pm": dict(label="5–6 PM", clock="17:00", share=0.09)}

def sumo_tool(name):
    import sumo
    return os.path.join(sumo.SUMO_HOME, "tools", name)

def sumo_bin(name):
    import sumo
    for c in (os.path.join(sumo.SUMO_HOME, "bin", name + ".exe"), os.path.join(sumo.SUMO_HOME, "bin", name)):
        if os.path.exists(c): return c
    return name

def get_json(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r: return json.load(r)
        except Exception as e:
            if i == tries - 1: raise
            print("  retry:", type(e).__name__); time.sleep(5 * (i + 1))

# ---------------- 1. fetch ----------------
def fetch_osm(bbox, path):
    if os.path.exists(path): print("1. using cached", path); return
    W, S, E, N = bbox
    # only the road types the street keeps, their nodes, and the turn-restriction relations on them (small and fast)
    kinds = "|".join(ROAD_TYPES)
    q = (f'[out:xml][timeout:180];way["highway"~"^({kinds})$"]({S},{W},{N},{E})->.w;'
         f'(.w;.w>;rel(bw.w)["type"="restriction"];);out body;')
    print("1. fetching OpenStreetMap roads (Overpass)...")
    mirrors = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
               "https://overpass.private.coffee/api/interpreter"]
    small = (E - W) * (N - S) <= 0.05                      # small box: the main OSM API is quickest (limit 0.25 sq degrees)
    for attempt in range(6):
        if small and attempt == 0:
            try:
                url = f"https://api.openstreetmap.org/api/0.6/map?bbox={W},{S},{E},{N}"
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=240) as r: data = r.read()
                if b"<osm" in data[:500]:
                    with open(path, "wb") as f: f.write(data)
                    print("   saved", len(data) // 1024, "KB from api.openstreetmap.org"); return
            except Exception as e:
                print(f"   api.openstreetmap.org: {type(e).__name__} {getattr(e, 'code', '')}, trying Overpass")
        url = mirrors[attempt % len(mirrors)]
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(), headers=UA)
            with urllib.request.urlopen(req, timeout=240) as r: data = r.read()
            if b"<osm" not in data[:500]: raise ValueError("not an OSM answer")
            with open(path, "wb") as f: f.write(data)
            print("   saved", len(data) // 1024, "KB from", url.split("/")[2]); return
        except Exception as e:
            print(f"   {url.split('/')[2]}: {type(e).__name__} {getattr(e, 'code', '')}, trying again"); time.sleep(5 * (attempt + 1))
        if attempt == 2:
            # fallback: the main OpenStreetMap API (small boxes only: up to 0.25 square degrees / 50,000 nodes)
            try:
                url = f"https://api.openstreetmap.org/api/0.6/map?bbox={W},{S},{E},{N}"
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=240) as r: data = r.read()
                if b"<osm" in data[:500]:
                    with open(path, "wb") as f: f.write(data)
                    print("   saved", len(data) // 1024, "KB from api.openstreetmap.org"); return
            except Exception as e:
                print(f"   api.openstreetmap.org: {type(e).__name__} {getattr(e, 'code', '')}")
    sys.exit("OpenStreetMap is not answering; try again later (needs internet).")

# ---------------- 2. street ----------------
def osm_turn_bans(osm, net_file, out):
    """OSM no_* turn restrictions -> <delete> connections on the built street.
    netconvert loses them when junctions.join merges the short links a restriction points at (found on Phaya Thai)."""
    net = sumolib.net.readNet(net_file)
    by_way = {}
    for e in net.getEdges():
        oid = e.getLanes()[0].getParam("origId") or e.getParam("origId") or e.getID().split("#")[0].lstrip("-")   # lanes carry the OSM way ids
        for w in oid.split(): by_way.setdefault(w, []).append(e)
    dels = set()
    for r in ET.parse(osm).getroot().iter("relation"):
        t = {x.get("k"): x.get("v") for x in r.iter("tag")}
        kind = t.get("restriction", "")
        if t.get("type") != "restriction" or not kind.startswith("no_"): continue    # conditional / vehicle-specific bans are skipped
        m = {x.get("role"): x.get("ref") for x in r.iter("member") if x.get("type") == "way"}
        for a in by_way.get(m.get("from"), []):
            for b in by_way.get(m.get("to"), []):
                if b in a.getOutgoing(): dels.add((a.getID(), b.getID(), r.get("id"), kind))
    with open(out, "w", encoding="utf-8") as f:
        f.write("<connections>\n  <!-- OSM turn bans, re-applied after junctions are joined (import_area.py) -->\n")
        for a, b, rid, kind in sorted(dels): f.write(f'  <delete from="{a}" to="{b}"/>  <!-- OSM rel {rid} {kind} -->\n')
        f.write("</connections>\n")
    return len(dels)

def build_street(osm, folder, bbox, lefthand):
    base, net = os.path.join(folder, "street_base.net.xml"), os.path.join(folder, "street.net.xml")
    lh = ["--lefthand"] if lefthand else []
    print(f"2. building the street ({'left' if lefthand else 'right'}-hand traffic)...")
    subprocess.run([sumo_bin("netconvert"), "--osm-files", osm, "--keep-edges.in-geo-boundary", ",".join(map(str, bbox)),
                    "--keep-edges.by-type", ",".join("highway." + t for t in ROAD_TYPES),
                    "--geometry.remove", "--junctions.join", "--junctions.join-dist", "15",
                    "--tls.guess-signals", "--tls.join", "--tls.discard-simple", "--tls.default-type", "static", "--tls.cycle.time", "120",
                    "--sidewalks.guess", "--sidewalks.guess.max-speed", "22", "--crossings.guess", "--walkingareas", "--no-turnarounds",
                    "--remove-edges.isolated", "--keep-edges.components", "1", "--output.street-names", "--output.original-names",
                    "--osm.all-attributes", "--osm.extra-attributes", "ref", "--proj.utm", "--no-warnings", "-o", base] + lh, check=True)
    n = osm_turn_bans(osm, base, os.path.join(folder, "turns.con.xml"))
    print(f"   {n} OSM turn bans re-applied")
    subprocess.run([sumo_bin("netconvert"), "-s", base, "--connection-files", os.path.join(folder, "turns.con.xml"), "--walkingareas",
                    "--tls.rebuild", "--tls.cycle.time", "120", "--no-warnings", "-o", net] + lh, check=True)
    os.remove(base)
    return net

# ---------------- 3. traffic ----------------
def heading(shape, p):
    """direction of travel (degrees, 0 = north) of the shape segment nearest p"""
    best = None
    for (x1, y1), (x2, y2) in zip(shape, shape[1:]):
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2; d = math.hypot(p[0] - mx, p[1] - my)
        if best is None or d < best[0]: best = (d, math.degrees(math.atan2(x2 - x1, y2 - y1)) % 360)
    return best[1]

def dft_counts(net, bbox, las):
    """DfT count points in the box -> [(edge, aadf, cp)], plus the vehicle mix. Latest year per point, directional AADF."""
    W, S, E, N = bbox; points = []
    for la in las:
        page = 1
        while True:
            d = get_json(f"https://roadtraffic.dft.gov.uk/api/count-points?filter%5Blocal_authority_id%5D={la}&page%5Bsize%5D=500&page%5Bnumber%5D={page}")
            points += [p for p in d["data"] if W <= float(p["longitude"]) <= E and S <= float(p["latitude"]) <= N]
            if page >= d.get("last_page", 1): break
            page += 1
    counts, mix, years = [], {"car": 0, "van": 0, "hgv": 0, "bus": 0, "moto": 0}, set()
    for p in points:
        if p["road_category"] not in ("PA", "TA", "PM", "TM", "B"): continue      # A and B roads only: minor-road points are estimates
        rows = get_json(f"https://roadtraffic.dft.gov.uk/api/average-annual-daily-flow-by-direction?filter%5Bcount_point_id%5D={p['count_point_id']}&page%5Bsize%5D=200")["data"]
        if not rows: continue
        year = max(r["year"] for r in rows); rows = [r for r in rows if r["year"] == year]
        x, y = net.convertLonLat2XY(float(p["longitude"]), float(p["latitude"]))
        near = [(e, d) for e, d in net.getNeighboringEdges(x, y, 60) if e.allows("passenger") and e.getParam("ref", "").replace(" ", "") == p["road_name"]]
        if not near: print(f"   count point {p['count_point_id']} ({p['road_name']}): no matching road nearby, skipped"); continue
        for r in rows:
            want = {"N": 0, "E": 90, "S": 180, "W": 270}.get(r["direction_of_travel"])
            if want is None: continue
            fit = [(abs((heading(e.getShape(), (x, y)) - want + 180) % 360 - 180), d, e) for e, d in near]
            fit = [f for f in fit if f[0] < 60]
            if not fit: continue
            e = min(fit, key=lambda f: (f[1], f[0]))[2]
            counts.append((e.getID(), r["all_motor_vehicles"], p["count_point_id"], p["road_name"], r["direction_of_travel"], year))
            mix["car"] += r["cars_and_taxis"]; mix["van"] += r["lgvs"]; mix["hgv"] += r["all_hgvs"]
            mix["bus"] += r["buses_and_coaches"]; mix["moto"] += r["two_wheeled_motor_vehicles"]; years.add(year)
    return counts, mix, years

def write_types(folder, mix):
    tot = sum(mix.values()) or 1
    p = {k: round(v / tot, 4) for k, v in mix.items()}
    with open(os.path.join(folder, "types.add.xml"), "w") as f:
        f.write(f'''<additional>
  <!-- vehicle mix from the counts: {p} -->
  <vTypeDistribution id="mix">
    <vType id="car" vClass="passenger" length="4.6" accel="2.6" decel="4.5" sigma="0.5" speedFactor="normc(1.0,0.1,0.8,1.3)" probability="{p['car']}"/>
    <vType id="van" vClass="delivery" length="5.5" accel="2.2" decel="4.5" sigma="0.5" speedFactor="normc(1.0,0.1,0.8,1.3)" probability="{p['van']}"/>
    <vType id="hgv" vClass="truck" length="12.0" accel="1.1" decel="4.0" sigma="0.5" speedFactor="normc(0.95,0.08,0.8,1.1)" probability="{p['hgv']}"/>
    <vType id="bus" vClass="bus" length="12.0" accel="1.2" decel="4.0" sigma="0.4" speedFactor="normc(0.9,0.08,0.7,1.1)" probability="{p['bus']}"/>
    <vType id="moto" vClass="motorcycle" length="2.2" width="0.8" accel="3.0" decel="6.0" sigma="0.5" latAlignment="arbitrary" probability="{p['moto']}"/>
  </vTypeDistribution>
  <vType id="you" vClass="motorcycle" length="2.2" width="0.8" accel="3.0" decel="6.0" sigma="0" color="255,79,216" latAlignment="center"/>
  <vType id="ped" vClass="pedestrian" speed="1.3" speedDev="0.2"/>
</additional>
''')
    return p

def candidates(folder, net_file):
    subprocess.run([sys.executable, sumo_tool("randomTrips.py"), "-n", net_file, "--fringe-factor", "max", "--vclass", "passenger",
                    "--min-distance", "200", "-b", "0", "-e", "4000", "-p", "0.2", "--seed", "11", "--validate", "--remove-loops",
                    "-o", os.path.join(folder, "cand.trips.xml"), "-r", os.path.join(folder, "cand.rou.xml")], check=True, capture_output=True)
    return os.path.join(folder, "cand.rou.xml")

def traffic(folder, net_file, net, bbox, las, busy):
    print("3. traffic...")
    assumptions = []
    counts, mix, years = dft_counts(net, bbox, las) if las else ([], {}, set())
    cand = candidates(folder, net_file)
    if counts:
        for c in counts: print(f"   DfT {c[2]} {c[3]} {c[4]}-bound {c[5]}: {c[1]} vehicles/day -> edge {c[0]}")
        types = write_types(folder, mix)
        assumptions += [f"Counts: DfT count points (annual average daily flow by direction, {', '.join(map(str, sorted(years)))}).",
                        "Busiest hour = 8.5% (am), 9% (pm) of the day's traffic; daytime hour = 6% (assumption).",
                        f"Vehicle mix from the same counts: {', '.join(f'{k} {round(v * 100)}%' for k, v in types.items())}."]
        edge_aadf = {}
        for e, aadf, *_ in counts: edge_aadf[e] = max(edge_aadf.get(e, 0), aadf)     # two points on one edge: keep the bigger
        for per, P in PERIODS.items():
            with open(os.path.join(folder, f"counts_{per}.xml"), "w") as f:
                f.write(f'<data>\n  <interval id="{per}" begin="0" end="3600">\n')
                for e, a in edge_aadf.items(): f.write(f'    <edge id="{e}" entered="{round(a * P["share"])}"/>\n')
                f.write("  </interval>\n</data>\n")
            subprocess.run([sys.executable, sumo_tool("routeSampler.py"), "-r", cand, "-d", os.path.join(folder, f"counts_{per}.xml"),
                            "-o", os.path.join(folder, f"veh_{per}.rou.xml"), "--optimize", "full", "--seed", "5",
                            "-a", 'type="mix" departLane="best" departSpeed="max"'], check=True, capture_output=True)
        # roads with no count point get a light background flow so they aren't empty
        assumptions.append("Roads without a count point: only the traffic that routes through them to the counted roads.")
    else:
        write_types(folder, {"car": 80, "van": 14, "hgv": 3, "bus": 1, "moto": 2})
        assumptions += [f"No counts here: random trips weighted by lanes and speed; busy level {busy} (= {round(busy * 2000)} vehicles/h entering).",
                        "Vehicle mix 80% cars, 14% vans, 3% lorries, 1% buses, 2% motorbikes (assumption)."]
        for per, P in PERIODS.items():
            rate = busy * 2000 * P["share"] / 0.085
            subprocess.run([sys.executable, sumo_tool("randomTrips.py"), "-n", net_file, "--fringe-factor", "10", "-L", "--speed-exponent", "1",
                            "--vclass", "passenger", "--min-distance", "200", "-b", "0", "-e", "3600", "-p", str(3600 / rate), "--seed", "5",
                            "--validate", "--trip-attributes", 'type="mix" departLane="best" departSpeed="max"',
                            "-o", os.path.join(folder, f"veh_{per}.trips.xml"), "-r", os.path.join(folder, f"veh_{per}.rou.xml")], check=True, capture_output=True)
    subprocess.run([sys.executable, sumo_tool("randomTrips.py"), "-n", net_file, "--persons", "--prefix", "ped", "--trip-attributes", 'type="ped"',
                    "--seed", "4", "--min-distance", "100", "--max-distance", "500", "--period", "10", "-e", "3600",
                    "-o", os.path.join(folder, "ped.trips.xml"), "-r", os.path.join(folder, "ped.rou.xml")], check=True, capture_output=True)
    assumptions.append("People walking: random trips on the footpaths, one every 10 s (assumption).")
    for f in os.listdir(folder):
        if f.startswith("cand.") or f.endswith(".trips.xml"): os.remove(os.path.join(folder, f))
    return counts, assumptions

# ---------------- 4. junctions ----------------
def edge_use(folder):
    """How many vehicles in the busiest-hour routes drive over each edge."""
    use = {}
    for r in sumolib.xml.parse_fast(os.path.join(folder, "veh_am.rou.xml"), "route", ["edges"]):
        for e in set(r.edges.split()): use[e] = use.get(e, 0) + 1
    return use

def pick_junctions(net, max_n, use):
    """The signal junctions the most traffic drives through (none without traffic), named by cross streets, west -> east."""
    out = []
    for tl in net.getTrafficLights():
        conns = tl.getConnections()
        through = sum(use.get(e.getID(), 0) for e in {c[0].getEdge() for c in conns})
        if through < 30: continue                                   # no real traffic goes through it: nothing to grade
        ins = {}
        for c in conns:
            e = c[0].getEdge()
            if e.getFunction() == "" and e.allows("passenger"):
                key = e.getName() or e.getParam("ref") or "unnamed road"; ins[key] = ins.get(key, 0) + e.getLaneNumber()
        names = [n for n, _ in sorted(ins.items(), key=lambda kv: -kv[1])][:2]
        x = sum(c[0].getShape()[-1][0] for c in conns) / len(conns)
        out.append((through, tl.getID(), " / ".join(names) if len(names) > 1 else (names[0] + " signals" if names else tl.getID()), x))
    out = sorted(out, reverse=True)[:max_n]
    seen = {}
    for _, _, name, _ in out: seen[name] = seen.get(name, 0) + 1     # two junctions with the same cross streets: number them
    res = sorted(out, key=lambda o: o[3])                         # west -> east, the way the map reads
    n2, final = {}, []
    for _, tid, name, _x in res:
        if seen[name] > 1: n2[name] = n2.get(name, 0) + 1; name = f"{name} ({n2[name]})"
        final.append([tid, name])
    return final

# ---------------- 5. road works ----------------
def drivable(e): return [l for l in e.getLanes() if l.allows("passenger")]

def roadworks(net, counts, junctions):
    """Lane closures on the approaches to the busiest graded junction on the busiest counted road:
    which lane is shut (nearside / offside) and which direction. One length (~400 m back from the junction): in the
    Heathrow test a 280 m and a 585 m closure gave identical results, because drivers merge as soon as they see it."""
    if not counts or not junctions: return [], None
    top = max(counts, key=lambda c: c[1]); ref = top[3]
    jids = {j[0] for j in junctions}
    best = None
    for tid, name in junctions:                                   # graded junction with the most traffic on that road
        node = net.getNode(tid) if net.hasNode(tid) else None
        if node is None: continue
        ins = [e for e in node.getIncoming() if e.getParam("ref", "").replace(" ", "") == ref and len(drivable(e)) >= 2]
        if len(ins) >= 1 and (best is None or len(ins) > len(best[2])): best = (tid, name, ins)
    if not best: return [], None
    tid, jname, ins = best
    def chain(e, metres):
        out, total = [], 0.0
        while e is not None and total < metres:
            if len(drivable(e)) >= 2: out.append(e); total += e.getLength()
            ups = [p for p in e.getIncoming() if p.getParam("ref", "").replace(" ", "") == ref and p.getFromNode().getID() not in jids
                   and abs((heading(p.getShape(), p.getShape()[-1]) - heading(e.getShape(), e.getShape()[0]) + 180) % 360 - 180) < 45]
            e = ups[0] if len(ups) == 1 and e.getFromNode().getID() not in jids else None
        return out, total
    def compass(e):
        h = heading(e.getShape(), e.getShape()[-1]); return ["northbound", "eastbound", "southbound", "westbound"][int(((h + 45) % 360) // 90)]
    res = []
    ins = sorted(ins, key=lambda e: -sum(c[1] for c in counts if c[0] == e.getID()) - e.getLaneNumber())
    for k, e in enumerate(ins[:2]):
        dirn = compass(e)
        for side, metres in (("nearside", 400), ("offside", 400)) if k == 0 else (("nearside", 400),):
            es, total = chain(e, metres)
            if not es: continue
            lanes = [(drivable(x)[0] if side == "nearside" else drivable(x)[-1]).getID() for x in es]
            res.append({"name": f"{dirn[:1]}b_{side}_{metres}", "label": f"{ref} {dirn}: {side} lane shut, {round(total)} m",
                        "lanes": lanes, "junction": jname})
    return res, jname

# ---------------- main ----------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True); ap.add_argument("--bbox", required=True, help="W,S,E,N in degrees")
    ap.add_argument("--country", required=True, help="2-letter code; decides left- or right-hand traffic")
    ap.add_argument("--title"); ap.add_argument("--place", default="")
    ap.add_argument("--dft-la", default="", help="UK only: DfT local authority ids to search for count points, e.g. 66 (Hillingdon)")
    ap.add_argument("--busy", type=float, default=1.0, help="no counts: 1.0 = about 2000 vehicles/h entering at the busiest hour")
    ap.add_argument("--junctions", type=int, default=5); ap.add_argument("--speed-limit", type=float, default=None)
    ap.add_argument("--publish", action="store_true", help="also run the benchmark and write the page files")
    ap.add_argument("--jobs", type=int, default=12)
    a = ap.parse_args()
    if not a.name.replace("_", "").replace("-", "").isalnum(): sys.exit("--name: letters, digits, - and _ only")
    bbox = [float(v) for v in a.bbox.split(",")]
    folder = os.path.join(LUMOS, "world", "areas", a.name); os.makedirs(folder, exist_ok=True)
    lefthand = a.country.upper() in LEFT_HAND
    osm = os.path.join(folder, "map.osm")
    fetch_osm(bbox, osm)
    net_file = build_street(osm, folder, bbox, lefthand)
    net = sumolib.net.readNet(net_file)
    counts, assumptions = traffic(folder, net_file, net, bbox, [x for x in a.dft_la.split(",") if x], a.busy)
    J = pick_junctions(net, a.junctions, edge_use(folder))
    print("4. junctions:", [j[1] for j in J])
    works, wj = roadworks(net, counts, J)
    print("5. road works layouts:", [w["label"] for w in works])
    import plans, json as _j
    best = _j.load(open(os.path.join(LUMOS, "lumos_search.json")))["best"]
    plans.write(lumos=best, path=os.path.join(folder, "plans.add.xml"), net=net_file)
    limit = a.speed_limit or (48 if a.country.upper() == "GB" else 50)          # GB: 30 mph urban default (assumption for the instructor)
    area = {"name": a.name, "title": a.title or a.name, "place": a.place, "country": a.country.upper(), "lefthand": lefthand,
            "speed_limit_kmh": limit, "net": "street.net.xml", "additional": ["types.add.xml", "plans.add.xml"], "junctions": J,
            "periods": {k: {"label": v["label"], "clock": v["clock"], "routes": [f"veh_{k}.rou.xml", "ped.rou.xml"]} for k, v in PERIODS.items()},
            "drive_routes": {}, "roadworks": works,
            "footer": "Real street from OpenStreetMap · " + ("traffic from DfT road traffic counts" if counts else "random traffic (no counts)") + " · simulated with SUMO",
            "bus_label": "Buses (part of the traffic mix)",
            "bbox": bbox, "assumptions": assumptions, "imported": time.strftime("%Y-%m-%d")}
    with open(os.path.join(folder, "area.json"), "w", encoding="utf-8") as f: json.dump(area, f, ensure_ascii=False, indent=1)
    print("   wrote", os.path.join(folder, "area.json"))
    for s in assumptions: print("   assumption:", s)
    if a.publish:
        print("6. benchmark + page files (every plan x road-works layout x time of day x 3 seeds)...")
        import batch
        batch.publish(folder, jobs=a.jobs)

if __name__ == "__main__":
    main()
