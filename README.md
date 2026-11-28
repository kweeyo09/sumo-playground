# SafeCross BKK: a sensor-actuated crossing, tested in a SUMO digital twin

This project tests road changes at a dangerous Bangkok mid-block zebra crossing (Phaya Thai Road, Ratchathewi) before anything is built. It does that with a traffic simulation (Eclipse SUMO 1.28) and a real-time 3D viewer that can show a Gaussian splat of a real street behind the simulated traffic.

**Why this site.** In January 2022, 94% of vehicles failed to stop at this crossing. An ophthalmologist was killed on it the same month. Across 12 surveyed Bangkok crossings, 89% of 14,353 vehicles didn't stop. Thailand recorded 17,447 road deaths in 2024. Sources are in `reports/`.

## Open the demo (no install)

1. Open `viewer/index.html` in Chrome or Edge. Double-clicking works and no server is needed.
2. Keys: `1`–`5` switch scenario, `space` pauses, `H` hides the panels. The buttons along the bottom bar change the camera.
3. **Splat backdrop.** Click *Choose File* in the splat panel and pick your `.spz`, `.ply` or `.splat`, then use the sliders to line up the kerb.
   - To make it load automatically, run `python tools/embed_splat.py path/to/capture.spz` once. This writes `viewer/splat/scene.js`.
   - The file currently in `viewer/splat/scene.js` is a **synthetic test splat** (fake facades and trees), not a capture. Replace it with your own.

## What is simulated

| # | Scenario | SUMO features used |
|---|---|---|
| 1 | **Today**: unsignalised zebra, drivers don't yield | `<crossing priority="false">`, striping pedestrian model, sublane model so motorcycles filter between cars (`--lateral-resolution 0.8`) |
| 2 | **Fixed-time signal**: 120 s cycle, no sensors | `traffic_light` node, phases driven by TraCI. Pedestrians who wait past their own patience threshold cross on red (`jmDriveAfterRedTime`) |
| 3 | **Smart crossing**: the sensor demo | `inductionLoop` ×6 (vehicle gap detection), `laneAreaDetector detectPersons="walk"` ×2 (people approaching the kerb), a TraCI controller that gives the walk phase on a traffic gap or after a 30 s maximum wait, and extends the clearance while sensors still see someone on the crossing |
| 4 | **Raised table + 30 km/h zone** | Edges split 60 m either side, with the lane speed set to 30 km/h |
| 5 | **Smart crossing + raised table** | 3 and 4 combined |

Each scenario runs for 1 hour after a 5-minute warm-up, with 3 random seeds. Seed 1 also records 10 minutes of trajectories for the 3D viewer.

**Safety metric.** The 6 m strip covering the crossing is watched every 0.5 s.
- A **conflict** is a moving vehicle (faster than 1.5 m/s) passing within 1.5 s of a pedestrian in the same lane band. This is post-encroachment time (PET).
- Conflicts under 1.0 s are weighted by the probability that a pedestrian dies at that vehicle's speed, using the Tefft 2011 (AAA Foundation) curve.
- SUMO's own safety device (SSM) only covers vehicle–vehicle conflicts, which is why this metric is custom.

## Re-run it yourself

```bash
pip install eclipse-sumo traci matplotlib
cd sumo
python build_nets.py              # 4 network variants
./run_all.sh                      # or: python run_scenario.py S2_smart 1 --record
python export_results.py          # results/ + viewer/data/
```

To watch it in SUMO's own interface, run `sumo-gui -n signal_60.net.xml -r demand.rou.xml -a sensors.add.xml`. Note that this skips the TraCI controller.

## Assumptions (be upfront about these)

