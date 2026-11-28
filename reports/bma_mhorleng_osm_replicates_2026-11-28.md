# BMA demand on the Phaya Thai OSM network

Run date: 2026-11-28  
SUMO: 1.28.0  
Purpose: first reproducible stress test of the new OSM network with periodic BMA vehicle counts.

## Input and assumptions

The demand profile comes from `Traffic volume data/Oct2026.xlsx`, 27 October 2026, 07:00–09:00, rows 113, 116, and 119 for three Mhorleng roads. The observed two-hour total is 9,653 vehicles: 7,338 passenger cars, 2,016 vans/pickups, 148 large buses, 86 trucks, and 65 three-wheelers.

The BMA count location (13.755992, 100.542400) is about 880 m from the nearest OSM-tagged vehicle signal in the selected Phaya Thai network. These counts are a **proxy demand profile**, not measurements at the modeled signals. The three road totals are split evenly over four connected OSM routes as a temporary assumption. Each route is approximately 336–345 m long and terminates at a different mapped signalized crossing (SUMO TLS IDs `1714885722`, `1714885727`, `1714885732`, and `1714885736`). They are not four approaches to one shared intersection.

Motorcycles are not a category in these workbooks. The model adds 6,435 motorcycles over two hours using the existing prototype's 40% total-traffic assumption. This is imputed. No pedestrians are generated because these files contain no pedestrian counts. Signal locations come from OSM, but OSM does not supply the real controller phase timings; SUMO generated the signal plans.

## Runs

The same demand generator was run with seeds 1, 2, and 3 on both network variants:

- `osm/phaya_thai_fixed.net.xml`: SUMO-generated static signal programs.
- `osm/phaya_thai_new.net.xml`: SUMO-generated actuated signal programs.

Demand is generated for 7,200 seconds, followed by 600 seconds of simulation time for vehicles to clear. Each seed has the same random demand under both policies. Results are in `results/bma_mhorleng_runs/`; `replicate_metrics.csv` contains each run and `policy_summary.json` contains averages.

## Results

| Signal policy | Mean time loss, completed trips | P95 time loss | Completed | Inserted | Still waiting to enter at end |
|---|---:|---:|---:|---:|---:|
| Static | 36.3 s | 72.2 s | 9,086 | 9,146 | 7,046 |
| Actuated | 42.4 s | 90.4 s | 8,783 | 8,846 | 7,346 |

No collisions or teleports were reported. The results are not a real-world performance claim: only about 55–56% of generated vehicles had entered the network by the end, and the delay statistics include completed trips only. The chosen demand is too high for the modeled approaches under these temporary route splits. The actuated network also performed worse in these preliminary runs, so it should not be presented as an improvement.

The browser-to-SUMO bridge was also smoke-checked separately: the control-room page and health endpoint returned HTTP 200; fixed and actuated runs advanced; `/api/drive` accepted bounded phone inputs; pause worked; and the pedestrian-first proposal was correctly rejected because the OSM model lacks the required separate pedestrian and motorcycle signal groups. One generated actuated link pair has no controlling detector, so this controller plan is provisional as well.

## Next data needed

To turn this into a fair junction-level comparison, obtain counts at the selected OSM signal: 15-minute counts by approach, turn, and vehicle class (especially motorcycles), pedestrian arrivals and crossing calls, queue lengths, observed travel times, and the as-built controller phases and timings. Then calibrate the baseline and rerun all policies with matched demand. Until pedestrian demand and crossing geometry are added, the pedestrian-first/motorcycle-release proposal is not evaluated by these runs.

## Public data references

- [BMA intersection traffic volumes on Thailand's Open Government Data portal](https://data.go.th/en/dataset/traffic_volume): monthly aggregate counts by road and vehicle class; the portal currently shows its last metadata update as 22 August 2025.
- [BMA signalized-junction technology inventory](https://data.go.th/dataset/traffic): public inventory/count of junctions with installed traffic signals; it does not provide the as-built timing plan used here.
- [BMA push-button pedestrian-crossing inventory](https://data.go.th/dataset/crosswalk): public crossing inventory, not pedestrian demand or wait-time measurements.
- [OpenStreetMap crossing signal tag](https://wiki.openstreetmap.org/wiki/Tag:crossing=traffic_signals): identifies signal-controlled pedestrian crossings when mapped.
- [SUMO's OpenStreetMap import guide](https://eclipse.dev/sumo/docs/Networks/Import/OpenStreetMap.html): explains how `netconvert` guesses and joins signal controllers from OSM; those generated plans must be calibrated against the as-built signal.
