"""Patch known gaps in the OSM export before netconvert (build_street.sh runs this first).

Each fix says why. Only change what OSM leaves out or gets wrong for today's street.
    python fix_osm.py ../osm/phaya_thai.osm street_fixed.osm
"""
import sys, xml.etree.ElementTree as ET

# Phaya Thai Road is tagged 3 lanes each way on every segment that has a lanes tag
# (157801902, 309100306, 150890448, 987561964, 479211733, 223847145, 835519383).
# These 6 segments have no lanes tag, so netconvert gave them its default of 2,
# which made a fake 3 -> 2 lane drop right after Phetchaburi and Si Ayutthaya junctions.
PHAYA_THAI_3_LANES = ["309100303", "309100308", "479211731", "481010899", "481010902", "806664808"]

# Phetchaburi Road stays at 2 lanes each way: that is what OSM says, and since the Ratchathewi flyover
# closed for the Orange Line (17 Jan 2025 - 30 Apr 2028) only the ground road is open, 2 lanes each side
# (Thai PBS, Jan 2025). The flyover itself is already tagged highway=construction in OSM, so it is left out.

FIXES = {w: {"lanes": "3"} for w in PHAYA_THAI_3_LANES}

def main(src, dst):
    tree = ET.parse(src); done = set()
    for w in tree.getroot().iter("way"):
        fix = FIXES.get(w.get("id"))
        if not fix: continue
        tags = {t.get("k"): t for t in w.findall("tag")}
        for k, v in fix.items():
            if k in tags: tags[k].set("v", v)
            else: ET.SubElement(w, "tag", k=k, v=v)
        done.add(w.get("id"))
    missing = set(FIXES) - done
    if missing: raise SystemExit(f"fix_osm: ways not found in {src}: {sorted(missing)}")
    tree.write(dst, encoding="utf-8", xml_declaration=True)
    print(f"fix_osm: patched {len(done)} ways -> {dst}")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