- **Road geometry.** The road is schematic: 600 m long, 3 lanes plus a 3 m sidewalk each way, and a 19.2 m crossing. Swapping in the OpenStreetMap export of Phaya Thai Road is the next step.
- **Demand.** No open counts exist for this site. The model assumes 1,800 vehicles/h per direction (40% motorcycles, 45% cars, 10% taxis, 5% buses) and 400 pedestrians/h crossing.
- **Pedestrian patience.** Each person gets a patience threshold, drawn lognormally with a median of 35 s, based on Shanghai field data where red-light crossing begins after a median 22–49 s wait. No Bangkok value exists.
- **Lane-by-lane crossing.** SUMO pedestrians wait for the whole 19 m to clear, while Bangkok pedestrians cross lane by lane. The model therefore **overstates** the baseline wait and **understates** risky gap-taking.
- **Driver yielding.** Baseline vehicles never yield. The real rate measured at this crossing was 6%.
- **Calibration.** The next step is a 2-day video survey of the site to measure stopping rates, pedestrian waits and speeds.

## Folder

- `reports/`: the two research reports, on Thai urban services and on traffic, road safety and modelling
- `sumo/`: networks, demand, sensors, the TraCI controller and the run scripts
- `results/`: `kpi_summary.csv`, `kpi_summary.json`, `scenario_comparison.png`, plus the per-run conflict CSVs in `sumo/out/`
- `viewer/`: the real-time 3D demo (three.js + Spark Gaussian-splat renderer, bundled into `app.js`)
- `tools/embed_splat.py`: makes your splat load automatically

## Real street network (OpenStreetMap)

`osm/phaya_thai.osm` is your export. `osm/phaya_thai.net.xml` is that export imported into SUMO, cropped to about 800 m around the Kidney Institute. To run it with context-only random traffic: `sumo-gui -c osm/phaya_thai.sumocfg`. The map is in `results/real_network_osm.png`.

The OSM data confirms the schematic model: Phaya Thai is a divided road, 3 lanes per direction (4 in places), 60 km/h. **OSM also tags a signalised crossing (`crossing=traffic_signals`) at the Kidney Institute frontage.** BMA may have upgraded it after the January 2022 death. If so, *Fixed-time signal* is closer to today's layout and *unsignalised zebra* is the 2022 condition. Check this on Street View before presenting.

## Current OSM control-room prototype (November 2026)

The live control-room prototype uses the newer `phaya thai.osm` export and SUMO/TraCI. This is a local simulation bridge, not a live Bangkok traffic feed or a controller connected to real traffic lights.

1. Double-click `sumo/run_osm_live_server.bat` (or run it from PowerShell). It uses the Python executable at `C:\Users\angel\AppData\Local\Python\pythoncore-3.14-64\python.exe`. To use another interpreter, set `PYTHON_EXE` before starting the batch file.
2. Open `http://127.0.0.1:8765/control-room.html` on the computer. The server also prints a phone URL for devices on the same Wi-Fi.
3. Start a run from the control room. SUMO advances through TraCI and the browser polls the local bridge. The phone controller is at the URL printed by the server.

The source demand is the BMA workbook `Traffic volume data/Oct2026.xlsx`, 27 October 2026, 07:00–09:00, at Mhorleng. Its coordinates are about 880 m from the closest OSM-tagged vehicle signal used in the model, so these counts are a **proxy**, not measurements for that junction. The workbook does not contain motorcycle or pedestrian counts or real signal phase timings. The prototype imputes a 40% motorcycle share, has no pedestrians in this demand run, and uses signal plans generated by SUMO from OSM signal locations.

The first matched comparison (three seeds per signal plan) is documented in [`reports/bma_mhorleng_osm_replicates_2026-11-28.md`](reports/bma_mhorleng_osm_replicates_2026-11-28.md), with raw SUMO output in `results/bma_mhorleng_runs/`. The runs are overloaded and are only a stress test. Do not present them as calibrated evidence that either signal plan is better. In particular, the pedestrian-first/motorcycle-release idea is not evaluated until pedestrian demand, crossing phases, and the real signal plan are modeled.
