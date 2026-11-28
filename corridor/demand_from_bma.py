"""Turn BMA monthly crossroad counts (xlsx) into SUMO demand for 3 periods.
Usage: python demand_from_bma.py "../Traffic volume data"
Writes bma_counts.json, bma_demand_summary.json and demand_am/day/pm.rou.xml"""
import sys, glob, json, re, statistics as st, collections, openpyxl
folder = sys.argv[1] if len(sys.argv) > 1 else "../Traffic volume data"
rows = []
for f in sorted(glob.glob(folder + "/*.xlsx")):
    month = f.replace("\\", "/").split("/")[-1].replace(".xlsx", "")
    ws = openpyxl.load_workbook(f, data_only=True).worksheets[0]
    junc = road = coord = None
    for r in ws.iter_rows(min_row=5, values_only=True):
        r = list(r) + [None] * 20
        if isinstance(r[0], (int, float)): junc = None; coord = r[13]
        if r[1] and not str(r[1]).startswith("("): junc = str(r[1]).strip()
        if r[2]: road = str(r[2]).strip()
        if r[3] and isinstance(r[4], (int, float)):
            per = "am" if "เช้า" in r[3] else ("pm" if "เย็น" in r[3] else "day")
            rows.append(dict(month=month, junc=junc, road=road, period=per, car=r[4], van=r[5], bus_big=r[6], bus_small=r[7],
                             truck=r[8], tuk=r[9], total=r[10], coord=coord))
json.dump(rows, open("bma_counts.json", "w"), ensure_ascii=False)
H = {"am": 2, "day": 8, "pm": 2}
REF = ["หมอเหล็ง", "มักกะสัน", "ประตูน้ำ", "สะพานข้ามแยกสามเหลี่ยมดินแดง"]   # nearest counted crossroads to Phaya Thai
g = collections.defaultdict(lambda: collections.defaultdict(dict))
for r in rows:
    if r["junc"]: g[(r["month"], r["junc"])][r["road"]][r["period"]] = r
def summarise(keys):
    res = {}
    for p in H:
        main, side, bus = [], [], []
        for k in keys:
            vols = sorted([(a[p]["total"] / H[p], a[p]) for a in g[k].values() if p in a and isinstance(a[p]["total"], (int, float))], key=lambda x: -x[0])
            if len(vols) < 2: continue
            main += [vols[0][0], vols[1][0]]; side += [v for v, _ in vols[2:]] or [vols[-1][0]]
            bus += [((a["bus_big"] or 0) + (a["bus_small"] or 0)) / H[p] for _, a in vols[:2]]
        res[p] = {"main_approach_vph": round(st.median(main)), "side_approach_vph": round(st.median(side)), "bus_per_h_main": round(st.median(bus), 1)}
    return res
S = {"reference_ratchathewi": summarise([k for k in g if str(k[1]).split("\n")[0].strip() in REF]), "all_bangkok": summarise(list(g))}
json.dump(S, open("bma_demand_summary.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(S, indent=1))
print("Now rebuild demand files with the block in this script's README section (demand_<period>.rou.xml).")
