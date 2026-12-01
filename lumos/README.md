# Lumos: test traffic lights and road works on real streets before they're built

Lumos takes a real street from OpenStreetMap, fills it with traffic from real counts, and runs it in [SUMO](https://eclipse.dev/sumo/).
One page shows the street, the traffic, and a grade from **A** (smooth) to **F** (jammed) for every junction.

- **Phaya Thai Road, Bangkok** is the default area: 3 signal junctions (Phetchaburi / Ratchathewi, Si Ayutthaya, Yothi).
- **Any other area** can be imported with `world/import_area.py`. The first one is the **A4 Bath Road by Heathrow**, with road-works layouts.

## Phaya Thai results (left-hand street, 30 Nov 2026)

Every plan runs on the same traffic: 3 seeds, 5 min warm-up, then 15 min measured. The table shows the average wait per car, mean ± spread over the 3 runs.

| Lights | 7–9 am | Daytime | 5–7 pm |
|---|---|---|---|
| Current (fixed 120 s timer) | 122 s ± 10 · F | 150 s ± 13 · F | 117 s ± 4 · F |
| Sensor (stretch or cut greens) | 54 s ± 2 · D | 54 s ± 2 · D | 47 s ± 1 · D |
| **Lumos (camera-fed)** | **38 s ± 3 · D** | **37 s ± 2 · D** | **36 s ± 2 · D** |

- Camera-fed Lumos beats Sensor at every time of day, by much more than the spread.
- Phetchaburi stays the hardest junction: F with the timer and with Sensor, E with Lumos. Since the Ratchathewi flyover closed for the Orange Line, it has only 2 lanes each way.
- Average speed with Lumos is 21–22 km/h. The real-world check is TomTom's Bangkok rush-hour speed of 20.9 km/h.
- Raw numbers: `results/lefthand_fixed_bench_3seeds_900s.json`.
- The same test with Si Ayutthaya at main-road traffic gives the same order: Lumos 48 / 38 / 33 s, Sensor 81 / 68 / 57 s, Current 140 / 118 / 115 s (`results/lefthand_fixed_bench_siayutthaya_main_3seeds_900s.json`).
- Not perfect yet: 2–11 cars per 15-minute run still get stuck long enough for SUMO to "teleport" them.

Grades use the bands traffic engineers use for signal junctions (HCM): A ≤10 s, B ≤20, C ≤35, D ≤55, E ≤80, F >80.
Wait = 1.3 × time stopped within 250 m of the junction, divided by the cars that went through it.
Where two junctions share an approach road, a stopped car counts only for the junction it is heading to. A junction with fewer than 10 cars through it is left out of the area average. Neither rule changes anything on Phaya Thai: its junctions share no roads, and each has thousands of cars.

## Heathrow results (A4 Bath Road, first imported area)

The setup is the same as Phaya Thai: 3 seeds × 15 min, and every plan runs on the same traffic. Traffic comes from 4 DfT count points from 2025. The busy-hour shares are assumptions.

| Lights | 8–9 am | Daytime | 5–6 pm |
|---|---|---|---|
| Current (fixed timer from OSM / netconvert) | 137 s · F | 70 s · E | 144 s · F |
| Sensor | 47 s · D | 31 s · C | 59 s · E |
| **Lumos (camera-fed)** | **34 s · C** | 34 s · C | **36 s · D** |

- Lumos wins the two rush hours. In the daytime it ties with Sensor (34 vs 31 s, within the spread).
- **Bath Road / Nene Road** (the airport turn-off) stays F with every plan, so it needs more road space, not new timing.
- **Road works** (A4 lane shut near Newport Road):
  - With Lumos, the junction wait hardly moves: 34–38 s at 8–9 am.
  - Shutting the eastbound **offside** lane hurts Lumos most: Newport Road goes from 10 s to 28 s.
  - Shutting the westbound **nearside** lane hurts Sensor most: 47 s → 56 s.
- **Caveat:** the wait measure counts delay at the junctions, not the queue at the closure itself.
  - With the fixed timer, the closures back up into a jam at the merge (27–63 teleports per run), so its road-works numbers look better than they really are.
  - Next step: add total time lost per trip as a second measure.
- The **current** timings are netconvert's defaults, not TfL's real ones. TfL signal timings would make "today" fairer.

## How the street was fixed (it used to drive on the right, and Phetchaburi gridlocked)

- `build_street.sh` builds the street with `--lefthand`, because Thailand drives on the left.
- `fix_osm.py` fills OSM gaps. Six Phaya Thai segments had no lane count, so netconvert gave them 2 lanes instead of 3, which made fake bottlenecks right after each junction.
- `turns.con.xml` re-applies the real turn bans that OSM records:
  - Ratchathewi: no right turn from Phaya Thai (either way) or from Phetchaburi westbound, and no U-turns.
  - Si Ayutthaya: no right turn onto Phaya Thai.
  - Why it's needed: netconvert merges each big junction's 4 nodes into one and silently drops these bans. The old traffic sent 50–70% of some approaches round those banned right turns, across oncoming traffic, which caused the gridlock.
- `joins.nod.xml` makes Yothi one junction. OSM has two signal nodes 4.5 m apart there.
- `--ramps.guess` is gone: it was inventing motorway on/off-ramps on city streets.

## Traffic (`fit_traffic.py`)

- **Volumes:** BMA crossroad counts, Jan–Oct 2026. Each approach gets the median of the 4 nearest counted junctions (Mor Leng, Makkasan, Pratunam, Din Daeng): busiest 2 approaches = main road (1,487 four-wheelers/h at 7–9 am), the rest = side road (242/h).
- **Motorbikes:** BMA doesn't count them, so 0.6 are added per 4-wheeler (assumption).
- **Turns:** BMA doesn't count turns either. Each approach sends 15% left, 10% right (only where allowed), and the rest straight on (assumption).
- **Fitting:** `routeSampler` matches every count and turn share (GEH < 5 everywhere).
- **Open question:** BMA counts Si Ayutthaya directly at Mor Leng (~1.2 km east) at about 2,290 four-wheelers/h. With that much traffic, its 2-lane approach overloads, and the model drops to 12.8 km/h with 20 teleports in 15 minutes. So it keeps the side-road volume until someone checks the real lanes. The result above with main-road volume shows the plan ranking doesn't depend on this choice.

## The light plans

- **Current:** today's fixed 120 s timer.
- **Sensor:** SUMO actuated lights (greens stretch or cut on detectors).
- **Lumos** (`camera.py`): what a camera on the pole can see. It sees the full queue up to 250 m back, cars about to arrive, full exit roads and people waiting, and decides every second whether to keep or end each green. `mode="pressure"` switches by max-pressure instead (queue in minus queue already on the exits).
- **lumos_old:** the earlier tuned-sensor plan (`plans.py`).

### Tuning camera Lumos (`cam_search.py`)

- 18 settings were screened on one 10-minute 7–9 am run. The best 3, all max-pressure, then ran the full 3-seed test against Sensor.
- **Max-pressure is often faster but not stable.**
  - Best setting: 30 / 43 / 27 s (am / day / pm), against 38 / 37 / 36 s for the default.
  - In about 1 run in 9, Phetchaburi locks up: 14–42 teleports and a queue of up to 655 cars. That pushes the spread up to ±16–64 s.
  - The default queue mode never locked up in any run.
- **So the published Lumos keeps the default settings.** Raw numbers: `results/cam_search_3seeds_900s.json`.
- **Next idea:** max-pressure with a guard that stops feeding Phetchaburi when its exits are full.

## Ride it yourself (live server only)

Press **Ride** on the page to ride a motorbike along Phaya Thai Road.

- **Controls:** buttons, arrow keys, or phone tilt.
- **Instructor:** talks you through it using what the simulation knows: the next light and how far away it is, people on the crossings ahead, your speed against the 60 km/h limit, and the junction's name.
- **Faults** are logged against Thai rules: red light, not stopping for people on a zebra crossing, stopping on the crossing, speeding. Each comes with a fine ("up to") and licence points (12 points, all 12 lost = 90-day suspension).
- **Debrief:** a list of every fault. An optional OpenAI summary uses only that list.
- **Sources:** the rules come from news reports checked on 29 Nov 2026 (Thai PBS World, Bangkok Post, Thairath, Nation Thailand, Thaiger). They are not from the official text yet.
- **One difference from a real ride:** speed mode 7 plus "ignore the speed limit" (71), because with plain 7 SUMO caps the bike at the limit and speeding could never happen.

## Any road in the world (`world/import_area.py`)

```bash
python world/import_area.py --name heathrow --bbox=-0.475,51.476,-0.430,51.488 --country GB \
    --title "A4 Bath Road" --place "Heathrow, London" --dft-la 66 --publish
```

1. **Roads:** downloaded from OpenStreetMap (main OSM API for small boxes, Overpass for big ones).
2. **Street:** built with the same netconvert options; left-hand traffic for left-driving countries; OSM turn bans checked and re-applied on merged junctions.
3. **Traffic:** UK areas use DfT count points (annual average daily flow by direction, plus the vehicle mix). Elsewhere it uses random trips scaled by road size and a `--busy` level. Peak-hour shares are assumptions and are stored in `area.json`.
4. **Junctions:** the signal junctions the most traffic drives through, named by their cross streets. Junctions with no traffic through them are skipped.
5. **Road works:** lane closures on the approaches to the busiest junction, varying which lane is shut (nearside or offside) and which direction. Each one is tested against every light plan.
   - Closure length is not varied: in the first Heathrow test, 280 m and 585 m gave identical results, because drivers merge as soon as they see the closure.
6. **Publish:** writes `web/areas/<name>/`. Open the page with `?area=<name>`.

An area is a folder with an `area.json` (`area.py`); `engine.py` runs any area.

## Run it

```bash
pip install -r requirements.txt
python server.py                 # http://localhost:8000 (live, with riding)
start_public.bat                 # Windows: share the live server through a free Cloudflare tunnel
```

- **Rebuild Phaya Thai:** `./build_street.sh`, then `python fit_traffic.py`, then `python plans.py`.
- **Benchmark:** `python bench.py current,sensor,lumos am,day,pm 1,2,3 900 --procs 12 --out bench.json`, then `python batch.py --from-bench bench.json`.
- **Tune Lumos:** `python cam_search.py --procs 12 --sensor bench.json`.
- **AI line and debrief:** put `OPENAI_API_KEY=...` in `lumos/.env` (git-ignored).
- **Render:** build command `pip install -r lumos/requirements.txt`, start command `cd lumos && python server.py`.
