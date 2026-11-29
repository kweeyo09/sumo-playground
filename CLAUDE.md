# Lumos: handover for Claude Code

Lumos tests traffic-light plans and road layouts on real streets in Eclipse SUMO, then shows the result on one neon-green web page.
It started as a hackathon demo on Phaya Thai Road, Bangkok. It is now an ongoing project.

**The goal:** import any road from OpenStreetMap, anywhere in the world, and test changes before they're built for real.
For example: road works near Heathrow. Import the area, test which lane closure and light plan cause the least delay, then hand the result to engineers.

## House rules (do not break)

- **Git identity:** commit as `kweeyo09 <kweeyo09@users.noreply.github.com>`.
  - Never add `Co-Authored-By`, `Claude-Session` or any other Claude trailer to commits.
  - Never add a "Generated with Claude" line to PRs.
  - The owner removed Claude from the whole history once already. Keep it that way.
- **Secrets:** `OPENAI_API_KEY` lives only in the git-ignored `lumos/.env`, or in Render's environment settings.
  - Never commit it, never put it in browser code, never print it.
- **Don't commit** these untracked local things: `015.pdf`, `corridor_old/`, the TomTom `.html` files.
- **Be honest in results.** If a plan loses, the page says so. We have already published "Sensor beats Lumos" once, and that was right.
  - Never cherry-pick a seed.
  - Compare plans on the same traffic.
- **Plain language** on the page: minimal text, no jargon, and a grade A–F that a five-year-old gets.

## Where things are

| Path | What |
|---|---|
| `lumos/` | **The current project.** Everything below is inside it. |
| `lumos/build_street.sh` | OSM → `street.net.xml` with netconvert, **left-hand traffic** (`--lefthand`). |
| `lumos/engine.py` | Runs SUMO through TraCI, collects metrics, takes snapshots for the page. Plans: `current`, `sensor`, `lumos` (camera-fed), `lumos_old`. |
| `lumos/camera.py` | **Camera-fed Lumos** controller. It sees the full queue up to 250 m back, cars about to arrive, blocked exits and people waiting. It decides every second whether to keep or end each green. Settings are in `P`. |
| `lumos/plans.py` | Writes `plans.add.xml` with the `sensor` (SUMO actuated) and `lumos_old` (tuned actuated) programmes. |
| `lumos/bench.py` | **Fair benchmark.** Every plan runs on the same seeds, with a 5 min warm-up then a measured run. `python bench.py current,sensor,lumos am 1,2,3 900` |
| `lumos/evaluate.py` | One run. `run(plan, period, warm, dur, seed, cam=params)` |
| `lumos/export_street.py` | Net → `web/data/street.js`, the map drawing. Generic: reuse it for imported areas. |
| `lumos/batch.py` | Records the replays plus `compare.json` for the static GitHub Pages version. |
| `lumos/server.py` | Live server. `python server.py` → http://localhost:8000. Also runs on Render (`$PORT`). |
| `lumos/web/index.html` | The one page: map, benchmark table, KPIs, AI line. |
| `lumos/veh_*.rou.xml`, `bus_*`, `ped.rou.xml` | Traffic fitted to BMA crossroad counts, Jan–Oct 2026. Adds 0.6 motorbikes per 4-wheeler, which is an assumption. |
| `corridor/`, `sumo/`, `viewer/` | Older hackathon versions. Unlinked; leave them alone. |
| `reports/` | Research reports: Thai urban services, congestion and SUMO. |

Setup: `pip install -r lumos/requirements.txt`. That pins eclipse-sumo, traci and sumolib to 1.28.0.

Before running `netconvert` directly, put SUMO's `bin` folder on your PATH:
```bash
export PATH="$(python -c "import sumo,os;print(os.path.join(sumo.SUMO_HOME,'bin'))"):$PATH"
```

## Benchmark method (keep it)

