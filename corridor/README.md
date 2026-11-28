# Traffic Light Playground: Phaya Thai corridor sandbox

A 4-crossroad stretch of a Phaya Thai–style road (1.5 km, 3 lanes each way, side streets, 2 bus stops each way, people crossing at every crossroad), simulated live in **Eclipse SUMO**. You compare three traffic-light plans side by side and can drive one car from your phone.

## Run it live (for the demo)

1. Install once: `pip install eclipse-sumo traci`
2. Double-click `start_playground.bat`, or run `python server.py`.
3. The laptop opens http://localhost:8000.
4. On your phone, open the address printed in the window, e.g. `http://192.168.x.x:8000/phone.html`.
   - The phone must be on the **same Wi-Fi** as the laptop.
   - Venue Wi-Fi often blocks phones from reaching laptops. If so, turn on your phone's hotspot and join it from the laptop.

No server? Open `web/index.html` directly. It falls back to a **recorded** run (yellow "RECORDED" badge) with the same comparison numbers. Phone driving won't work in that mode.

## The three plans

| On screen | What it is | SUMO feature |
|---|---|---|
| Today's lights | Fixed 120 s timer at every crossroad, equal time each way, not coordinated | static `tlLogic` from netconvert |
| Lights that look | Loop detectors stretch or cut each green (main road 15–80 s, side road 10–45 s) | `type="actuated"` programme in `plans.add.xml` |
| Computer-planned lights | `optimise.py` tried 12 timings (cycle, main-road share, green-wave offsets) in the simulator. It kept the one with the lowest combined car delay, bus delay and people waiting | static `ai` programme |

## Where the traffic comes from

- **Real counts.** `bma_demand_summary.json` is built from your BMA crossroad counts (Jan–Oct 2026, 227 crossroads).
  - Main-road and side-street volumes and buses per hour use the **median of 11 counts at the nearest counted crossroads**: Mor Leng, Makkasan, Pratunam and Din Daeng.
  - There are three periods: 7–9 am, 9 am–5 pm and 5–7 pm. Run `python demand_from_bma.py` to rebuild them.
- **Assumptions.**
  - BMA counts have no motorbikes, so the model adds 0.6 motorbikes per 4-wheeler.
  - Taxis are taken as 15% of cars.
  - People crossing: 90–150 per hour per crossroad.
- **Real-life check.** TomTom 2025 gives Bangkok a rush-hour speed of 20.9 km/h and 115 hours lost per driver a year. The web app shows these beside the model's speeds.

## Scores (plain words → technical)

| Web label | Technical metric |
|---|---|
| Extra time per car | Mean delay = travel time − free-flow time |
| Unluckiest cars | 95th-percentile delay |
| Stops per trip | Moving→halted transitions per vehicle |
| Longest line of cars | Max queue on main-road approaches (halted vehicles ÷ 3 lanes × 6.5 m) |
| Lines blocking the next crossroad | % of time a queue fills >85% of the 300 m link (spillback) |
| Bus running late by | Bus delay minus 2 × 20 s planned stops |
| Waiting to cross the road | Mean pedestrian waiting time |

## Files

- `build.py` builds the network
- `demand_*.rou.xml` holds the demand per period
- `plans.py` and `plans.add.xml` hold the signal plans
- `engine.py` holds the shared simulation, metrics and phone car
- `optimise.py` runs the plan search; its log is `ai_search.json`
- `batch.py` runs the comparison and recordings, written to `web/data/`
- `server.py` is the live server
- `web/index.html` is the app; `web/phone.html` is the phone controller
