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
| `lumos/batch.py` | Publisher: runs (or reads `--from-bench`) the benchmark, writes `compare.json`/`compare.js`, `street.js`, `area.js` and 120 s replays for the static GitHub Pages version. `--area` for imported areas. |
| `lumos/server.py` | Live server. `python server.py` → http://localhost:8000. Also runs on Render (`$PORT`). |
| `lumos/web/index.html` | The one page: map, benchmark table, KPIs, AI line. |
| `lumos/veh_*.rou.xml`, `bus_*`, `ped.rou.xml` | Traffic fitted to BMA crossroad counts, Jan–Oct 2026. Re-fitted on the left-hand net by `fit_traffic.py`. Adds 0.6 motorbikes per 4-wheeler, which is an assumption. |
| `corridor/`, `sumo/`, `viewer/` | Older hackathon versions. Unlinked; leave them alone. |
| `reports/` | Research reports: Thai urban services, congestion and SUMO. |
| `lumos/fix_osm.py`, `turns.con.xml`, `joins.nod.xml` | Street fixes used by `build_street.sh`: missing lane counts, OSM turn bans re-applied after the junction join, Yothi as one junction. Each fix has a comment with its OSM source. |
| `lumos/fit_traffic.py` | Re-fits traffic to the BMA counts on the left-hand net (routeSampler, edge + turn counts). Writes `counts_*`, `turns_*`, `veh_*`, `bus_*`, `ped.rou.xml`. |
| `lumos/area.py`, `lumos/area.json` | An *area* = a folder with `area.json` (net, junctions, periods, drive routes, road works). `engine.py`, `bench.py`, `batch.py` take `--area`. Phaya Thai is the default. |
| `lumos/copilot.py` | Riding co-pilot: instructor lines, Thai-rule faults, debrief. Used by `server.py` (`/api/drive`, `/api/debrief`). |
| `lumos/cam_search.py` | Tunes `camera.py`'s `P`: 10 min screen, then 3 seeds x 15 min x am/day/pm against Sensor. Writes `cam_search.json`. |
| `lumos/world/import_area.py` | "Any road" importer: OSM -> street -> traffic (DfT counts in the UK) -> junctions -> road works -> `area.json`. Areas live in `lumos/world/areas/<name>/`, published to `lumos/web/areas/<name>/`. |
| `lumos/start_public.bat` | Live server + Cloudflare quick tunnel; prints the public link. |
| `lumos/results/` | Saved benchmark outputs. `lefthand_fixed_bench_3seeds_900s.json` is the current official one. |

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

**Step 1 is done (30 Nov 2026). The street drives on the LEFT and Phetchaburi no longer gridlocks.** All numbers on the page, the replays and the README are from the fixed left-hand street. The old right-hand numbers (Current 77 s, Sensor 51 s, Lumos old 54 s) and the first left-hand test (`results/lefthand_first_test_am_seed1_600s.json`) are history only.

What was wrong: netconvert merges each big junction's nodes and silently drops OSM turn bans; the old routes sent 50-70% of some approaches round banned right turns; six Phaya Thai segments had no lane tag (2 lanes instead of 3); `--ramps.guess` invented ramps; Yothi was two signals 4.5 m apart. Fixed in `fix_osm.py`, `turns.con.xml`, `joins.nod.xml`, `build_street.sh`; traffic re-fitted with `fit_traffic.py`.

Official benchmark (3 seeds x 15 min, 5 min warm-up, same traffic for every plan; wait per car, mean +/- sd), `lumos/results/lefthand_fixed_bench_3seeds_900s.json`:

| Plan | 7-9 am | Day | 5-7 pm | am Phetchaburi / Si Ayutthaya / Yothi | am speed |
|---|---|---|---|---|---|
| Current | 122 +/- 10 F | 150 +/- 13 F | 117 +/- 4 F | 93 / 138 / 135 | 16.1 km/h |
| Sensor | 54 +/- 2 D | 54 +/- 2 D | 47 +/- 1 D | 99 / 37 / 25 | 19.4 km/h |
| **Lumos (camera)** | **38 +/- 3 D** | **37 +/- 2 D** | **36 +/- 2 D** | 76 / 20 / 19 | 21.7 km/h |

