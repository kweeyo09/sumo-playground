"""Collect KPIs (mean of seeds), write results CSV/Markdown, viewer data files and a comparison chart."""
import json, glob, os, statistics as st, csv
os.chdir(os.path.dirname(os.path.abspath(__file__)))
SC = ["B0_today", "S1_fixed", "S2_smart", "S3_table", "S4_smart_table"]
NAMES = {"B0_today": "Today: unsignalised zebra", "S1_fixed": "Fixed-time signal (no sensors)",
         "S2_smart": "Sensor-actuated smart crossing", "S3_table": "Raised table + 30 km/h zone",
         "S4_smart_table": "Smart crossing + raised table"}
KEYS = ["ped_wait_mean_s", "ped_wait_p95_s", "red_light_crossers_pct", "veh_delay_mean_s",
        "mean_speed_at_crossing_kmh", "conflicts_PET_lt_1_5s_per_h", "serious_conflicts_PET_lt_0_5s_per_h",
        "fatality_risk_weighted_conflicts_per_h", "veh_trips", "ped_trips"]
kpi, spread = {}, {}
for s in SC:
    runs = [json.load(open(f)) for f in sorted(glob.glob(f"out/{s}_s*_kpi.json"))]
    if not runs: continue
    kpi[s] = {k: round(st.mean(r[k] for r in runs), 3 if "risk" in k else 1) for k in KEYS}
    kpi[s]["seeds"] = len(runs)
    spread[s] = {k: (round(min(r[k] for r in runs), 2), round(max(r[k] for r in runs), 2)) for k in KEYS}
os.makedirs("../viewer/data", exist_ok=True)
open("../viewer/data/kpi.js", "w").write("window.KPI=" + json.dumps(kpi) + ";")
for s in SC:
    f = f"out/{s}_frames.json"
    if os.path.exists(f):
        open(f"../viewer/data/{s}.js", "w").write(f"window.SIMDATA=window.SIMDATA||{{}};SIMDATA['{s}']=" + open(f).read() + ";")
os.makedirs("../results", exist_ok=True)
with open("../results/kpi_summary.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["scenario", "name"] + KEYS + ["seeds"])
    for s in kpi: w.writerow([s, NAMES[s]] + [kpi[s][k] for k in KEYS] + [kpi[s]["seeds"]])
json.dump({"mean": kpi, "min_max_over_seeds": spread}, open("../results/kpi_summary.json", "w"), indent=1)

import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
panels = [("fatality_risk_weighted_conflicts_per_h", "Fatality-risk-weighted conflicts / h"),
          ("conflicts_PET_lt_1_5s_per_h", "Ped-vehicle conflicts (PET < 1.5 s) / h"),
          ("ped_wait_mean_s", "Mean pedestrian wait (s)"),
          ("red_light_crossers_pct", "Pedestrians crossing on red (%)"),
          ("mean_speed_at_crossing_kmh", "Vehicle speed at crossing (km/h)"),
          ("veh_delay_mean_s", "Mean vehicle delay (s)")]
present = [s for s in SC if s in kpi]
labels = ["Today\nzebra", "Fixed\nsignal", "Smart\nsensor", "Raised\ntable", "Smart +\ntable"]
lab = [labels[SC.index(s)] for s in present]
cols = ["#8b96ad", "#c9a227", "#2f7de1", "#7a5c99", "#1aa260"]
col = [cols[SC.index(s)] for s in present]
fig, axs = plt.subplots(2, 3, figsize=(15, 8.2))
for ax, (k, t) in zip(axs.flat, panels):
    vals = [kpi[s][k] for s in present]
    lo = [kpi[s][k] - spread[s][k][0] for s in present]; hi = [spread[s][k][1] - kpi[s][k] for s in present]
    ax.bar(lab, vals, color=col, yerr=[lo, hi], capsize=3, error_kw={"elinewidth": .8, "ecolor": "#333"})
    ax.set_title(t, fontsize=11, loc="left"); ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(axis="x", labelsize=9)
    for i, v in enumerate(vals):
        nosig = k == "red_light_crossers_pct" and present[i] in ("B0_today", "S3_table")
        ax.text(i, v, "no signal" if nosig else f"{v:g}", ha="center", va="bottom", fontsize=8.5, color="#666" if nosig else "#000")
fig.suptitle("Phaya Thai Road mid-block crossing: SUMO 1.28 scenario comparison (mean of 3 seeds, 1 h, range bars = min-max)",
             fontsize=12, x=0.01, ha="left")
fig.tight_layout(rect=(0, 0, 1, 0.95))
fig.savefig("../results/scenario_comparison.png", dpi=150)
print(json.dumps(kpi, indent=1))