- **Junction wait** = 1.3 × stopped time on the approach roads up to 250 m back, divided by the cars that drove through the junction. It is measured through the signal's `via` lanes.
- **Grades** use HCM signalised-junction bands: A ≤10 s, B ≤20, C ≤35, D ≤55, E ≤80, F >80.
- **Reporting:** 3 seeds × 15 min per period (am / day / pm). Report the mean and the spread.
- **Real-world reference:** TomTom puts Bangkok's rush-hour speed at 20.9 km/h.

## STATUS: read this first

**The model drove on the RIGHT until 29 Nov 2026. Thailand drives on the LEFT.**

The street has now been rebuilt with `--lefthand`. Everything below is the state of that fix.

- Every number in `lumos/web/data/compare.json`, the replays, the live site and the README is from the **wrong-side street. Treat it as invalid.**
  - Old right-hand figures, 7–9 am wait per car: Current 77 s, Sensor 51 s, Lumos (old) 54 s.
- First left-hand test (1 seed, 10 min, am) is in `lumos/results/lefthand_first_test_am_seed1_600s.json`:

  | Plan | Wait per car | Phetchaburi | Si Ayutthaya | Yothi |
  |---|---|---|---|---|
  | Current | 160 s | 369 | 87 | 23 |
  | Sensor | 126 s | 272 | 103 | 3 |
  | Lumos (camera v1) | 171 s | 455 | 58 | 1.5 |

  Phetchaburi gridlocks under every plan. **Suspect the model, not the lights.**
- With `--lefthand`, the crossings now come out of the first netconvert pass. `crossings.con.xml` is no longer used.
- Si Ayutthaya lost its people-only phase in the rebuild. Check whether the real junction has one.

## Build order

### 1. Fix the street (blocks everything else)

- At Phetchaburi (Ratchathewi junction, by BTS Ratchathewi), compare each approach against the real junction:
  - which lanes may turn which way
  - the turning conflicts: in left-hand traffic, right-turners cross oncoming cars
  - the phase order

  Use satellite imagery or Street View. Fix it with a `.con.xml` file or `--tls.set` overrides in `build_street.sh`.
- Re-fit the traffic to the BMA counts (routeSampler) on the left-hand net. The old routes were fitted on the right-hand street.
  - Source data is in `Traffic volume data/`.
  - The nearest counted crossroads are Mor Leng, Makkasan, Pratunam and Din Daeng. Their counts are scaled onto these junctions.
- Sanity checks:
  - no teleports in the logs
  - average speed in the same ballpark as TomTom's 20.9 km/h
  - Phetchaburi may still be graded F, because it is over capacity, but it should not be in permanent gridlock
- Then re-run `bench.py current,sensor,lumos am,day,pm 1,2,3 900`. Re-record with `batch.py` and push, so the page shows correct numbers.

### 2. Camera-fed Lumos (`camera.py`)

- Tune the settings in `P`. `cam_search.py` is a grid search with a 10 min screen. Verify the best on 3 seeds × 15 min against Sensor.
- Ideas to try:
  - max-pressure style switching (green to the side with the biggest queue minus the queue already downstream)
  - holding green for an arriving platoon from the junction upstream (green wave)
  - not feeding Phetchaburi when its exits are full
  - serving the walk phase only when someone is waiting