- Camera Lumos beats Sensor in every period, by far more than the spread, so the page names it the winner.
- Sensitivity run with Si Ayutthaya at main-road volume gives the same order (`results/lefthand_fixed_bench_siayutthaya_main_3seeds_900s.json`).
- Tuning (step 2): `cam_search.py` screened 18 settings, then ran the best 3 (all max-pressure mode) on the full 3-seed test (`results/cam_search_3seeds_900s.json`). Best: am 30 / day 43 / pm 27 s vs default 38 / 37 / 36 s. But max-pressure jams Phetchaburi in about 1 run of 9 (14-42 teleports, queue up to 655 cars; sd 16-64 s), while the default queue mode never did. **Not adopted: the default `P` (queue mode) stays the published Lumos.** Next idea: max-pressure with a Phetchaburi exit-full guard, re-verified on 3 seeds.
- Riding co-pilot (step 3): built (`copilot.py`, Ride panel on the live page). Speed mode 71 (7 + ignore the speed limit), otherwise speeding is impossible. Tested: a reckless ride logs red-light and speeding faults, a careful ride logs none.
- Heathrow (step 4): imported and published (`world/areas/heathrow/`, page `?area=heathrow`). 3 seeds x 15 min: Current 137 / 70 / 144 s, Sensor 47 / 31 / 59 s, Lumos 34 / 34 / 36 s (am / day / pm). Lumos wins both rush hours, ties Sensor in the daytime; Bath Road / Nene Road is F under every plan. Road works: 3 layouts (A4 EB nearside, EB offside, WB nearside, ~550 m); a 280 m closure gave identical results to 585 m, so length is no longer varied. **Caveat:** junction wait doesn't count the queue at the closure itself (fixed timer: 27-63 teleports at the merge), so add total time lost per trip as a second measure. "Current" there is netconvert's default timing, not TfL's. The engine now counts a stopped car on a road shared by two junctions only for the junction it heads to, and skips junctions with <10 cars from the average (no effect on Phaya Thai: no shared roads).
- Hosting: `start_public.bat` built. On 1 Dec 2026, `lefthand-camera` was fast-forwarded to `main` (Render deploys from it) and to `gh-pages` (GitHub Pages: whole repo, page at `/lumos/web/`). Both now serve the left-hand numbers.

Open issues (be honest about these):
- **Teleports:** 2-11 per 15-min run. About half are queue spill-back jams at the Si Ayutthaya mid-block U-turn node `360170909`, the rest motorbike sublane collisions. Shown in the benchmark output; not hidden.
- **Si Ayutthaya volume:** BMA counts it at Mor Leng (~1.2 km east) at ~2,290 four-wheelers/h, but its 2-lane approach can't carry that in the model. It uses side-road volume until someone checks the real lanes (see `fit_traffic.py` docstring).
- **Si Ayutthaya people-only phase** was lost in the left-hand rebuild. Checked 1 Dec 2026 without a result:
  - OSM has only the signal nodes and one marked crossing 37 m from the centre. Walk phases aren't mapped.
  - A web search found nothing for this junction.
  - Needs Street View, a site visit, or BMA's Traffic and Transportation Department.
- **Turn shares** (15% left, 10% right) and **motorbikes** (0.6 per 4-wheeler) are assumptions: BMA counts neither.
- **`lumos_old`** (`plans.py`) assumes the first long green is the main road; at the joined Yothi junction it isn't. Only affects `lumos_old`, not the benchmark.
- **Fines and points** in `copilot.py` are from news reports, not the official text. Re-checked 1 Dec 2026:
  - Red light, not stopping for people on a zebra crossing, and speeding (each up to 4,000 baht) agree across Thai PBS, Matichon, Prachachat and the PRD.
  - **Stopping on the crossing (s.57) is unsure:** 500 baht in the 1979 Act; a Cofact fact-check says 2,000 after the 2022 amendment.
  - The Royal Gazette PDF (ratchakitcha.soc.go.th, 2565/A/028) blocks automated downloads. Open it in a browser to settle it.
- **Drive route south -> north** starts at `150890448#0`, not `159378391#0`: the latter now needs a banned right turn.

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
| Render free | https://lumos-phaya-thai.onrender.com | 0.1 CPU, so slow. Sleeps after 15 minutes. Deploys `main` (service `lumos-phaya-thai`, Frankfurt). Auto-deploy is switched on but the GitHub trigger doesn't fire: after pushing `main`, trigger a deploy by hand. |
| Laptop + Cloudflare Tunnel | Fast and free: the best way to demo live | Built: run `lumos/start_public.bat` (needs `cloudflared`: `winget install --id Cloudflare.cloudflared`). It starts `server.py`, opens a quick tunnel and prints the trycloudflare.com link. The link changes every run. |
