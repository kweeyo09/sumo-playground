# Lumos: smarter traffic lights for Phaya Thai Road, Bangkok

This is one page. It shows the real street, live traffic, and a clear A–F grade for each junction.

- **The street:** your original OpenStreetMap export (`../osm/phaya_thai.osm`), cut to 3 real signalised junctions: Phetchaburi, Si Ayutthaya and Yothi. Built by `build_street.sh`.
- **Traffic:** volumes on every approach are matched to Bangkok City Hall (BMA) crossroad counts for 2026, at 7–9 am, daytime and 5–7 pm, using SUMO's `routeSampler`.
  - Buses per hour come from the same counts.
  - BMA doesn't count motorbikes, so we add 0.6 per car (an assumption). Walkers are random trips on the sidewalks.
- **Three light plans** (`plans.py`, `optimise.py`):
  - **Current:** today's fixed 120 s timer, no coordination.
  - **Sensor:** the same phases, with greens stretched or cut by detectors (SUMO actuated).
  - **Lumos:** our plan. `optimise.py` tried 10 timings in the simulator and kept the winner: longer green for Phaya Thai plus a 30 km/h green wave.
- **Benchmark:** each junction is graded A–F from the average wait per car, using the standard traffic-engineering bands: A ≤10 s, B ≤20, C ≤35, D ≤55, E ≤80, F >80.
  - Wait = time stopped within 250 m of the junction × 1.3, divided by the cars that went through.
  - The real-life check is the TomTom 2025 Bangkok rush-hour speed of 20.9 km/h.

## Run it

```bash
pip install -r requirements.txt
python server.py          # http://localhost:8000
```

- Put `OPENAI_API_KEY=...` in `lumos/.env` (git-ignored) to switch on the AI line.
- Rebuild everything with: `./build_street.sh`, then `python plans.py`, then `python optimise.py`, then `python batch.py`.

On Render, the build command is `pip install -r lumos/requirements.txt` and the start command is `cd lumos && python server.py`.
