"""Turn a SUMO street (.net.xml) into the small drawing file the web page uses (window.STREET = {...})."""
import json, sys, sumolib
from collections import defaultdict
THAI = {"ถนนพญาไท": "Phaya Thai Rd", "ถนนศรีอยุธยา": "Si Ayutthaya Rd", "ถนนเพชรบุรี": "Phetchaburi Rd", "ถนนโยธี": "Yothi Rd",
        "ถนนรางน้ำ": "Rang Nam Rd", "ถนนจตุรทิศ": "Chaturathit Rd", "ถนนราชวิถี": "Ratchawithi Rd"}
def export(net_file, out_js, junctions, max_labels=8):
    net = sumolib.net.readNet(net_file, withInternal=True, withPedestrianConnections=True)
    xs, ys, lanes, by_name = [], [], [], defaultdict(list)
    for e in net.getEdges(withInternal=True):
        f = e.getFunction()
        for ln in e.getLanes():
            pts = [[round(x, 1), round(y, 1)] for x, y in ln.getShape()]
            if f == "crossing": k = "cross"
            elif f == "walkingarea": continue
            elif f == "internal": k = "inner"
            elif ln.allows("pedestrian") and not ln.allows("passenger") and not ln.allows("motorcycle"): k = "walk"
            elif ln.allows("passenger") or ln.allows("bus") or ln.allows("motorcycle"): k = "road"
            else: continue
            lanes.append([k, round(ln.getWidth(), 1), pts]); xs += [p[0] for p in pts]; ys += [p[1] for p in pts]
        if f == "" and e.getName(): by_name[e.getName()].append(e)
    nodes = [[[round(x, 1), round(y, 1)] for x, y in n.getShape()] for n in net.getNodes() if len(n.getShape()) > 2 and n.getType() != "dead_end"]
    labels = []
    for name, es in sorted(by_name.items(), key=lambda kv: -sum(e.getLength() for e in kv[1]))[:max_labels]:
        e = max(es, key=lambda e: e.getLength()); sh = e.getShape(); x, y = sh[len(sh) // 2]
        labels.append([THAI.get(name, name), round(x), round(y)])
    J = []
    for tl, name in junctions:
        pts = []
        for conn in net.getTLS(tl).getConnections(): pts.append(conn[0].getShape()[-1])
        J.append([name, round(sum(p[0] for p in pts) / len(pts)), round(sum(p[1] for p in pts) / len(pts))])
    d = {"lanes": lanes, "nodes": nodes, "labels": labels, "junctions": J, "bbox": [min(xs), min(ys), max(xs), max(ys)]}
    open(out_js, "w").write("window.STREET=" + json.dumps(d, separators=(",", ":")) + ";\n")
    return d
if __name__ == "__main__":
    from engine import JUNCTIONS, NET
    d = export(NET, "web/data/street.js", JUNCTIONS); print(len(d["lanes"]), "lanes", d["labels"], d["junctions"])