- **Only call it the winner if it beats Sensor on the 3-seed test.** Otherwise the page keeps saying Sensor wins.
- Real-life version: CCTV → YOLO + tracking → queue, arrivals and people per approach → the same controller, with SUMO as the digital twin.
  - Count only. Never store faces or plates (Thailand's PDPA).
  - Live Bangkok CCTV needs BMA permission. Prototype on footage the owner films herself.

### 3. Driving co-pilot (from the UK driving-test project)

**Goal:** drive a motorbike (type `you` in `types.add.xml`) along Phaya Thai Road from the phone or keyboard, on the live server.

**Controls**
- Phone tilt or buttons for speed and lane changes.
- Use TraCI speed mode 7, so the driver *can* run a red light or fail to give way (that's the point of the test).
- The old phone-driving code is in `corridor/engine.py`: `spawn_ego`, `drive`, `_apply_ego`. It also shows the `getPendingVehicles` fix.
- Routes:
  - north → south: `835519383#1` → `806664809#1`
  - south → north: `159378391#0` → `223847145#2`

**Live instructor**
- Built from TraCI: `getNextTLS` distance and state, people on the crossings ahead, speed compared with the limit, the next junction's name.
- Speak with the browser's `speechSynthesis`.

**Faults and debrief.** Thai rules, checked against news sources on 29 Nov 2026. Quote them as "up to".

| Fault | Rule | Fine | Points |
|---|---|---|---|
| Red light | Land Traffic Act B.E. 2522 s.22(2): stop behind the stop line on red | up to 4,000 baht | 2 |
| Not stopping for people on a zebra crossing | Stop at least 3 m before the crossing | up to 4,000 baht | 1 |
| Stopping on the crossing | | up to 500 baht | |
| Speeding | 60 km/h on all Bangkok roads except 13, from 24 Dec 2024; s.67 | up to 4,000 baht | 1 |
| Driving against traffic | | up to 2,000 baht | |

- The licence has 12 points. Losing all 12 means a 90-day suspension.
- Sources:
  - Thai PBS World and Bangkok Post on the 13th amendment, in force from 5 Sep 2022
  - Thairath, Mar 2026, for points
  - Nation Thailand, 24 Dec 2024, for the 60 km/h limit
  - Thaiger for s.22(2) and the 3 m rule
- Re-check against the official text before showing them as legal fact.

**Story hook:** Dr Waraluck "Rabbit" Supawatjariyakul was killed on a zebra crossing on **Phaya Thai Road** in Jan 2022. That crash led to the 4,000-baht fine.

**Debrief**
- A deterministic list of each fault (time, junction, speed, light state, rule, fine, points).
- Optional OpenAI summary, grounded only in that list.

### 4. "Any road in the world" importer

`lumos/world/import_area.py --name heathrow --bbox W,S,E,N`, with these steps:

1. **Fetch the roads.** Overpass, `highway=*` ways in the bbox. Needs real internet: run it on the laptop.
2. **Build the street.** netconvert with the same options as `build_street.sh`.
   - Choose `--lefthand` per country: UK and Thailand left; most others right.
3. **Add traffic.** Use real counts where they exist:
   - UK: DfT road traffic count points (roadtraffic.dft.gov.uk API, AADF). London: TfL.
   - Bangkok: BMA.
   - Otherwise: `randomTrips` scaled by road class, with a "busy level" slider.
4. **Pick the junctions.** Every traffic-light junction, named by its cross streets → `area.json`.
5. **Run the scenarios.** Light plans (current / sensor / camera Lumos) × road-works layouts (which lane is closed, how long the closure is). Close lanes with TraCI `lane.setDisallowed`, or a `closingLaneReroute` rerouter.
6. **Publish.** Run `bench.py` → `areas/<name>/compare.json`, `export_street.py` → `areas/<name>/street.js`, and a 120 s replay. The page loads `?area=<name>`.

Engine work this needs: `engine.py` currently hardcodes `JUNCTIONS` and file names. Make it take an area folder plus `area.json`; Phaya Thai becomes the default area.

First test case: road works near Heathrow, for example on the A4 Bath Road along the airport's north side.

### Parked for later

- **MongoDB Atlas.** Only worth it once there are many areas and users, or lots of recorded runs and driving sessions: time-series telemetry, geospatial queries, search over the rulebook. A JSON file per area is enough until then.
- Gaussian splats and drone capture: removed on purpose.

## Hosting

| Where | What | Notes |
|---|---|---|
| GitHub Pages | Recorded version, always on: https://kweeyo09.github.io/sumo-playground/ | |
| Render free | https://lumos-phaya-thai.onrender.com | 0.1 CPU, so slow. Sleeps after 15 minutes. Not auto-deploying: trigger a deploy after a push. |
| Laptop + Cloudflare Tunnel | Fast and free: the best way to demo live | Not built yet. Add `start_public.bat`: start `server.py`, then `cloudflared tunnel --url http://localhost:8000`, and print the link. |
